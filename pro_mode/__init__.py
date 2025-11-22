"""
Основной модуль Pro-режима
Координация всех сервисов и API endpoints
"""

import asyncio
import logging
import json
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import asyncpg
from config_utils import get_config
from pro_mode.embedding_service import embedding_service
from pro_mode.deduplication_service import deduplication_service
from pro_mode.classification_service import classification_service, onboarding_service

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
    
    async def get_trending_events(self, period: str = 'daily', limit: int = 10) -> List[Dict[str, Any]]:
        """Получить трендовые события (кластеры) с расширенной аналитикой"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            # Определяем временной диапазон
            if period == 'daily':
                date_from = datetime.now() - timedelta(days=1)
                prev_period_from = datetime.now() - timedelta(days=2)
            elif period == 'weekly':
                date_from = datetime.now() - timedelta(weeks=1)
                prev_period_from = datetime.now() - timedelta(weeks=2)
            elif period == 'monthly':
                date_from = datetime.now() - timedelta(days=30)
                prev_period_from = datetime.now() - timedelta(days=60)
            else:
                date_from = datetime.now() - timedelta(days=1)
                prev_period_from = datetime.now() - timedelta(days=2)
            
            # Получаем трендовые события с динамикой
            # Группируем по событиям (dedup_clusters), а не по темам
            query = """
                WITH current_period AS (
                    SELECT 
                        dc.cluster_id,
                        dc.id as event_id,
                        dc.title, 
                        dc.summary,
                        dc.primary_topic_id,
                        COALESCE(t.name, 'Без темы') as topic_name,
                        COALESCE(t.color, '#808080') as topic_color,
                        COUNT(DISTINCT cm.message_id) as message_count,
                        AVG(cm.similarity_score) as avg_similarity,
                        COUNT(DISTINCT m.channel_id) as channel_count,
                        SUM(COALESCE(m.views_count, 0)) as total_views,
                        SUM(COALESCE(m.forwards_count, 0)) as total_forwards,
                        MIN(m.published_at) as first_mention_at,
                        MAX(m.published_at) as last_mention_at
                    FROM dedup_clusters dc
                    JOIN cluster_messages cm ON dc.cluster_id = cm.cluster_id
                    JOIN messages m ON cm.message_id = m.id
                    LEFT JOIN topics t ON dc.primary_topic_id = t.id
                    WHERE m.published_at >= $1
                    GROUP BY dc.cluster_id, dc.id, dc.title, dc.summary, dc.primary_topic_id, t.name, t.color
                    HAVING COUNT(DISTINCT cm.message_id) >= 2  -- Минимум 2 сообщения для значимого события
                ),
                previous_period AS (
                    SELECT 
                        dc.cluster_id,
                        COUNT(DISTINCT cm.message_id) as prev_message_count,
                        AVG(cm.similarity_score) as prev_avg_similarity,
                        COUNT(DISTINCT m.channel_id) as prev_channel_count,
                        SUM(COALESCE(m.views_count, 0)) as prev_total_views,
                        SUM(COALESCE(m.forwards_count, 0)) as prev_total_forwards
                    FROM dedup_clusters dc
                    JOIN cluster_messages cm ON dc.cluster_id = cm.cluster_id
                    JOIN messages m ON cm.message_id = m.id
                    WHERE m.published_at >= $2 AND m.published_at < $1
                    GROUP BY dc.cluster_id
                )
                SELECT 
                    cp.cluster_id,
                    cp.event_id,
                    cp.title, 
                    cp.summary,
                    cp.primary_topic_id,
                    cp.topic_name,
                    cp.topic_color,
                    cp.message_count, 
                    cp.avg_similarity, 
                    cp.channel_count,
                    cp.total_views, 
                    cp.total_forwards,
                    cp.first_mention_at,
                    cp.last_mention_at,
                    COALESCE(pp.prev_message_count, 0) as prev_message_count,
                    COALESCE(pp.prev_avg_similarity, 0) as prev_avg_similarity,
                    COALESCE(pp.prev_channel_count, 0) as prev_channel_count,
                    COALESCE(pp.prev_total_views, 0) as prev_total_views,
                    COALESCE(pp.prev_total_forwards, 0) as prev_total_forwards,
                    CASE 
                        WHEN COALESCE(pp.prev_message_count, 0) = 0 THEN 100.0
                        ELSE CAST(((cp.message_count::float - pp.prev_message_count::float) / pp.prev_message_count::float) * 100::float AS NUMERIC(10,1))
                    END as growth_percentage,
                    CASE 
                        WHEN COALESCE(pp.prev_avg_similarity, 0) = 0 THEN 0.0
                        ELSE CAST((cp.avg_similarity - pp.prev_avg_similarity)::float AS NUMERIC(10,3))
                    END as similarity_change
                FROM current_period cp
                LEFT JOIN previous_period pp ON cp.cluster_id = pp.cluster_id
                ORDER BY cp.message_count DESC, cp.total_views DESC
                LIMIT $3
            """
            
            rows = await conn.fetch(query, date_from, prev_period_from, limit)
            
            trends = []
            for row in rows:
                # Определяем тренд (рост/падение/стабильность)
                if row['growth_percentage'] > 10:
                    trend_direction = 'up'
                    trend_icon = '📈'
                elif row['growth_percentage'] < -10:
                    trend_direction = 'down'
                    trend_icon = '📉'
                else:
                    trend_direction = 'stable'
                    trend_icon = '➡️'
                
                # Рассчитываем популярность (комбинированная метрика)
                # Для событий используем другие веса: больше внимания к количеству сообщений и просмотров
                popularity_score = (
                    row['message_count'] * 0.5 +  # Вес 50% - количество сообщений о событии
                    min(row['total_views'] / 10000, 100) * 0.3 +  # Вес 30% - охват
                    row['channel_count'] * 2 * 0.15 +  # Вес 15% - количество источников (×2 для усиления)
                    float(row['avg_similarity']) * 100 * 0.05  # Вес 5% - качество кластеризации
                )
                
                trends.append({
                    'cluster_id': row['cluster_id'],
                    'event_id': row['event_id'],
                    'title': row['title'] or 'Без названия',
                    'summary': row['summary'] or '',
                    'topic_id': row['primary_topic_id'],
                    'topic_name': row['topic_name'],
                    'topic_color': row['topic_color'],
                    'message_count': row['message_count'],
                    'avg_similarity': float(row['avg_similarity']),
                    'channel_count': row['channel_count'],
                    'total_views': row['total_views'],
                    'total_forwards': row['total_forwards'],
                    'first_mention_at': row['first_mention_at'].isoformat() if row['first_mention_at'] else None,
                    'last_mention_at': row['last_mention_at'].isoformat() if row['last_mention_at'] else None,
                    'growth_percentage': float(row['growth_percentage']),
                    'similarity_change': float(row['similarity_change']),
                    'trend_direction': trend_direction,
                    'trend_icon': trend_icon,
                    'popularity_score': round(popularity_score, 1),
                    'prev_message_count': row['prev_message_count'],
                    'prev_avg_similarity': float(row['prev_avg_similarity']),
                    'prev_channel_count': row['prev_channel_count']
                })
            
            await conn.close()
            return trends
            
        except Exception as e:
            logger.error(f"Ошибка получения трендов событий: {e}")
            raise
    
    async def get_trending_topics(self, period: str = 'daily', limit: int = 10) -> List[Dict[str, Any]]:
        """Получить трендовые темы (deprecated, используйте get_trending_events)"""
        # Оставляем для обратной совместимости, но перенаправляем на события
        return await self.get_trending_events(period, limit)
    
    async def get_topic_connections(self, topic_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        """Получить связи между темами на основе совместного упоминания в сообщениях"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            # Находим темы, которые часто упоминаются вместе с заданной темой
            query = """
                WITH topic_messages AS (
                    SELECT DISTINCT mt.message_id
                    FROM message_topics mt
                    WHERE mt.topic_id = $1
                ),
                related_topics AS (
                    SELECT 
                        mt2.topic_id,
                        t.name,
                        t.color,
                        COUNT(DISTINCT tm.message_id) as co_mention_count,
                        AVG(mt2.score) as avg_score
                    FROM topic_messages tm
                    JOIN message_topics mt2 ON tm.message_id = mt2.message_id
                    JOIN topics t ON mt2.topic_id = t.id
                    WHERE mt2.topic_id != $1
                    GROUP BY mt2.topic_id, t.name, t.color
                    HAVING COUNT(DISTINCT tm.message_id) >= 3
                )
                SELECT 
                    rt.topic_id,
                    rt.name,
                    rt.color,
                    rt.co_mention_count,
                    rt.avg_score,
                    CAST((rt.co_mention_count::float / (
                        SELECT COUNT(DISTINCT message_id) 
                        FROM message_topics 
                        WHERE topic_id = $1
                    ) * 100::float) AS NUMERIC(10,1)) as connection_strength
                FROM related_topics rt
                ORDER BY rt.co_mention_count DESC, rt.avg_score DESC
                LIMIT $2
            """
            
            rows = await conn.fetch(query, topic_id, limit)
            
            connections = []
            for row in rows:
                connections.append({
                    'topic_id': row['topic_id'],
                    'name': row['name'],
                    'color': row['color'],
                    'co_mention_count': row['co_mention_count'],
                    'avg_score': float(row['avg_score']),
                    'connection_strength': float(row['connection_strength'])
                })
            
            await conn.close()
            return connections
            
        except Exception as e:
            logger.error(f"Ошибка получения связей тем: {e}")
            raise
    
    async def get_trending_channels_by_event(self, cluster_id: str, period: str = 'daily', limit: int = 10) -> List[Dict[str, Any]]:
        """Получить трендовые каналы по конкретному событию (кластеру)"""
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
            
            query = """
                SELECT 
                    c.id,
                    c.name,
                    c.username,
                    c.description,
                    COUNT(DISTINCT m.id) as message_count,
                    COUNT(DISTINCT cm.message_id) as event_messages,
                    AVG(cm.similarity_score) as avg_similarity,
                    SUM(COALESCE(m.views_count, 0)) as total_views,
                    SUM(COALESCE(m.forwards_count, 0)) as total_forwards,
                    CAST((AVG(cm.similarity_score) * COUNT(DISTINCT cm.message_id))::float AS NUMERIC(10,1)) as event_activity_score
                FROM channels c
                JOIN messages m ON c.id = m.channel_id
                JOIN cluster_messages cm ON m.id = cm.message_id
                WHERE cm.cluster_id = $1
                AND m.published_at >= $2
                GROUP BY c.id, c.name, c.username, c.description
                HAVING COUNT(DISTINCT cm.message_id) >= 1
                ORDER BY event_activity_score DESC, total_views DESC
                LIMIT $3
            """
            
            rows = await conn.fetch(query, cluster_id, date_from, limit)
            
            channels = []
            for row in rows:
                channels.append({
                    'channel_id': row['id'],
                    'name': row['name'],
                    'username': row['username'],
                    'description': row['description'],
                    'message_count': row['message_count'],
                    'event_messages': row['event_messages'],
                    'avg_similarity': float(row['avg_similarity']),
                    'total_views': row['total_views'],
                    'total_forwards': row['total_forwards'],
                    'event_activity_score': float(row['event_activity_score'])
                })
            
            await conn.close()
            return channels
            
        except Exception as e:
            logger.error(f"Ошибка получения трендовых каналов по событию: {e}")
            raise
    
    async def get_trending_channels_by_topic(self, topic_id: int, period: str = 'daily', limit: int = 10) -> List[Dict[str, Any]]:
        """Получить трендовые каналы по конкретной теме (legacy метод)"""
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
            
            query = """
                SELECT 
                    c.id,
                    c.name,
                    c.username,
                    c.description,
                    COUNT(DISTINCT m.id) as message_count,
                    COUNT(DISTINCT mt.message_id) as topic_messages,
                    AVG(mt.score) as avg_topic_score,
                    SUM(COALESCE(m.views_count, 0)) as total_views,
                    SUM(COALESCE(m.forwards_count, 0)) as total_forwards,
                    CAST((AVG(mt.score) * COUNT(DISTINCT mt.message_id))::float AS NUMERIC(10,1)) as topic_activity_score
                FROM channels c
                JOIN messages m ON c.id = m.channel_id
                JOIN message_topics mt ON m.id = mt.message_id
                WHERE mt.topic_id = $1
                AND m.published_at >= $2
                GROUP BY c.id, c.name, c.username, c.description
                HAVING COUNT(DISTINCT mt.message_id) >= 1
                ORDER BY topic_activity_score DESC, total_views DESC
                LIMIT $3
            """
            
            rows = await conn.fetch(query, topic_id, date_from, limit)
            
            channels = []
            for row in rows:
                channels.append({
                    'channel_id': row['id'],
                    'name': row['name'],
                    'username': row['username'],
                    'description': row['description'],
                    'message_count': row['message_count'],
                    'topic_messages': row['topic_messages'],
                    'avg_topic_score': float(row['avg_topic_score']),
                    'total_views': row['total_views'],
                    'total_forwards': row['total_forwards'],
                    'topic_activity_score': float(row['topic_activity_score'])
                })
            
            await conn.close()
            return channels
            
        except Exception as e:
            logger.error(f"Ошибка получения трендовых каналов: {e}")
            raise
    
    async def get_trend_analytics(self, period: str = 'daily') -> Dict[str, Any]:
        """Получить общую аналитику трендов по событиям"""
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
            
            # Общая статистика по событиям (кластерам)
            analytics_query = """
                WITH event_stats AS (
                    SELECT 
                        dc.cluster_id,
                        dc.title,
                        COUNT(DISTINCT cm.message_id) as message_count,
                        AVG(cm.similarity_score) as avg_similarity,
                        COUNT(DISTINCT m.channel_id) as channel_count,
                        SUM(COALESCE(m.views_count, 0)) as total_views,
                        SUM(COALESCE(m.forwards_count, 0)) as total_forwards
                    FROM dedup_clusters dc
                    JOIN cluster_messages cm ON dc.cluster_id = cm.cluster_id
                    JOIN messages m ON cm.message_id = m.id
                    WHERE m.published_at >= $1
                    GROUP BY dc.cluster_id, dc.title
                    HAVING COUNT(DISTINCT cm.message_id) >= 2
                )
                SELECT 
                    COUNT(*) as total_active_events,
                    SUM(message_count) as total_messages,
                    AVG(avg_similarity) as avg_similarity,
                    SUM(channel_count) as total_active_channels,
                    SUM(total_views) as total_views,
                    SUM(total_forwards) as total_forwards,
                    MAX(message_count) as max_messages,
                    MIN(message_count) as min_messages,
                    AVG(message_count) as avg_messages_per_event
                FROM event_stats
            """
            
            analytics_row = await conn.fetchrow(analytics_query, date_from)
            
            # Топ-5 самых активных событий
            top_events_query = """
                SELECT dc.title, COUNT(DISTINCT cm.message_id) as message_count
                FROM dedup_clusters dc
                JOIN cluster_messages cm ON dc.cluster_id = cm.cluster_id
                JOIN messages m ON cm.message_id = m.id
                WHERE m.published_at >= $1
                GROUP BY dc.cluster_id, dc.title
                HAVING COUNT(DISTINCT cm.message_id) >= 2
                ORDER BY message_count DESC
                LIMIT 5
            """
            
            top_events_rows = await conn.fetch(top_events_query, date_from)
            
            # Топ-5 самых активных каналов
            top_channels_query = """
                SELECT c.name, COUNT(DISTINCT m.id) as message_count
                FROM channels c
                JOIN messages m ON c.id = m.channel_id
                WHERE m.published_at >= $1
                GROUP BY c.id, c.name
                ORDER BY message_count DESC
                LIMIT 5
            """
            
            top_channels_rows = await conn.fetch(top_channels_query, date_from)
            
            await conn.close()
            
            return {
                'period': period,
                'total_active_events': analytics_row['total_active_events'] or 0,
                'total_messages': analytics_row['total_messages'] or 0,
                'avg_similarity': float(analytics_row['avg_similarity'] or 0),
                'total_active_channels': analytics_row['total_active_channels'] or 0,
                'total_views': analytics_row['total_views'] or 0,
                'total_forwards': analytics_row['total_forwards'] or 0,
                'max_messages': analytics_row['max_messages'] or 0,
                'min_messages': analytics_row['min_messages'] or 0,
                'avg_messages_per_event': float(analytics_row['avg_messages_per_event'] or 0),
                'top_events': [{'name': row['title'] or 'Без названия', 'message_count': row['message_count']} for row in top_events_rows],
                'top_channels': [{'name': row['name'], 'message_count': row['message_count']} for row in top_channels_rows]
            }
            
        except Exception as e:
            logger.error(f"Ошибка получения аналитики трендов: {e}")
            raise
    
    async def get_event_feed(self, user_id: str, limit: int = 20, offset: int = 0,
                           filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Получить персонализированную ленту событий"""
        try:
            # Получаем предпочтения пользователя
            preferences = await onboarding_service.get_user_preferences(user_id)
            
            # Применяем фильтры на основе предпочтений только если явно не указан topic_id
            if preferences and preferences['selected_topics'] and filters and 'topic_id' not in filters:
                # Если нет конкретного topic_id в фильтрах, используем предпочтения пользователя
                filters['topic_id'] = preferences['selected_topics'][0]
            elif not filters:
                filters = {}
            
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

    async def get_saved_search(self, search_id: int) -> Optional[Dict[str, Any]]:
        """Получить конкретный сохраненный поиск"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            row = await conn.fetchrow("""
                SELECT id, user_id, name, query, filters, cadence, created_at
                FROM saved_searches WHERE id = $1
            """, search_id)
            
            await conn.close()
            
            if row:
                return {
                    'id': row['id'],
                    'user_id': row['user_id'],
                    'name': row['name'],
                    'query': row['query'],
                    'filters': json.loads(row['filters']) if row['filters'] else {},
                    'cadence': row['cadence'],
                    'created_at': row['created_at']
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Ошибка получения сохраненного поиска: {e}")
            raise

    async def delete_saved_search(self, search_id: int) -> bool:
        """Удалить сохраненный поиск"""
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            result = await conn.execute("""
                DELETE FROM saved_searches WHERE id = $1
            """, search_id)
            
            await conn.close()
            
            return result == "DELETE 1"
            
        except Exception as e:
            logger.error(f"Ошибка удаления сохраненного поиска: {e}")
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
