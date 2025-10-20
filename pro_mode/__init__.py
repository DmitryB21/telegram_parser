"""
Основной модуль Pro-режима
Координация всех сервисов и API endpoints
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import asyncpg
from telegram_parser.config_utils import get_config
from .embedding_service import embedding_service
from .deduplication_service import deduplication_service
from .classification_service import classification_service, onboarding_service

logger = logging.getLogger(__name__)

class ProModeService:
    """Основной сервис Pro-режима"""
    
    def __init__(self):
        self.initialized = False
    
    async def initialize(self):
        """Инициализация всех сервисов"""
        try:
            await embedding_service.initialize()
            self.initialized = True
            logger.info("Pro-режим инициализирован")
        except Exception as e:
            logger.error(f"Ошибка инициализации Pro-режима: {e}")
            raise

    def initialize_sync(self):
        """Синхронная обёртка для инициализации (удобно для фоновых задач)"""
        if not self.initialized:
            import asyncio as _asyncio
            _asyncio.run(self.initialize())
    
    async def process_new_message(self, message_id: int, text: str, channel_id: int, 
                                published_at: datetime) -> Dict[str, Any]:
        """Обработать новое сообщение: классификация + дедупликация"""
        if not self.initialized:
            await self.initialize()
        
        try:
            # Классификация по темам
            classifications = await classification_service.classify_message(message_id, text)
            
            # Дедупликация и создание/обновление событий
            cluster_id = await deduplication_service.process_new_message(
                message_id, text, channel_id, published_at
            )
            
            return {
                'message_id': message_id,
                'classifications': classifications,
                'cluster_id': cluster_id,
                'processed_at': datetime.now()
            }
            
        except Exception as e:
            logger.error(f"Ошибка обработки сообщения {message_id}: {e}")
            raise
    
    async def search_semantic(self, query: str, filters: Optional[Dict[str, Any]] = None, 
                            limit: int = 20) -> List[Dict[str, Any]]:
        """Семантический поиск"""
        if not self.initialized:
            await self.initialize()
        
        try:
            # Поиск через Qdrant
            results = await embedding_service.search_semantic(query, limit, filters)
            
            # Дополняем результаты информацией из БД
            enriched_results = []
            for result in results:
                message_id = result['payload']['message_id']
                
                # Получаем полную информацию о сообщении
                message_info = await self._get_message_info(message_id)
                if message_info:
                    enriched_results.append({
                        'message_id': message_id,
                        'score': result['score'],
                        'text': message_info['text'],
                        'channel_name': message_info['channel_name'],
                        'published_at': message_info['published_at'],
                        'views': message_info['views'],
                        'forwards': message_info['forwards'],
                        'topics': message_info['topics']
                    })
            
            return enriched_results
            
        except Exception as e:
            logger.error(f"Ошибка семантического поиска: {e}")
            raise
    
    async def get_trending_topics(self, period: str = 'daily', limit: int = 10) -> List[Dict[str, Any]]:
        """Получить трендовые темы"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            # Определяем временной диапазон
            if period == 'daily':
                date_from = datetime.now() - timedelta(days=1)
            elif period == 'weekly':
                date_from = datetime.now() - timedelta(weeks=1)
            elif period == 'monthly':
                date_from = datetime.now() - timedelta(days=30)
            else:
                date_from = datetime.now() - timedelta(days=1)
            
            # Получаем трендовые темы
            query = """
                SELECT t.id, t.name, t.color,
                       COUNT(DISTINCT mt.message_id) as mention_count,
                       AVG(mt.score) as avg_score,
                       COUNT(DISTINCT m.channel_id) as channel_count
                FROM topics t
                JOIN message_topics mt ON t.id = mt.topic_id
                JOIN messages m ON mt.message_id = m.id
                WHERE m.published_at >= $1
                GROUP BY t.id, t.name, t.color
                ORDER BY mention_count DESC, avg_score DESC
                LIMIT $2
            """
            
            rows = await conn.fetch(query, date_from, limit)
            
            trends = []
            for row in rows:
                trends.append({
                    'topic_id': row['id'],
                    'name': row['name'],
                    'color': row['color'],
                    'mention_count': row['mention_count'],
                    'avg_score': float(row['avg_score']),
                    'channel_count': row['channel_count']
                })
            
            await conn.close()
            return trends
            
        except Exception as e:
            logger.error(f"Ошибка получения трендов: {e}")
            raise
    
    async def get_event_feed(self, user_id: str, limit: int = 20, offset: int = 0,
                           filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Получить персонализированную ленту событий"""
        try:
            # Получаем предпочтения пользователя
            preferences = await onboarding_service.get_user_preferences(user_id)
            
            # Применяем фильтры на основе предпочтений
            if preferences and preferences['selected_topics']:
                if not filters:
                    filters = {}
                filters['topic_id'] = preferences['selected_topics']
            
            # Получаем события
            events = await deduplication_service.get_event_clusters(limit, offset, filters)
            
            return events
            
        except Exception as e:
            logger.error(f"Ошибка получения ленты событий: {e}")
            raise
    
    async def save_search_query(self, user_id: str, name: str, query: str, 
                              filters: Dict[str, Any], cadence: str = 'manual') -> bool:
        """Сохранить поисковый запрос"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            await conn.execute("""
                INSERT INTO saved_searches (user_id, name, query, filters, cadence)
                VALUES ($1, $2, $3, $4, $5)
            """, user_id, name, query, filters, cadence)
            
            await conn.close()
            return True
            
        except Exception as e:
            logger.error(f"Ошибка сохранения поискового запроса: {e}")
            return False
    
    async def get_saved_searches(self, user_id: str) -> List[Dict[str, Any]]:
        """Получить сохранённые поисковые запросы"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            rows = await conn.fetch("""
                SELECT * FROM saved_searches 
                WHERE user_id = $1 AND is_active = TRUE
                ORDER BY created_at DESC
            """, user_id)
            
            searches = []
            for row in rows:
                searches.append({
                    'id': row['id'],
                    'name': row['name'],
                    'query': row['query'],
                    'filters': row['filters'],
                    'cadence': row['cadence'],
                    'last_run_at': row['last_run_at'],
                    'created_at': row['created_at']
                })
            
            await conn.close()
            return searches
            
        except Exception as e:
            logger.error(f"Ошибка получения сохранённых запросов: {e}")
            raise
    
    async def _get_message_info(self, message_id: int) -> Optional[Dict[str, Any]]:
        """Получить полную информацию о сообщении"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            # Получаем сообщение с каналом
            message_row = await conn.fetchrow("""
                SELECT m.*, c.name as channel_name
                FROM messages m
                JOIN channels c ON m.channel_id = c.id
                WHERE m.id = $1
            """, message_id)
            
            if not message_row:
                await conn.close()
                return None
            
            # Получаем темы сообщения
            topic_rows = await conn.fetch("""
                SELECT t.name, mt.score
                FROM message_topics mt
                JOIN topics t ON mt.topic_id = t.id
                WHERE mt.message_id = $1
                ORDER BY mt.score DESC
            """, message_id)
            
            topics = [{'name': row['name'], 'score': float(row['score'])} for row in topic_rows]
            
            await conn.close()
            
            return {
                'text': message_row['text_content'],
                'channel_name': message_row['channel_name'],
                'published_at': message_row['published_at'],
                'views': message_row['views_count'],
                'forwards': message_row['forwards_count'],
                'topics': topics
            }
            
        except Exception as e:
            logger.error(f"Ошибка получения информации о сообщении: {e}")
            return None

# Глобальный экземпляр сервиса
pro_mode_service = ProModeService()
