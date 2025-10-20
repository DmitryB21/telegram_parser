"""
Flask API endpoints для Pro-режима
"""

from flask import Blueprint, request, jsonify, render_template
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from . import pro_mode_service
from .classification_service import onboarding_service
from .deduplication_service import deduplication_service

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
    """Получить список всех тем"""
    try:
        # TODO: Реализовать получение тем из БД
        topics = [
            {'id': 1, 'name': 'Политика', 'color': '#FF6B6B'},
            {'id': 2, 'name': 'Экономика', 'color': '#4ECDC4'},
            {'id': 3, 'name': 'IT', 'color': '#45B7D1'},
            {'id': 4, 'name': 'Искусство', 'color': '#96CEB4'},
            {'id': 5, 'name': 'Спорт', 'color': '#FFEAA7'},
            {'id': 6, 'name': 'Наука', 'color': '#DDA0DD'},
            {'id': 7, 'name': 'Общество', 'color': '#98D8C8'},
            {'id': 8, 'name': 'Криминал', 'color': '#F7DC6F'},
            {'id': 9, 'name': 'Международные отношения', 'color': '#BB8FCE'},
            {'id': 10, 'name': 'Экология', 'color': '#85C1E9'}
        ]
        return jsonify({'topics': topics})
    except Exception as e:
        logger.error(f"Ошибка получения тем: {e}")
        return jsonify({'error': 'Ошибка получения тем'}), 500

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
        
        results = asyncio.run(pro_mode_service.search_semantic(query, filters, limit))
        
        return jsonify({'results': results})
        
    except Exception as e:
        logger.error(f"Ошибка семантического поиска: {e}")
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

@pro_bp.route('/api/events/<cluster_id>', methods=['GET'])
def get_event_details(cluster_id):
    """Получить детали события"""
    try:
        from .deduplication_service import deduplication_service
        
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
        from .tasks_pro import index_messages_batch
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
        from .embedding_service import embedding_service
        import asyncpg
        from telegram_parser.config_utils import get_config
        
        config = get_config()
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        # Количество проиндексированных сообщений
        indexed_count = await conn.fetchval("""
            SELECT COUNT(*) FROM embeddings 
            WHERE model = 'local-sentence-transformers'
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
            }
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

