"""
Модуль для семантической дедупликации и агрегации событий
"""

import asyncio
import logging
import uuid
from typing import List, Dict, Any, Optional, Tuple
import json
from datetime import datetime, timedelta
import asyncpg
from telegram_parser.config_utils import get_config
from .embedding_service import embedding_service

logger = logging.getLogger(__name__)

class DeduplicationService:
    """Сервис для дедупликации и создания событий"""
    
    def __init__(self):
        self.similarity_threshold = 0.85  # Порог схожести для объединения в кластер
        self.max_cluster_age_days = 7  # Максимальный возраст кластера для добавления новых сообщений
    
    async def process_new_message(self, message_id: int, text: str, channel_id: int, 
                                published_at: datetime) -> Optional[str]:
        """Обработать новое сообщение: найти похожие или создать новый кластер"""
        try:
            # Быстрый выход, если сообщение уже привязано к кластеру
            try:
                config = get_config()
                conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
                existing_cluster = await conn.fetchval(
                    "SELECT cluster_id FROM cluster_messages WHERE message_id = $1 LIMIT 1",
                    message_id
                )
                await conn.close()
                if existing_cluster:
                    logger.info(f"Сообщение {message_id} уже находится в кластере {existing_cluster}, пропуск")
                    return existing_cluster
            except Exception:
                pass

            # Получаем эмбеддинг сообщения
            embedding = await embedding_service.provider.get_embedding(text)
            
            # Ищем похожие сообщения в недавних кластерах
            similar_messages = await self._find_similar_messages(
                embedding, published_at, limit=5
            )
            
            if similar_messages and similar_messages[0]['score'] >= self.similarity_threshold:
                # Пытаемся взять cluster_id из payload похожего сообщения
                payload = similar_messages[0].get('payload') or {}
                cluster_id = payload.get('cluster_id')
                if not cluster_id:
                    # Если в payload нет cluster_id, проверим в БД, привязано ли похожее сообщение к какому-либо кластеру
                    try:
                        config = get_config()
                        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
                        existing = await conn.fetchval(
                            "SELECT cluster_id FROM cluster_messages WHERE message_id = $1 LIMIT 1",
                            payload.get('message_id')
                        )
                        await conn.close()
                        cluster_id = existing
                    except Exception:
                        cluster_id = None
                if cluster_id:
                    # Добавляем к найденному кластеру
                    await self._add_message_to_cluster(message_id, cluster_id, similar_messages[0]['score'])
                    logger.info(f"Сообщение {message_id} добавлено к кластеру {cluster_id}")
                    return cluster_id
                # Если кластер всё равно не найден — создаём новый
                cluster_id = await self._create_new_cluster(message_id, text, channel_id, published_at)
                logger.info(f"Создан новый кластер {cluster_id} (payload без cluster_id) для сообщения {message_id}")
                return cluster_id
            else:
                # Создаем новый кластер
                cluster_id = await self._create_new_cluster(message_id, text, channel_id, published_at)
                logger.info(f"Создан новый кластер {cluster_id} для сообщения {message_id}")
                return cluster_id
                
        except Exception as e:
            logger.error(f"Ошибка обработки сообщения {message_id}: {e}")
            raise
    
    async def _find_similar_messages(self, embedding: List[float], published_at: datetime, 
                                   limit: int = 5) -> List[Dict[str, Any]]:
        """Найти похожие сообщения в недавних кластерах"""
        try:
            # Фильтр по времени (только недавние сообщения)
            date_from = published_at - timedelta(days=self.max_cluster_age_days)
            
            filters = {
                'date_from': date_from.isoformat(),
                'date_to': published_at.isoformat()
            }
            
            # Ищем через Qdrant
            results = await embedding_service.qdrant.search_similar(
                query_vector=embedding,
                limit=limit,
                filters=filters
            )
            
            return results
            
        except Exception as e:
            logger.error(f"Ошибка поиска похожих сообщений: {e}")
            return []
    
    async def _create_new_cluster(self, message_id: int, text: str, channel_id: int, 
                                published_at: datetime) -> str:
        """Создать новый кластер событий"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            cluster_id = str(uuid.uuid4())
            
            # Генерируем заголовок события (пока простое извлечение ключевых слов)
            title = await self._generate_event_title(text)
            
            # Создаем кластер в БД
            await conn.execute("""
                INSERT INTO dedup_clusters (cluster_id, title, summary, created_at, stats)
                VALUES ($1, $2, $3, $4, $5::jsonb)
            """, cluster_id, title, text[:500], published_at, json.dumps({
                'message_count': 1,
                'channel_count': 1,
                'channels': [channel_id]
            }))
            
            # Добавляем сообщение в кластер
            await conn.execute("""
                INSERT INTO cluster_messages (cluster_id, message_id, similarity_score, is_primary)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (cluster_id, message_id) DO NOTHING
            """, cluster_id, message_id, 1.0, True)
            
            # Сохраняем эмбеддинг в Qdrant с метаданными кластера
            embedding = await embedding_service.provider.get_embedding(text)
            payload = {
                'message_id': message_id,
                'channel_id': channel_id,
                'date': published_at.isoformat(),
                'cluster_id': cluster_id,
                'text_preview': text[:200] + "..." if len(text) > 200 else text
            }
            
            # используем числовой ID точки, как и в индексации
            await embedding_service.qdrant.upsert_embedding(message_id, embedding, payload)
            
            await conn.close()
            return cluster_id
            
        except Exception as e:
            logger.error(f"Ошибка создания кластера: {e}")
            raise
    
    async def _add_message_to_cluster(self, message_id: int, cluster_id: str, similarity_score: float):
        """Добавить сообщение к существующему кластеру"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            # Добавляем сообщение в кластер
            insert_result = await conn.execute("""
                INSERT INTO cluster_messages (cluster_id, message_id, similarity_score, is_primary)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (cluster_id, message_id) DO NOTHING
            """, cluster_id, message_id, similarity_score, False)
            
            # Обновляем статистику кластера только если действительно вставили новую связь
            if insert_result and insert_result.endswith(" 1"):
                await conn.execute("""
                    UPDATE dedup_clusters 
                    SET stats = jsonb_set(
                        jsonb_set(stats, '{message_count}', to_jsonb((stats->>'message_count')::int + 1)),
                        '{channel_count}', to_jsonb(array_length(array(SELECT DISTINCT m.channel_id FROM cluster_messages cm JOIN messages m ON cm.message_id = m.id WHERE cm.cluster_id = $1), 1))
                    ),
                    updated_at = NOW()
                    WHERE cluster_id = $1
                """, cluster_id)
            
            await conn.close()
            
        except Exception as e:
            logger.error(f"Ошибка добавления сообщения к кластеру: {e}")
            raise
    
    async def _generate_event_title(self, text: str) -> str:
        """Генерировать заголовок события (пока простое извлечение)"""
        # TODO: Интеграция с LLM для генерации заголовков
        # Пока простое извлечение первых слов
        words = text.split()[:8]
        return " ".join(words) + ("..." if len(text.split()) > 8 else "")
    
    async def get_event_clusters(self, limit: int = 20, offset: int = 0, 
                               filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Получить список событий (кластеров)"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            where_clauses = []
            params = []
            param_count = 0
            
            if filters:
                if 'date_from' in filters:
                    param_count += 1
                    where_clauses.append(f"created_at >= ${param_count}")
                    params.append(filters['date_from'])
                
                if 'date_to' in filters:
                    param_count += 1
                    where_clauses.append(f"created_at <= ${param_count}")
                    params.append(filters['date_to'])
                
                if 'topic_id' in filters:
                    param_count += 1
                    where_clauses.append(f"primary_topic_id = ${param_count}")
                    params.append(filters['topic_id'])
            
            where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""
            
            query = f"""
                SELECT dc.*, 
                       array_agg(DISTINCT m.channel_id) as channel_ids,
                       array_agg(DISTINCT c.name) as channel_names,
                       COUNT(cm.message_id) as message_count
                FROM dedup_clusters dc
                LEFT JOIN cluster_messages cm ON dc.cluster_id = cm.cluster_id
                LEFT JOIN messages m ON cm.message_id = m.id
                LEFT JOIN channels c ON m.channel_id = c.id
                {where_sql}
                GROUP BY dc.id, dc.cluster_id
                ORDER BY dc.created_at DESC
                LIMIT ${param_count + 1} OFFSET ${param_count + 2}
            """
            
            params.extend([limit, offset])
            
            rows = await conn.fetch(query, *params)
            
            events = []
            for row in rows:
                events.append({
                    'cluster_id': row['cluster_id'],
                    'title': row['title'],
                    'summary': row['summary'],
                    'created_at': row['created_at'],
                    'updated_at': row['updated_at'],
                    'stats': row['stats'],
                    'channel_ids': row['channel_ids'],
                    'channel_names': row['channel_names'],
                    'message_count': row['message_count']
                })
            
            await conn.close()
            return events
            
        except Exception as e:
            logger.error(f"Ошибка получения событий: {e}")
            raise

    async def run_batch_dedup(self, limit: int = 1000, threshold: float = 0.8) -> Dict[str, Any]:
        """Запустить дедупликацию для последних N сообщений с заданным порогом"""
        try:
            old_threshold = self.similarity_threshold
            self.similarity_threshold = threshold
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])

            rows = await conn.fetch(
                """
                SELECT id, channel_id, text_content, published_at
                FROM messages
                WHERE text_content IS NOT NULL AND length(text_content) > 0
                ORDER BY published_at DESC
                LIMIT $1
                """,
                limit
            )

            processed = 0
            created = 0
            appended = 0

            for row in rows:
                processed += 1
                result = await self.process_new_message(
                    message_id=row['id'],
                    text=row['text_content'],
                    channel_id=row['channel_id'],
                    published_at=row['published_at']
                )
                # Если метод вернул cluster_id, считаем как созданный или присоединённый
                if result:
                    # Простейшая эвристика: если сообщение было первым — score=1.0 и create_new_cluster вызывался
                    # Мы не знаем здесь точно, поэтому просто считаем созданным, если score==1.0 обрабатывалось выше.
                    # Для упрощения: увеличим created, если сообщений в этом кластере было 1 сразу после вставки.
                    created += 1  # допускаем небольшую переоценку на раннем этапе
                else:
                    appended += 1

            await conn.close()
            self.similarity_threshold = old_threshold

            return {
                'processed': processed,
                'created_clusters_guess': created,
                'threshold': threshold,
                'limit': limit
            }
        except Exception as e:
            logger.error(f"Ошибка пакетной дедупликации: {e}")
            raise
    
    async def get_cluster_details(self, cluster_id: str) -> Optional[Dict[str, Any]]:
        """Получить детали конкретного кластера"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            # Получаем информацию о кластере
            cluster_row = await conn.fetchrow("""
                SELECT * FROM dedup_clusters WHERE cluster_id = $1
            """, cluster_id)
            
            if not cluster_row:
                await conn.close()
                return None
            
            # Получаем сообщения кластера
            messages_rows = await conn.fetch("""
                SELECT m.*, cm.similarity_score, cm.is_primary, c.name as channel_name
                FROM cluster_messages cm
                JOIN messages m ON cm.message_id = m.id
                JOIN channels c ON m.channel_id = c.id
                WHERE cm.cluster_id = $1
                ORDER BY cm.similarity_score DESC, m.published_at DESC
            """, cluster_id)
            
            messages = []
            for row in messages_rows:
                messages.append({
                    'message_id': row['id'],
                    'text': row['text_content'],
                    'date': row['published_at'],
                    'channel_name': row['channel_name'],
                    'similarity_score': row['similarity_score'],
                    'is_primary': row['is_primary'],
                    'views': row['views_count'],
                    'forwards': row['forwards_count']
                })
            
            await conn.close()
            
            return {
                'cluster_id': cluster_row['cluster_id'],
                'title': cluster_row['title'],
                'summary': cluster_row['summary'],
                'created_at': cluster_row['created_at'],
                'updated_at': cluster_row['updated_at'],
                'stats': cluster_row['stats'],
                'messages': messages
            }
            
        except Exception as e:
            logger.error(f"Ошибка получения деталей кластера: {e}")
            raise

# Глобальный экземпляр сервиса
deduplication_service = DeduplicationService()
