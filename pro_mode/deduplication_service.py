"""
Модуль для семантической дедупликации и агрегации событий
"""

import asyncio
import logging
import uuid
from typing import List, Dict, Any, Optional, Tuple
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
            # Получаем эмбеддинг сообщения
            embedding = await embedding_service.provider.get_embedding(text)
            
            # Ищем похожие сообщения в недавних кластерах
            similar_messages = await self._find_similar_messages(
                embedding, published_at, limit=5
            )
            
            if similar_messages and similar_messages[0]['score'] >= self.similarity_threshold:
                # Добавляем к существующему кластеру
                cluster_id = similar_messages[0]['payload']['cluster_id']
                await self._add_message_to_cluster(message_id, cluster_id, similar_messages[0]['score'])
                logger.info(f"Сообщение {message_id} добавлено к кластеру {cluster_id}")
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
                VALUES ($1, $2, $3, $4, $5)
            """, cluster_id, title, text[:500], published_at, {
                'message_count': 1,
                'channel_count': 1,
                'channels': [channel_id]
            })
            
            # Добавляем сообщение в кластер
            await conn.execute("""
                INSERT INTO cluster_messages (cluster_id, message_id, similarity_score, is_primary)
                VALUES ($1, $2, $3, $4)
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
            await conn.execute("""
                INSERT INTO cluster_messages (cluster_id, message_id, similarity_score, is_primary)
                VALUES ($1, $2, $3, $4)
            """, cluster_id, message_id, similarity_score, False)
            
            # Обновляем статистику кластера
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
