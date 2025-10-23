"""
Flask API endpoints для Pro-режима
"""

from flask import Blueprint, request, jsonify, render_template
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from pro_mode import pro_mode_service
from pro_mode.classification_service import onboarding_service, classification_service
from pro_mode.deduplication_service import deduplication_service
from pro_mode.embedding_service import embedding_service
from config_utils import get_config
import asyncpg
import redis

logger = logging.getLogger(__name__)

# Создаем Blueprint для Pro-режима
pro_bp = Blueprint('pro', __name__, url_prefix='/pro')

@pro_bp.route('/')
def pro_dashboard():
    """Главная страница Pro-режима"""
    return render_template('pro/dashboard.html')

@pro_bp.route('/onboarding')
def onboarding():
    """Страница онбординга"""
    return render_template('pro/onboarding.html')

@pro_bp.route('/feed')
def feed():
    """Лента событий"""
    return render_template('pro/feed.html')

@pro_bp.route('/search')
def search():
    """Семантический поиск"""
    return render_template('pro/search.html')

@pro_bp.route('/trends')
def trends():
    """Тренды и аналитика"""
    return render_template('pro/trends.html')

# API endpoints

@pro_bp.route('/api/topics', methods=['GET'])
def get_topics():
    """Получить список всех тем из БД"""
    try:
        import asyncpg
        from config_utils import get_config
        async def _fetch_topics():
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            rows = await conn.fetch("""
                SELECT id, name, color, description FROM topics ORDER BY name
            """)
            await conn.close()
            return [
                {
                    'id': r['id'],
                    'name': r['name'],
                    'color': r['color'],
                    'description': r['description']
                } for r in rows
            ]
        topics = asyncio.run(_fetch_topics())
        return jsonify({'topics': topics})
    except Exception as e:
        logger.error(f"Ошибка получения тем: {e}")
        return jsonify({'error': 'Ошибка получения тем'}), 500


@pro_bp.route('/api/channels', methods=['GET'])
def get_channels():
    """Получить список всех каналов из БД"""
    try:
        import asyncpg
        from config_utils import get_config
        async def _fetch_channels():
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            rows = await conn.fetch("""
                SELECT id, name, username, description FROM channels ORDER BY name
            """)
            await conn.close()
            return [
                {
                    'id': r['id'],
                    'title': r['name'],  # Используем name как title
                    'username': r['username'],
                    'description': r['description'],
                    'members_count': None,  # Колонка не существует
                    'type': None,  # Колонка не существует
                    'is_verified': None  # Колонка не существует
                } for r in rows
            ]
        channels = asyncio.run(_fetch_channels())
        return jsonify({'channels': channels})
    except Exception as e:
        logger.error(f"Ошибка получения каналов: {e}")
        return jsonify({'error': 'Ошибка получения каналов'}), 500

@pro_bp.route('/api/onboarding/preferences', methods=['POST'])
def save_user_preferences():
    """Сохранить предпочтения пользователя"""
    try:
        data = request.get_json()
        user_id = data.get('user_id', 'default_user')
        selected_topics = data.get('selected_topics', [])
        seed_channels = data.get('seed_channels', [])
        
        success = asyncio.run(onboarding_service.save_user_preferences(user_id, selected_topics, seed_channels))
        
        if success:
            return jsonify({'status': 'success'})
        else:
            return jsonify({'error': 'Ошибка сохранения предпочтений'}), 500
            
    except Exception as e:
        logger.error(f"Ошибка сохранения предпочтений: {e}")
        return jsonify({'error': 'Ошибка сохранения предпочтений'}), 500

@pro_bp.route('/api/onboarding/recommendations', methods=['GET'])
def get_channel_recommendations():
    """Получить рекомендации каналов"""
    try:
        user_id = request.args.get('user_id', 'default_user')
        limit = int(request.args.get('limit', 20))
        
        recommendations = asyncio.run(onboarding_service.get_recommended_channels(user_id, limit))
        
        return jsonify({'recommendations': recommendations})
        
    except Exception as e:
        logger.error(f"Ошибка получения рекомендаций: {e}")
        return jsonify({'error': 'Ошибка получения рекомендаций'}), 500


@pro_bp.route('/api/classify/run', methods=['POST'])
def run_batch_classification():
    """Запустить пакетную классификацию последних N сообщений"""
    try:
        data = request.get_json(silent=True) or {}
        limit = int(data.get('limit', 500))
        result = asyncio.run(classification_service.classify_recent_messages(limit=limit))
        return jsonify({'status': 'ok', 'result': result})
    except Exception as e:
        logger.error(f"Ошибка запуска классификации: {e}")
        return jsonify({'error': 'Ошибка запуска классификации'}), 500

@pro_bp.route('/api/feed', methods=['GET'])
def get_event_feed():
    """Получить ленту событий"""
    try:
        user_id = request.args.get('user_id', 'default_user')
        limit = int(request.args.get('limit', 20))
        offset = int(request.args.get('offset', 0))
        
        # Фильтры
        filters = {}
        if request.args.get('date_from'):
            filters['date_from'] = request.args.get('date_from')
        if request.args.get('date_to'):
            filters['date_to'] = request.args.get('date_to')
        if request.args.get('topic_id'):
            filters['topic_id'] = int(request.args.get('topic_id'))
        
        events = asyncio.run(pro_mode_service.get_event_feed(user_id, limit, offset, filters))
        # Если нет primary_topic_id у кластеров, попробуем бэкфилл и повторим один раз
        if not events:
            try:
                from pro_mode.deduplication_service import deduplication_service
                asyncio.run(deduplication_service.backfill_primary_topics())
                events = asyncio.run(pro_mode_service.get_event_feed(user_id, limit, offset, filters))
            except Exception:
                pass
        
        return jsonify({'events': events})
        
    except Exception as e:
        logger.error(f"Ошибка получения ленты: {e}")
        return jsonify({'error': 'Ошибка получения ленты'}), 500

@pro_bp.route('/api/search/semantic', methods=['POST'])
def semantic_search():
    """Семантический поиск"""
    try:
        data = request.get_json()
        query = data.get('query', '')
        limit = data.get('limit', 20)
        
        # Фильтры
        filters = {}
        if 'date_from' in data:
            filters['date_from'] = data['date_from']
        if 'date_to' in data:
            filters['date_to'] = data['date_to']
        if 'channel_id' in data:
            filters['channel_id'] = data['channel_id']
        if 'topic_id' in data:
            filters['topic_id'] = data['topic_id']
        
        # Инициализируем сервис если нужно
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            results = loop.run_until_complete(pro_mode_service.search_semantic(query, filters, limit))
        finally:
            loop.close()
        
        return jsonify({'results': results})
        
    except Exception as e:
        logger.error(f"Ошибка семантического поиска: {e}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")
        return jsonify({'error': 'Ошибка поиска'}), 500

@pro_bp.route('/api/search/save', methods=['POST'])
def save_search():
    """Сохранить поисковый запрос"""
    try:
        data = request.get_json()
        user_id = data.get('user_id', 'default_user')
        name = data.get('name', '')
        query = data.get('query', '')
        filters = data.get('filters', {})
        cadence = data.get('cadence', 'manual')
        
        success = asyncio.run(pro_mode_service.save_search_query(user_id, name, query, filters, cadence))
        
        if success:
            return jsonify({'status': 'success'})
        else:
            return jsonify({'error': 'Ошибка сохранения запроса'}), 500
            
    except Exception as e:
        logger.error(f"Ошибка сохранения поискового запроса: {e}")
        return jsonify({'error': 'Ошибка сохранения запроса'}), 500


@pro_bp.route('/api/search/saved', methods=['GET'])
def get_saved_searches():
    """Получить сохраненные поиски пользователя"""
    try:
        user_id = request.args.get('user_id', 'default_user')
        
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            searches = loop.run_until_complete(pro_mode_service.get_saved_searches(user_id))
            return jsonify({'searches': searches})
        finally:
            loop.close()
        
    except Exception as e:
        logger.error(f"Ошибка получения сохраненных поисков: {e}")
        return jsonify({'error': 'Ошибка получения сохраненных поисков'}), 500


@pro_bp.route('/api/search/saved/<int:search_id>', methods=['GET'])
def get_saved_search(search_id: int):
    """Получить конкретный сохраненный поиск"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            search = loop.run_until_complete(pro_mode_service.get_saved_search(search_id))
            if search:
                return jsonify({'search': search})
            else:
                return jsonify({'error': 'Поиск не найден'}), 404
        finally:
            loop.close()
        
    except Exception as e:
        logger.error(f"Ошибка получения сохраненного поиска: {e}")
        return jsonify({'error': 'Ошибка получения сохраненного поиска'}), 500


@pro_bp.route('/api/search/saved/<int:search_id>', methods=['DELETE'])
def delete_saved_search(search_id: int):
    """Удалить сохраненный поиск"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            success = loop.run_until_complete(pro_mode_service.delete_saved_search(search_id))
            if success:
                return jsonify({'status': 'ok'})
            else:
                return jsonify({'error': 'Поиск не найден'}), 404
        finally:
            loop.close()
        
    except Exception as e:
        logger.error(f"Ошибка удаления сохраненного поиска: {e}")
        return jsonify({'error': 'Ошибка удаления сохраненного поиска'}), 500

@pro_bp.route('/trends')
def trends_page():
    """Страница анализа трендов"""
    return render_template('pro/trends.html')

@pro_bp.route('/api/trends', methods=['GET'])
def get_trends():
    """Получить трендовые темы"""
    try:
        period = request.args.get('period', 'daily')
        limit = int(request.args.get('limit', 10))
        
        trends = asyncio.run(pro_mode_service.get_trending_topics(period, limit))
        
        return jsonify({'trends': trends})
        
    except Exception as e:
        logger.error(f"Ошибка получения трендов: {e}")
        return jsonify({'error': 'Ошибка получения трендов'}), 500

@pro_bp.route('/api/trends/connections/<int:topic_id>', methods=['GET'])
def get_topic_connections(topic_id):
    """Получить связи между темами"""
    try:
        limit = int(request.args.get('limit', 10))
        
        connections = asyncio.run(pro_mode_service.get_topic_connections(topic_id, limit))
        
        return jsonify({'connections': connections})
        
    except Exception as e:
        logger.error(f"Ошибка получения связей тем: {e}")
        return jsonify({'error': 'Ошибка получения связей тем'}), 500

@pro_bp.route('/api/trends/channels/<int:topic_id>', methods=['GET'])
def get_trending_channels_by_topic(topic_id):
    """Получить трендовые каналы по теме"""
    try:
        period = request.args.get('period', 'daily')
        limit = int(request.args.get('limit', 10))
        
        channels = asyncio.run(pro_mode_service.get_trending_channels_by_topic(topic_id, period, limit))
        
        return jsonify({'channels': channels})
        
    except Exception as e:
        logger.error(f"Ошибка получения трендовых каналов: {e}")
        return jsonify({'error': 'Ошибка получения трендовых каналов'}), 500

@pro_bp.route('/api/trends/analytics', methods=['GET'])
def get_trend_analytics():
    """Получить общую аналитику трендов"""
    try:
        period = request.args.get('period', 'daily')
        
        analytics = asyncio.run(pro_mode_service.get_trend_analytics(period))
        
        return jsonify({'analytics': analytics})
        
    except Exception as e:
        logger.error(f"Ошибка получения аналитики трендов: {e}")
        return jsonify({'error': 'Ошибка получения аналитики трендов'}), 500

@pro_bp.route('/api/classify/reprocess', methods=['POST'])
def reprocess_classification():
    """Переклассифицировать сообщения с новым порогом"""
    try:
        data = request.get_json() or {}
        threshold = data.get('threshold', 0.8)
        limit = data.get('limit', 1000)
        
        # Запускаем переклассификацию через Huey
        from pro_mode.tasks_pro import reclassify_messages_task
        task = reclassify_messages_task(threshold, limit)
        
        return jsonify({
            "status": "ok",
            "result": {
                "task_id": str(task.id),
                "threshold": threshold,
                "limit": limit,
                "message": "Переклассификация запущена"
            }
        })
        
    except Exception as e:
        logger.error(f"Ошибка запуска переклассификации: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500

@pro_bp.route('/api/dedup/reprocess', methods=['POST'])
def reprocess_deduplication():
    """Переобработать дедупликацию с улучшенными параметрами"""
    try:
        data = request.get_json() or {}
        threshold = data.get('threshold', 0.75)
        limit = data.get('limit', 1000)
        
        # Запускаем переобработку через Huey
        from pro_mode.tasks_pro import reprocess_deduplication_task
        task = reprocess_deduplication_task(threshold, limit)
        
        return jsonify({
            "status": "ok",
            "result": {
                "task_id": str(task.id),
                "threshold": threshold,
                "limit": limit,
                "message": "Переобработка дедупликации запущена"
            }
        })
        
    except Exception as e:
        logger.error(f"Ошибка запуска переобработки дедупликации: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500

@pro_bp.route('/api/dedup/cleanup', methods=['POST'])
def cleanup_single_clusters():
    """Очистить одиночные кластеры"""
    try:
        from pro_mode.deduplication_service import deduplication_service
        
        deleted_count = asyncio.run(deduplication_service.cleanup_single_clusters())
        
        return jsonify({
            "status": "ok",
            "result": {
                "deleted_count": deleted_count,
                "message": f"Удалено {deleted_count} одиночных кластеров"
            }
        })
        
    except Exception as e:
        logger.error(f"Ошибка очистки одиночных кластеров: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500

@pro_bp.route('/api/dedup/stats', methods=['GET'])
def get_deduplication_stats():
    """Получить статистику дедупликации"""
    try:
        import psycopg2
        from psycopg2.extras import RealDictCursor
        
        config = get_config()
        conn = psycopg2.connect(dsn=config['postgresql']['dsn'])
        
        with conn.cursor(cursor_factory=RealDictCursor) as cursor:
            # Общая статистика
            cursor.execute("SELECT COUNT(*) as total_embeddings FROM embeddings")
            total_embeddings = cursor.fetchone()['total_embeddings']
            
            cursor.execute("SELECT COUNT(*) as total_clusters FROM dedup_clusters")
            total_clusters = cursor.fetchone()['total_clusters']
            
            cursor.execute("SELECT COUNT(*) as total_links FROM cluster_messages")
            total_links = cursor.fetchone()['total_links']
            
            # Статистика по размерам кластеров
            cursor.execute("""
                SELECT 
                    COUNT(cm.message_id) as cluster_size,
                    COUNT(*) as cluster_count
                FROM dedup_clusters dc
                LEFT JOIN cluster_messages cm ON dc.cluster_id = cm.cluster_id
                GROUP BY dc.cluster_id
                ORDER BY cluster_size
            """)
            cluster_sizes = cursor.fetchall()
            
            # Подсчитываем статистику
            size_stats = {}
            for row in cluster_sizes:
                size = row['cluster_size']
                count = row['cluster_count']
                if size not in size_stats:
                    size_stats[size] = 0
                size_stats[size] += count
            
            # Средний размер кластера
            avg_cluster_size = total_links / total_clusters if total_clusters > 0 else 0
            
            # Коэффициент дедупликации
            dedup_ratio = total_links / total_clusters if total_clusters > 0 else 0
            
        conn.close()
        
        return jsonify({
            "status": "ok",
            "stats": {
                "total_embeddings": total_embeddings,
                "total_clusters": total_clusters,
                "total_links": total_links,
                "avg_cluster_size": round(avg_cluster_size, 2),
                "dedup_ratio": round(dedup_ratio, 2),
                "cluster_size_distribution": size_stats
            }
        })
        
    except Exception as e:
        logger.error(f"Ошибка получения статистики дедупликации: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500

@pro_bp.route('/api/events/<cluster_id>', methods=['GET'])
def get_event_details(cluster_id):
    """Получить детали события"""
    try:
        from pro_mode.deduplication_service import deduplication_service
        
        details = asyncio.run(deduplication_service.get_cluster_details(cluster_id))
        
        if details:
            return jsonify({'event': details})
        else:
            return jsonify({'error': 'Событие не найдено'}), 404
            
    except Exception as e:
        logger.error(f"Ошибка получения деталей события: {e}")
        return jsonify({'error': 'Ошибка получения деталей события'}), 500

@pro_bp.route('/api/index', methods=['POST'])
def trigger_indexing():
    """Триггер индексации сообщений (фоновая задача)"""
    try:
        from pro_mode.tasks_pro import index_messages_batch
        payload = request.get_json(silent=True) or {}
        limit = int(payload.get('limit', 1000))
        since = payload.get('since')  # ISO строка или None
        
        # Запуск задачи напрямую
        task = index_messages_batch(limit, since)
        
        return jsonify({
            'status': 'queued', 
            'limit': limit, 
            'since': since,
            'task_id': task.id
        })
    except Exception as e:
        logger.error(f"Ошибка постановки индексации: {e}")
        return jsonify({'error': 'Ошибка постановки задачи индексации'}), 500

@pro_bp.route('/api/dedup/run', methods=['POST'])
def run_dedup():
    """Запустить пакетную дедупликацию с параметрами threshold и limit"""
    try:
        data = request.get_json(silent=True) or {}
        threshold = float(data.get('threshold', 0.8))
        limit = int(data.get('limit', 1000))
        # Выполняем синхронно через asyncio.run
        result = asyncio.run(deduplication_service.run_batch_dedup(limit=limit, threshold=threshold))
        return jsonify({'status': 'ok', 'result': result})
    except Exception as e:
        logger.error(f"Ошибка запуска дедупликации: {e}")
        return jsonify({'error': 'Ошибка запуска дедупликации'}), 500

@pro_bp.route('/api/stats', methods=['GET'])
def get_pro_stats():
    """Получить статистику Pro-режима"""
    try:
        stats = asyncio.run(_get_pro_stats_async())
        return jsonify(stats)
    except Exception as e:
        logger.error(f"Ошибка получения статистики Pro-режима: {e}")
        return jsonify({"error": "Ошибка получения статистики"}), 500

async def _get_pro_stats_async():
    """Асинхронное получение статистики"""
    try:
        from pro_mode.embedding_service import embedding_service
        import asyncpg
        from config_utils import get_config
        
        config = get_config()
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        # Количество проиндексированных сообщений
        indexed_count = await conn.fetchval("""
            SELECT COUNT(*) FROM embeddings 
            WHERE model = 'sberbank-ai/sbert_large_nlu_ru'
        """)
        
        # Общее количество сообщений
        total_messages = await conn.fetchval("SELECT COUNT(*) FROM messages")
        
        # Статус Qdrant
        qdrant_status = "✅ Доступен"
        try:
            collections = await embedding_service.qdrant.get_collections()
            collection_count = len(collections.collections)
        except Exception:
            qdrant_status = "❌ Недоступен"
            collection_count = 0
        
        # Информация о коллекции telegram_messages
        collection_info = {"points_count": 0, "vectors_count": 0}
        if qdrant_status == "✅ Доступен":
            try:
                collection_info = await embedding_service.qdrant.get_collection_info("telegram_messages")
            except Exception:
                pass
            try:
                # Точное количество точек (векторов) в коллекции
                vectors_count = await embedding_service.qdrant.count_points("telegram_messages", exact=True)
                collection_info["vectors_count"] = vectors_count
                collection_info["points_count"] = vectors_count
            except Exception:
                pass
        
        # Дополнительная статистика для общей статистики
        events_count = await conn.fetchval("SELECT COUNT(*) FROM dedup_clusters")
        topics_count = await conn.fetchval("SELECT COUNT(*) FROM topics")
        channels_count = await conn.fetchval("SELECT COUNT(*) FROM channels")
        classified_messages = await conn.fetchval("SELECT COUNT(DISTINCT message_id) FROM message_topics")
        
        await conn.close()
        
        return {
            "indexed_messages": indexed_count or 0,
            "total_messages": total_messages or 0,
            "indexing_progress": round((indexed_count or 0) / max(total_messages or 1, 1) * 100, 1),
            "qdrant_status": qdrant_status,
            "collections_count": collection_count,
            "collection_info": {
                "points_count": collection_info.get("points_count", 0),
                "vectors_count": collection_info.get("vectors_count", 0)
            },
            # Дополнительные поля для общей статистики
            "events_count": events_count or 0,
            "topics_count": topics_count or 0,
            "channels_count": channels_count or 0,
            "classified_messages": classified_messages or 0
        }
        
    except Exception as e:
        logger.error(f"Ошибка получения статистики: {e}")
        return {
            "indexed_messages": 0,
            "total_messages": 0,
            "indexing_progress": 0,
            "qdrant_status": "❌ Ошибка",
            "collections_count": 0,
            "collection_info": {"points_count": 0, "vectors_count": 0}
        }

@pro_bp.route('/api/index/run', methods=['POST'])
def run_indexing():
    """Запуск индексации сообщений"""
    try:
        data = request.get_json() or {}
        limit = data.get('limit', 100)
        
        # Выполняем индексацию синхронно для получения результата
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            from pro_mode.tasks_pro import _index_batch
            result = loop.run_until_complete(_index_batch(limit=limit))
            
            return jsonify({
                "status": "ok",
                "result": {
                    "processed": result.get('processed', 0),
                    "indexed": result.get('indexed', 0),
                    "message": f"Индексация завершена: обработано {result.get('processed', 0)} сообщений, проиндексировано {result.get('indexed', 0)}"
                }
            })
        finally:
            loop.close()
        
    except Exception as e:
        logger.error(f"Ошибка запуска индексации: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


@pro_bp.route('/api/reset', methods=['POST'])
def reset_all_data():
    """Сброс всех данных: PostgreSQL, Qdrant, Redis"""
    try:
        # Получаем подтверждение от пользователя
        data = request.get_json()
        confirm = data.get('confirm', False)
        
        if not confirm:
            return jsonify({
                "status": "error",
                "error": "Требуется подтверждение для сброса данных"
            }), 400
        
        # Запускаем сброс асинхронно
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            result = loop.run_until_complete(_reset_all_data_async())
            return jsonify({
                "status": "ok",
                "result": result
            })
        finally:
            loop.close()
        
    except Exception as e:
        logger.error(f"Ошибка сброса данных: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


async def _reset_all_data_async():
    """Асинхронная функция сброса всех данных"""
    config = get_config()
    results = {}
    
    try:
        # 1. Очистка PostgreSQL
        logger.info("🧹 Очистка PostgreSQL...")
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        # Удаляем данные в правильном порядке (с учетом foreign key constraints)
        tables_to_clear = [
            'cluster_messages',
            'dedup_clusters', 
            'message_topics',
            'embeddings',
            'topics',
            'messages',
            'channels'
        ]
        
        for table in tables_to_clear:
            try:
                count = await conn.fetchval(f"SELECT COUNT(*) FROM {table}")
                await conn.execute(f"DELETE FROM {table}")
                results[f'postgresql_{table}'] = count
                logger.info(f"✅ Очищена таблица {table}: {count} записей")
            except Exception as e:
                logger.error(f"❌ Ошибка очистки таблицы {table}: {e}")
                results[f'postgresql_{table}_error'] = str(e)
        
        await conn.close()
        
        # 2. Очистка Qdrant
        logger.info("🧹 Очистка Qdrant...")
        try:
            await embedding_service.qdrant.delete_collection("telegram_messages")
            results['qdrant_deleted'] = True
            logger.info("✅ Коллекция Qdrant удалена")
        except Exception as e:
            logger.error(f"❌ Ошибка удаления коллекции Qdrant: {e}")
            results['qdrant_error'] = str(e)
        
        # 3. Очистка Redis
        logger.info("🧹 Очистка Redis...")
        try:
            r = redis.Redis(host='localhost', port=6379, db=0)
            r.flushdb()
            results['redis_cleared'] = True
            logger.info("✅ Redis очищен")
        except Exception as e:
            logger.error(f"❌ Ошибка очистки Redis: {e}")
            results['redis_error'] = str(e)
        
        logger.info("🎉 Сброс данных завершен")
        return results
        
    except Exception as e:
        logger.error(f"❌ Общая ошибка сброса данных: {e}")
        raise


@pro_bp.route('/api/topics/add', methods=['POST'])
def add_topic():
    """Добавить новую тему"""
    try:
        data = request.get_json()
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        
        if not name:
            return jsonify({
                "status": "error",
                "error": "Название темы не может быть пустым"
            }), 400
        
        # Запускаем добавление темы асинхронно
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            result = loop.run_until_complete(_add_topic_async(name, description))
            return jsonify({
                "status": "ok",
                "result": result
            })
        finally:
            loop.close()
        
    except Exception as e:
        logger.error(f"Ошибка добавления темы: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


async def _add_topic_async(name: str, description: str = ""):
    """Асинхронная функция добавления темы"""
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # Проверяем, не существует ли уже такая тема
        existing = await conn.fetchval(
            "SELECT id FROM topics WHERE name = $1",
            name
        )
        
        if existing:
            return {"error": "Тема с таким названием уже существует"}
        
        # Добавляем новую тему
        topic_id = await conn.fetchval(
            "INSERT INTO topics (name, description, created_at) VALUES ($1, $2, NOW()) RETURNING id",
            name, description
        )
        
        return {
            "topic_id": topic_id,
            "name": name,
            "description": description
        }
        
    finally:
        await conn.close()


@pro_bp.route('/api/topics/<int:topic_id>', methods=['DELETE'])
def delete_topic(topic_id: int):
    """Удалить тему"""
    try:
        # Запускаем удаление темы асинхронно
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            result = loop.run_until_complete(_delete_topic_async(topic_id))
            return jsonify({
                "status": "ok",
                "result": result
            })
        finally:
            loop.close()
        
    except Exception as e:
        logger.error(f"Ошибка удаления темы: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


async def _delete_topic_async(topic_id: int):
    """Асинхронная функция удаления темы"""
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # Проверяем, существует ли тема
        topic = await conn.fetchrow(
            "SELECT id, name FROM topics WHERE id = $1",
            topic_id
        )
        
        if not topic:
            return {"error": "Тема не найдена"}
        
        # Удаляем связи с сообщениями
        await conn.execute("DELETE FROM message_topics WHERE topic_id = $1", topic_id)
        
        # Удаляем тему
        await conn.execute("DELETE FROM topics WHERE id = $1", topic_id)
        
        return {
            "deleted_topic_id": topic_id,
            "name": topic['name']
        }
        
    finally:
        await conn.close()


@pro_bp.route('/api/topics/default', methods=['POST'])
def add_default_topics():
    """Добавить предустановленные темы"""
    try:
        # Запускаем добавление тем асинхронно
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            result = loop.run_until_complete(_add_default_topics_async())
            return jsonify({
                "status": "ok",
                "result": result
            })
        finally:
            loop.close()
        
    except Exception as e:
        logger.error(f"Ошибка добавления предустановленных тем: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


async def _add_default_topics_async():
    """Асинхронная функция добавления предустановленных тем"""
    default_topics = [
        ("📰 Новости и политика", "Актуальные новости, политические события, общественные вопросы"),
        ("📈 Экономика и бизнес", "Экономические новости, бизнес-аналитика, финансы"),
        ("💰 Криптовалюты и блокчейн", "Криптовалюты, блокчейн технологии, DeFi"),
        ("👨‍💻 IT и технологии", "IT новости, разработка, программное обеспечение"),
        ("🤖 Искусственный интеллект и наука", "AI, машинное обучение, научные открытия"),
        ("📊 Маркетинг и digital", "Маркетинг, реклама, digital-стратегии"),
        ("📚 Образование и карьера", "Образование, обучение, карьерный рост"),
        ("🎨 Культура и искусство", "Культура, искусство, творчество"),
        ("⚽ Спорт", "Спортивные новости, соревнования, достижения"),
        ("🕹️ Игры и киберспорт", "Видеоигры, киберспорт, игровая индустрия"),
        ("🧘 Психология и саморазвитие", "Психология, личностный рост, мотивация"),
        ("🩺 Здоровье и медицина", "Здоровье, медицина, медицинские новости"),
        ("🍳 Кулинария и еда", "Кулинария, рецепты, гастрономия"),
        ("✈️ Путешествия и туризм", "Путешествия, туризм, достопримечательности"),
        ("🛒 Шопинг и лайфхаки", "Покупки, скидки, полезные советы"),
        ("👗 Мода и стиль", "Мода, стиль, тренды в одежде"),
        ("🏠 Недвижимость", "Недвижимость, строительство, аренда"),
        ("🚗 Авто и транспорт", "Автомобили, транспорт, дорожные новости"),
        ("🌍 Экология и устойчивое развитие", "Экология, охрана природы, устойчивое развитие"),
        ("🎭 Мемы и развлекательный контент", "Мемы, юмор, развлекательный контент")
    ]
    
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        added_topics = []
        skipped_topics = []
        
        for name, description in default_topics:
            # Проверяем, не существует ли уже такая тема
            existing = await conn.fetchval(
                "SELECT id FROM topics WHERE name = $1",
                name
            )
            
            if existing:
                skipped_topics.append(name)
                continue
            
            # Добавляем новую тему
            topic_id = await conn.fetchval(
                "INSERT INTO topics (name, description, created_at) VALUES ($1, $2, NOW()) RETURNING id",
                name, description
            )
            
            added_topics.append({
                "id": topic_id,
                "name": name,
                "description": description
            })
        
        return {
            "added_count": len(added_topics),
            "skipped_count": len(skipped_topics),
            "added_topics": added_topics,
            "skipped_topics": skipped_topics
        }
        
    finally:
        await conn.close()


