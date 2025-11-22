"""
Модуль для классификации сообщений и онбординга пользователей
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional
import asyncpg
from config_utils import get_config
from pro_mode.embedding_service import embedding_service

logger = logging.getLogger(__name__)

class ClassificationService:
    """Сервис для классификации сообщений по темам"""
    
    def __init__(self):
        self.confidence_threshold = 0.5  # Порог для баланса качества и покрытия
        
        # Инициализируем провайдер эмбеддингов для классификации
        # Пробуем использовать Yandex Cloud AI, если доступен
        self.classification_provider = None
        self._init_embedding_provider()
    
    def _init_embedding_provider(self):
        """Инициализация провайдера эмбеддингов для классификации"""
        try:
            config = get_config()
            
            # Пробуем использовать Yandex Cloud AI для классификации
            if 'yandex_cloud' in config:
                api_key = config['yandex_cloud'].get('api_key', '').strip()
                folder_id = config['yandex_cloud'].get('folder_id', '').strip()
                
                # Проверяем, что ключи не пустые и не содержат ENV: префикс
                if api_key and api_key != 'ENV:YANDEX_CLOUD_API_KEY' and \
                   folder_id and folder_id != 'ENV:YANDEX_CLOUD_FOLDER_ID':
                    try:
                        from pro_mode.yandex_embedding_provider import YandexCloudEmbeddingProvider
                        # Получаем название модели из конфига
                        model_name = config['yandex_cloud'].get('embedding_model', 'text-search-doc')
                        self.classification_provider = YandexCloudEmbeddingProvider(
                            api_key=api_key,
                            folder_id=folder_id,
                            model_name=model_name
                        )
                        logger.info(f"✅ Используется Yandex Cloud AI для классификации (модель: {model_name})")
                        return
                    except Exception as e:
                        logger.warning(f"Не удалось инициализировать Yandex Cloud AI: {e}. Используется локальный провайдер.")
                    import traceback
                    logger.debug(f"Трассировка ошибки инициализации Yandex: {traceback.format_exc()}")
            
            # Fallback на локальный провайдер (НЕ embedding_service, чтобы избежать OpenAI)
            from pro_mode.embedding_service import LocalEmbeddingProvider
            self.classification_provider = LocalEmbeddingProvider()
            logger.info("Используется локальный провайдер эмбеддингов для классификации")
            
        except Exception as e:
            logger.error(f"Ошибка инициализации провайдера эмбеддингов: {e}")
            # Fallback на локальный (НЕ embedding_service, чтобы избежать OpenAI)
            from pro_mode.embedding_service import LocalEmbeddingProvider
            self.classification_provider = LocalEmbeddingProvider()
    
    async def classify_message(self, message_id: int, text: str) -> List[Dict[str, Any]]:
        """Классифицировать сообщение по темам"""
        try:
            # Получаем список всех тем
            topics = await self._get_all_topics()
            
            # Используем специальный провайдер для классификации (Yandex или локальный)
            # НЕ используем embedding_service.provider, чтобы избежать попыток подключения к OpenAI
            if not self.classification_provider:
                from pro_mode.embedding_service import LocalEmbeddingProvider
                self.classification_provider = LocalEmbeddingProvider()
            provider = self.classification_provider
            
            # Получаем эмбеддинг сообщения
            message_embedding = await provider.get_embedding(text)
            
            classifications = []
            
            for topic in topics:
                # Получаем эмбеддинг темы (название + описание + синонимы)
                topic_description = topic.get('description', '')
                topic_text = f"{topic['name']} {topic_description} {' '.join(topic['synonyms'] or [])}"
                topic_embedding = await provider.get_embedding(topic_text)
                
                # Вычисляем схожесть
                similarity = self._cosine_similarity(message_embedding, topic_embedding)
                
                if similarity >= self.confidence_threshold:
                    classifications.append({
                        'topic_id': topic['id'],
                        'topic_name': topic['name'],
                        'score': similarity,
                        'method': 'embedding_similarity'
                    })
            
            # Если найдено несколько тем, выбираем только лучшую (top-1)
            if len(classifications) > 1:
                classifications.sort(key=lambda x: x['score'], reverse=True)
                best_classification = classifications[0]
                # Оставляем только лучшую, если разница значительна
                if best_classification['score'] > 0.75:
                    classifications = [best_classification]
            
            # Сохраняем классификации в БД
            if classifications:
                await self._save_classifications(message_id, classifications)
            
            return classifications
            
        except Exception as e:
            logger.error(f"Ошибка классификации сообщения {message_id}: {e}")
            raise
    
    async def _get_all_topics(self) -> List[Dict[str, Any]]:
        """Получить все темы из БД"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            rows = await conn.fetch("""
                SELECT id, name, description, synonyms FROM topics ORDER BY name
            """)
            
            topics = []
            for row in rows:
                topics.append({
                    'id': row['id'],
                    'name': row['name'],
                    'description': row.get('description', '') or '',
                    'synonyms': row['synonyms'] or []
                })
            
            await conn.close()
            return topics
            
        except Exception as e:
            logger.error(f"Ошибка получения тем: {e}")
            raise
    
    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Вычислить косинусное сходство между векторами"""
        import numpy as np
        
        vec1_np = np.array(vec1)
        vec2_np = np.array(vec2)
        
        dot_product = np.dot(vec1_np, vec2_np)
        norm1 = np.linalg.norm(vec1_np)
        norm2 = np.linalg.norm(vec2_np)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)
    
    async def _save_classifications(self, message_id: int, classifications: List[Dict[str, Any]]):
        """Сохранить классификации в БД"""
        try:
            if not classifications:
                logger.debug(f"Нет классификаций для сохранения сообщения {message_id}")
                return
                
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            saved_count = 0
            for classification in classifications:
                try:
                    result = await conn.execute("""
                        INSERT INTO message_topics (message_id, topic_id, score, method)
                        VALUES ($1, $2, $3, $4)
                        ON CONFLICT (message_id, topic_id) DO UPDATE SET
                            score = EXCLUDED.score,
                            method = EXCLUDED.method,
                            created_at = NOW()
                    """, message_id, classification['topic_id'], classification['score'], classification['method'])
                    
                    # Проверяем, что INSERT/UPDATE выполнен
                    if 'INSERT' in result or 'UPDATE' in result:
                        saved_count += 1
                        logger.debug(f"✅ Сохранена классификация: message_id={message_id}, topic_id={classification['topic_id']}, score={classification['score']:.3f}")
                    else:
                        logger.warning(f"⚠️ Не удалось сохранить классификацию: message_id={message_id}, topic_id={classification['topic_id']}")
                        
                except Exception as e:
                    logger.error(f"❌ Ошибка сохранения одной классификации: message_id={message_id}, topic_id={classification['topic_id']}, error={e}")
                    raise
            
            logger.info(f"💾 Сохранено {saved_count}/{len(classifications)} классификаций для сообщения {message_id}")
            await conn.close()
            
        except Exception as e:
            logger.error(f"❌ Ошибка сохранения классификаций для сообщения {message_id}: {e}")
            import traceback
            logger.error(f"Трассировка: {traceback.format_exc()}")
            raise

    async def classify_recent_messages(self, limit: int = 500, threshold: float = None, 
                                     topic_ids: List[int] = None, 
                                     channel_ids: List[int] = None) -> Dict[str, Any]:
        """Классифицировать последние N сообщений с текстом"""
        try:
            # Переопределяем порог уверенности если указан
            old_threshold = None
            if threshold is not None:
                old_threshold = self.confidence_threshold
                self.confidence_threshold = threshold
            
            logger.info(f"🚀 Классификация запущена с порогом {self.confidence_threshold}")
            
            # Конвертируем IDs в int если они пришли как строки
            if channel_ids:
                channel_ids = [int(cid) for cid in channel_ids]
            if topic_ids:
                topic_ids = [int(tid) for tid in topic_ids]
            
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            # Формируем SQL запрос с фильтрами
            query = """
                SELECT id, text_content
                FROM messages
                WHERE text_content IS NOT NULL AND length(text_content) > 0
            """
            params = []
            param_num = 1
            
            # Добавляем фильтр по каналам если указан
            if channel_ids:
                query += f" AND channel_id = ANY(${param_num})"
                params.append(channel_ids)
                param_num += 1
            
            query += f" ORDER BY published_at DESC LIMIT ${param_num}"
            params.append(limit)
            
            rows = await conn.fetch(query, *params)
            await conn.close()
            
            total_messages = len(rows)
            logger.info(f"📋 Найдено сообщений для классификации: {total_messages}")
            
            # Если указаны темы, получаем только их
            topics_to_check = None
            if topic_ids:
                topics_to_check = await self._get_topics_by_ids(topic_ids)
                logger.info(f"📂 Используется {len(topics_to_check)} тем (по ID)")
            else:
                topics_to_check = await self._get_all_topics()
                logger.info(f"📂 Используется {len(topics_to_check)} тем (все)")

            processed = 0
            classified = 0
            errors = 0
            
            logger.info(f"🔄 Начинаем обработку {total_messages} сообщений...")
            
            for idx, row in enumerate(rows, 1):
                try:
                    # Логируем начало обработки каждого сообщения для отладки
                    logger.info(f"🔄 Обработка сообщения {idx}/{total_messages} (ID: {row['id']})...")
                    
                    classifications = await self._classify_message_with_topics(
                        row['id'], row['text_content'], topics_to_check
                    )
                    processed += 1
                    if classifications:
                        classified += 1
                        logger.info(f"✅ Сообщение {idx} классифицировано в {len(classifications)} тем(у): {[c['topic_name'] for c in classifications]}")
                    else:
                        logger.info(f"❌ Сообщение {idx} не классифицировано (ни одна тема не подошла)")
                    
                    # Логируем прогресс каждые 10 сообщений
                    if idx % 10 == 0 or idx == total_messages:
                        logger.info(f"📊 Прогресс: {idx}/{total_messages} ({processed} обработано, {classified} классифицировано, {errors} ошибок)")
                        
                except Exception as e:
                    errors += 1
                    logger.warning(f"⚠️ Классификация сообщения {row['id']} пропущена: {e}")
                    import traceback
                    logger.debug(f"Трассировка ошибки: {traceback.format_exc()}")
                    continue
            
            # Восстанавливаем старый порог
            if old_threshold is not None:
                self.confidence_threshold = old_threshold
            
            result = {
                'processed': processed,
                'classified': classified,
                'errors': errors,
                'limit': limit,
                'total_found': total_messages
            }
            
            logger.info(f"✅ Классификация завершена! Обработано: {processed}, Классифицировано: {classified}, Ошибок: {errors}")
            return result
            
        except Exception as e:
            logger.error(f"❌ Ошибка пакетной классификации: {e}")
            import traceback
            logger.error(f"Трассировка: {traceback.format_exc()}")
            raise
    
    async def _get_topics_by_ids(self, topic_ids: List[int]) -> List[Dict[str, Any]]:
        """Получить темы по ID"""
        try:
            # Конвертируем IDs в int если они пришли как строки
            if topic_ids:
                topic_ids = [int(tid) for tid in topic_ids]
            
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            rows = await conn.fetch("""
                SELECT id, name, description, synonyms FROM topics WHERE id = ANY($1) ORDER BY name
            """, topic_ids)
            
            topics = []
            for row in rows:
                topics.append({
                    'id': row['id'],
                    'name': row['name'],
                    'description': row.get('description', '') or '',
                    'synonyms': row['synonyms'] or []
                })
            
            await conn.close()
            return topics
            
        except Exception as e:
            logger.error(f"Ошибка получения тем по ID: {e}")
            raise
    
    async def _classify_message_with_topics(self, message_id: int, text: str, 
                                            topics: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Классифицировать сообщение по заданным темам"""
        try:
            # Фильтруем слишком короткие или неинформативные сообщения
            text_clean = text.strip()
            if not text_clean or len(text_clean) < 10:
                logger.debug(f"Пропущено сообщение {message_id}: слишком короткое или пустое")
                return []
            
            # Фильтруем служебные сообщения (только упоминания, без текста)
            if text_clean.startswith('@') and len(text_clean.split()) <= 1:
                logger.debug(f"Пропущено сообщение {message_id}: служебное сообщение")
                return []
            
            # Используем специальный провайдер для классификации (Yandex или локальный)
            # НЕ используем embedding_service.provider, чтобы избежать попыток подключения к OpenAI
            if not self.classification_provider:
                from pro_mode.embedding_service import LocalEmbeddingProvider
                self.classification_provider = LocalEmbeddingProvider()
            provider = self.classification_provider
            
            # Получаем эмбеддинг сообщения
            logger.info(f"🔍 Получение эмбеддинга для сообщения {message_id} (текст: {text_clean[:100]}...)...")
            try:
                message_embedding = await provider.get_embedding(text_clean)
                logger.info(f"✅ Эмбеддинг сообщения {message_id} получен (размерность: {len(message_embedding)})")
            except Exception as e:
                logger.error(f"❌ КРИТИЧЕСКАЯ ОШИБКА: не удалось получить эмбеддинг для сообщения {message_id}: {e}")
                import traceback
                logger.error(f"Трассировка: {traceback.format_exc()}")
                raise
            
            classifications = []
            
            logger.info(f"🔍 Сравнение сообщения {message_id} с {len(topics)} темами...")
            
            for topic_idx, topic in enumerate(topics, 1):
                try:
                    logger.info(f"🔄 Обработка темы {topic_idx}/{len(topics)}: {topic['name']}...")
                    # Улучшенное формирование текста темы для лучшей релевантности
                    topic_description = topic.get('description', '')
                    topic_synonyms = ' '.join(topic['synonyms'] or [])
                    
                    if topic_idx == 1 or topic_idx % 5 == 0 or topic_idx == len(topics):
                        logger.info(f"🔍 Проверка темы {topic_idx}/{len(topics)}: {topic['name']}")
                    
                    # Удаляем эмодзи из названия для более чистого текста
                    topic_name = topic['name']
                    # Заменяем эмодзи на слова для лучшего понимания модели (все эмодзи из новых тем)
                    emoji_clean = (topic_name
                        .replace('📝', 'Блоги ')
                        .replace('📰', 'Новости ')
                        .replace('🎭', 'Юмор и развлечения ')
                        .replace('💻', 'Технологии ')
                        .replace('💰', 'Экономика ')
                        .replace('🏢', 'Бизнес ')
                        .replace('₿', 'Криптовалюты ')
                        .replace('✈️', 'Путешествия ')
                        .replace('📢', 'Маркетинг ')
                        .replace('🧠', 'Психология ')
                        .replace('🎨', 'Дизайн ')
                        .replace('🏛️', 'Политика ')
                        .replace('🖼️', 'Искусство ')
                        .replace('⚖️', 'Право ')
                        .replace('🎓', 'Образование ')
                        .replace('📚', 'Книги ')
                        .replace('🏋️', 'Здоровье ')
                        .replace('🍽️', 'Еда ')
                        .replace('🎮', 'Игры ')
                        .replace('📱', 'Telegram ')
                        .replace('🌿', 'Природа ')
                        .replace('🏡', 'Интерьер ')
                        .replace('⛪', 'Религия ')
                        .replace('🎬', 'Видео ')
                        .replace('🧳', 'Карьера ')
                        .strip())
                    
                    # Формируем структурированный текст темы
                    topic_parts = []
                    if emoji_clean:
                        topic_parts.append(f"Тема: {emoji_clean}")
                    if topic_description:
                        topic_parts.append(f"Описание: {topic_description}")
                    if topic_synonyms:
                        topic_parts.append(f"Синонимы: {topic_synonyms}")
                    
                    topic_text = ". ".join(topic_parts) if topic_parts else topic_name
                    
                    if topic_idx == 1 or topic_idx % 5 == 0 or topic_idx == len(topics):
                        logger.info(f"📤 Получение эмбеддинга для темы {topic_idx}: {topic['name']}...")
                    
                    topic_embedding = await provider.get_embedding(topic_text)
                    
                    if topic_idx == 1 or topic_idx % 5 == 0 or topic_idx == len(topics):
                        logger.info(f"✅ Эмбеддинг темы {topic_idx} получен (размерность: {len(topic_embedding)})")
                    
                    # Вычисляем схожесть
                    similarity = self._cosine_similarity(message_embedding, topic_embedding)
                    
                    if topic_idx == 1 or topic_idx % 5 == 0 or topic_idx == len(topics):
                        logger.info(f"📊 Схожесть с темой '{topic['name']}': {similarity:.3f} (порог: {self.confidence_threshold})")
                    
                    # Логируем завершение обработки темы
                    logger.info(f"✅ Тема {topic_idx} обработана успешно")
                    
                    # Дополнительная проверка для низких scores
                    # Если порог <= 0.55, требуем минимум +0.05 для уверенности
                    min_acceptable_score = self.confidence_threshold
                    if self.confidence_threshold <= 0.55:
                        min_acceptable_score = self.confidence_threshold + 0.05
                    
                    if similarity >= min_acceptable_score:
                        classifications.append({
                            'topic_id': topic['id'],
                            'topic_name': topic['name'],
                            'score': similarity,
                            'method': 'embedding_similarity'
                        })
                        logger.info(f"✅ Тема {topic_idx} '{topic['name']}' подошла (score={similarity:.3f} >= {min_acceptable_score:.3f})")
                    else:
                        logger.debug(f"❌ Тема {topic_idx} '{topic['name']}' не подошла (score={similarity:.3f} < {min_acceptable_score:.3f})")
                except Exception as e:
                    logger.error(f"❌ КРИТИЧЕСКАЯ ОШИБКА при обработке темы {topic_idx} '{topic['name']}': {e}")
                    import traceback
                    logger.error(f"Трассировка: {traceback.format_exc()}")
                    continue  # Пропускаем эту тему и продолжаем
            
            # Упрощенная логика Top-1: всегда выбираем только лучшую тему (без дополнительных проверок)
            # Это увеличивает покрытие классификации и убирает излишнюю строгость
            if len(classifications) > 1:
                classifications.sort(key=lambda x: x['score'], reverse=True)
                best_classification = classifications[0]
                
                # Всегда выбираем только лучшую тему
                logger.debug(f"Выбрана лучшая классификация для сообщения {message_id}: {best_classification['topic_name']} (score={best_classification['score']:.3f})")
                classifications = [best_classification]
            
            # Сохраняем классификации в БД
            if classifications:
                logger.debug(f"Сохранение {len(classifications)} классификаций для сообщения {message_id}")
                await self._save_classifications(message_id, classifications)
            else:
                logger.debug(f"Нет классификаций для сохранения (сообщение {message_id}, порог {self.confidence_threshold})")
            
            return classifications
            
        except Exception as e:
            logger.error(f"Ошибка классификации сообщения {message_id}: {e}")
            raise

class OnboardingService:
    """Сервис для онбординга пользователей"""
    
    async def save_user_preferences(self, user_id: str, selected_topics: List[int], 
                                  seed_channels: List[int]) -> bool:
        """Сохранить предпочтения пользователя"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            await conn.execute("""
                INSERT INTO user_preferences (user_id, selected_topics, seed_channels)
                VALUES ($1, $2, $3)
                ON CONFLICT (user_id) DO UPDATE SET
                    selected_topics = EXCLUDED.selected_topics,
                    seed_channels = EXCLUDED.seed_channels,
                    updated_at = NOW()
            """, user_id, selected_topics, seed_channels)
            
            await conn.close()
            return True
            
        except Exception as e:
            logger.error(f"Ошибка сохранения предпочтений пользователя: {e}")
            return False
    
    async def get_user_preferences(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Получить предпочтения пользователя"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            row = await conn.fetchrow("""
                SELECT * FROM user_preferences WHERE user_id = $1
            """, user_id)
            
            await conn.close()
            
            if row:
                return {
                    'user_id': row['user_id'],
                    'selected_topics': row['selected_topics'] or [],
                    'seed_channels': row['seed_channels'] or [],
                    'blacklisted_topics': row['blacklisted_topics'] or [],
                    'notification_settings': row['notification_settings'] or {},
                    'created_at': row['created_at'],
                    'updated_at': row['updated_at']
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Ошибка получения предпочтений пользователя: {e}")
            return None
    
    async def get_recommended_channels(self, user_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Получить рекомендованные каналы на основе предпочтений"""
        try:
            preferences = await self.get_user_preferences(user_id)
            if not preferences or not preferences['selected_topics']:
                return []
            
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            # Находим каналы, которые часто публикуют контент по выбранным темам
            query = """
                SELECT c.id, c.name, c.description, c.username,
                       COUNT(DISTINCT m.id) as message_count,
                       AVG(mt.score) as avg_topic_score
                FROM channels c
                JOIN messages m ON c.id = m.channel_id
                JOIN message_topics mt ON m.id = mt.message_id
                WHERE mt.topic_id = ANY($1::integer[])
                  AND (CASE WHEN cardinality($2::bigint[]) > 0 THEN c.id NOT IN (SELECT unnest($2::bigint[])) ELSE TRUE END)
                GROUP BY c.id, c.name, c.description, c.username
                HAVING COUNT(DISTINCT m.id) >= 5
                ORDER BY avg_topic_score DESC, message_count DESC
                LIMIT $3
            """
            
            rows = await conn.fetch(query, preferences['selected_topics'], 
                                  preferences['seed_channels'], limit)
            
            recommendations = []
            for row in rows:
                recommendations.append({
                    'id': row['id'],
                    'name': row['name'],
                    'description': row['description'],
                    'username': row['username'],
                    'message_count': row['message_count'],
                    'avg_topic_score': float(row['avg_topic_score'])
                })
            
            await conn.close()
            return recommendations
            
        except Exception as e:
            logger.error(f"Ошибка получения рекомендаций каналов: {e}")
            return []
    
    async def validate_channel(self, channel_identifier: str) -> Optional[Dict[str, Any]]:
        """Валидировать существование канала"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            # Пробуем найти по username или ID
            row = await conn.fetchrow("""
                SELECT id, name, description, username FROM channels 
                WHERE username = $1 OR id = $1::bigint
            """, channel_identifier)
            
            await conn.close()
            
            if row:
                return {
                    'id': row['id'],
                    'name': row['name'],
                    'description': row['description'],
                    'username': row['username']
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Ошибка валидации канала: {e}")
            return None

# Глобальные экземпляры сервисов
classification_service = ClassificationService()
onboarding_service = OnboardingService()
