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
        self.confidence_threshold = 0.5  # Минимальная уверенность для присвоения темы (понижен для лучшего покрытия)
    
    async def classify_message(self, message_id: int, text: str) -> List[Dict[str, Any]]:
        """Классифицировать сообщение по темам"""
        try:
            # Получаем список всех тем
            topics = await self._get_all_topics()
            
            # Получаем эмбеддинг сообщения
            message_embedding = await embedding_service.provider.get_embedding(text)
            
            classifications = []
            
            for topic in topics:
                # Получаем эмбеддинг темы (название + синонимы)
                topic_text = f"{topic['name']} {' '.join(topic['synonyms'] or [])}"
                topic_embedding = await embedding_service.provider.get_embedding(topic_text)
                
                # Вычисляем схожесть
                similarity = self._cosine_similarity(message_embedding, topic_embedding)
                
                if similarity >= self.confidence_threshold:
                    classifications.append({
                        'topic_id': topic['id'],
                        'topic_name': topic['name'],
                        'score': similarity,
                        'method': 'embedding_similarity'
                    })
            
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
                SELECT id, name, synonyms FROM topics ORDER BY name
            """)
            
            topics = []
            for row in rows:
                topics.append({
                    'id': row['id'],
                    'name': row['name'],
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
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            for classification in classifications:
                await conn.execute("""
                    INSERT INTO message_topics (message_id, topic_id, score, method)
                    VALUES ($1, $2, $3, $4)
                    ON CONFLICT (message_id, topic_id) DO UPDATE SET
                        score = EXCLUDED.score,
                        method = EXCLUDED.method
                """, message_id, classification['topic_id'], classification['score'], classification['method'])
            
            await conn.close()
            
        except Exception as e:
            logger.error(f"Ошибка сохранения классификаций: {e}")
            raise

    async def classify_recent_messages(self, limit: int = 500, threshold: float = None, 
                                     topic_ids: List[int] = None, 
                                     channel_ids: List[int] = None) -> Dict[str, Any]:
        """Классифицировать последние N сообщений с текстом"""
        try:
            # Переопределяем порог уверенности если указан
            if threshold is not None:
                old_threshold = self.confidence_threshold
                self.confidence_threshold = threshold
            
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
            
            # Если указаны темы, получаем только их
            topics_to_check = None
            if topic_ids:
                topics_to_check = await self._get_topics_by_ids(topic_ids)
            else:
                topics_to_check = await self._get_all_topics()

            processed = 0
            for row in rows:
                try:
                    await self._classify_message_with_topics(row['id'], row['text_content'], topics_to_check)
                    processed += 1
                except Exception as e:
                    logger.warning(f"Классификация сообщения {row['id']} пропущена: {e}")
                    continue
            
            # Восстанавливаем старый порог
            if threshold is not None:
                self.confidence_threshold = old_threshold
                
            return { 'processed': processed, 'limit': limit }
        except Exception as e:
            logger.error(f"Ошибка пакетной классификации: {e}")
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
                SELECT id, name, synonyms FROM topics WHERE id = ANY($1) ORDER BY name
            """, topic_ids)
            
            topics = []
            for row in rows:
                topics.append({
                    'id': row['id'],
                    'name': row['name'],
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
            # Получаем эмбеддинг сообщения
            message_embedding = await embedding_service.provider.get_embedding(text)
            
            classifications = []
            
            for topic in topics:
                # Получаем эмбеддинг темы (название + синонимы)
                topic_text = f"{topic['name']} {' '.join(topic['synonyms'] or [])}"
                topic_embedding = await embedding_service.provider.get_embedding(topic_text)
                
                # Вычисляем схожесть
                similarity = self._cosine_similarity(message_embedding, topic_embedding)
                
                if similarity >= self.confidence_threshold:
                    classifications.append({
                        'topic_id': topic['id'],
                        'topic_name': topic['name'],
                        'score': similarity,
                        'method': 'embedding_similarity'
                    })
            
            # Сохраняем классификации в БД
            if classifications:
                await self._save_classifications(message_id, classifications)
            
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
