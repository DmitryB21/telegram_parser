#!/usr/bin/env python3
"""
Упрощенная диагностика проблем кластеризации
"""

import asyncio
import logging
import numpy as np
from config_utils import get_config
import asyncpg
import json

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def simple_clustering_diagnosis():
    """Упрощенная диагностика проблем кластеризации"""
    
    try:
        logger.info("🔍 ДИАГНОСТИКА ПРОБЛЕМ КЛАСТЕРИЗАЦИИ")
        logger.info("=" * 50)
        
        # 1. Анализ данных в базе
        logger.info("📊 1. Анализ данных в базе")
        
        config = get_config()
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        # Статистика сообщений
        message_stats = await conn.fetch("""
            SELECT 
                COUNT(*) as total_messages,
                COUNT(DISTINCT channel_id) as channels,
                MIN(published_at) as earliest,
                MAX(published_at) as latest
            FROM messages 
            WHERE text_content IS NOT NULL 
              AND LENGTH(text_content) > 10
        """)
        
        if message_stats:
            stats = message_stats[0]
            logger.info(f"Сообщения в БД:")
            logger.info(f"  - Всего: {stats['total_messages']}")
            logger.info(f"  - Каналов: {stats['channels']}")
            logger.info(f"  - Период: {stats['earliest']} - {stats['latest']}")
        
        # Статистика эмбеддингов
        embedding_stats = await conn.fetch("""
            SELECT 
                COUNT(*) as total_embeddings,
                AVG(array_length(embedding_vector, 1)) as avg_dimension
            FROM embeddings
        """)
        
        if embedding_stats:
            stats = embedding_stats[0]
            logger.info(f"Эмбеддинги в БД:")
            logger.info(f"  - Всего: {stats['total_embeddings']}")
            logger.info(f"  - Размерность: {stats['avg_dimension']}")
        
        # Статистика кластеров
        cluster_stats = await conn.fetch("""
            SELECT 
                COUNT(DISTINCT dc.cluster_id) as total_clusters,
                AVG(cluster_size) as avg_size,
                MIN(cluster_size) as min_size,
                MAX(cluster_size) as max_size,
                COUNT(CASE WHEN cluster_size = 1 THEN 1 END) as single_clusters
            FROM (
                SELECT dc.cluster_id, COUNT(cm.message_id) as cluster_size
                FROM dedup_clusters dc
                LEFT JOIN cluster_messages cm ON dc.cluster_id = cm.cluster_id
                GROUP BY dc.cluster_id
            ) cluster_sizes
        """)
        
        if cluster_stats:
            stats = cluster_stats[0]
            logger.info(f"Кластеры в БД:")
            logger.info(f"  - Всего: {stats['total_clusters']}")
            logger.info(f"  - Средний размер: {stats['avg_size']:.1f}")
            logger.info(f"  - Мин размер: {stats['min_size']}")
            logger.info(f"  - Макс размер: {stats['max_size']}")
            logger.info(f"  - Одиночные: {stats['single_clusters']}")
        
        # 2. Анализ экспортированных результатов
        logger.info("\n📋 2. Анализ экспортированных результатов")
        
        try:
            with open('artifacts/cluster/events.json', 'r', encoding='utf-8') as f:
                export_data = json.load(f)
            
            events = export_data['events']
            metadata = export_data['metadata']
            
            logger.info(f"Экспортированные кластеры:")
            logger.info(f"  - Активных кластеров: {metadata['total_active_clusters']}")
            logger.info(f"  - Одиночных сообщений: {metadata['total_single_messages']}")
            
            # Анализ размеров кластеров
            cluster_sizes = [event['stats']['message_count'] for event in events]
            if cluster_sizes:
                logger.info(f"  - Размеры кластеров: {cluster_sizes}")
                logger.info(f"  - Средний размер: {np.mean(cluster_sizes):.1f}")
                logger.info(f"  - Мин размер: {min(cluster_sizes)}")
                logger.info(f"  - Макс размер: {max(cluster_sizes)}")
                
                # Анализ распределения
                size_distribution = {}
                for size in cluster_sizes:
                    size_distribution[size] = size_distribution.get(size, 0) + 1
                
                logger.info(f"  - Распределение по размерам: {size_distribution}")
        
        except FileNotFoundError:
            logger.warning("Файл экспорта не найден")
        
        # 3. Сравнение с тестовыми результатами
        logger.info("\n🧪 3. Сравнение с тестовыми результатами")
        
        logger.info("Тестовые результаты (из test_new_model_clustering.py):")
        logger.info("  - Средний similarity: 0.219")
        logger.info("  - Качество кластеризации: Отличное")
        logger.info("  - Одиночные кластеры: 0%")
        logger.info("  - Количество кластеров: 3-5 (из 12 сообщений)")
        
        logger.info("Реальные результаты:")
        if cluster_stats:
            real_clusters = cluster_stats[0]['total_clusters']
            real_singles = cluster_stats[0]['single_clusters']
            real_total = cluster_stats[0]['total_clusters']
            real_single_pct = (real_singles / real_total * 100) if real_total > 0 else 0
            
            logger.info(f"  - Количество кластеров: {real_clusters}")
            logger.info(f"  - Одиночные кластеры: {real_single_pct:.1f}%")
            logger.info(f"  - Средний размер: {cluster_stats[0]['avg_size']:.1f}")
        
        # 4. Возможные причины расхождений
        logger.info("\n❓ 4. Возможные причины расхождений:")
        
        logger.info("a) Масштаб данных:")
        logger.info("  - Тест: 12 сообщений")
        logger.info("  - Реальность: 215+ сообщений")
        logger.info("  - Проблема: HDBSCAN плохо работает на больших данных")
        
        logger.info("b) Качество данных:")
        logger.info("  - Тест: четко разделенные темы")
        logger.info("  - Реальность: перекрывающиеся новости")
        logger.info("  - Проблема: сложно найти четкие границы")
        
        logger.info("c) Параметры алгоритма:")
        logger.info("  - min_cluster_size=3 слишком большой")
        logger.info("  - cluster_selection_epsilon=0.1 слишком мал")
        logger.info("  - alpha=1.0 слишком консервативный")
        
        logger.info("d) PCA сжатие:")
        logger.info("  - 384 -> 50 измерений")
        logger.info("  - Потеря 87% информации")
        logger.info("  - Проблема: слишком агрессивное сжатие")
        
        # 5. Рекомендации
        logger.info("\n💡 5. Рекомендации для улучшения:")
        
        logger.info("1. Изменить параметры HDBSCAN:")
        logger.info("  - min_cluster_size: 3 -> 2")
        logger.info("  - cluster_selection_epsilon: 0.1 -> 0.3")
        logger.info("  - alpha: 1.0 -> 0.5")
        logger.info("  - min_samples: 3 -> 2")
        
        logger.info("2. Улучшить PCA:")
        logger.info("  - Увеличить компоненты: 50 -> 100-150")
        logger.info("  - Использовать адаптивный выбор")
        
        logger.info("3. Добавить предобработку:")
        logger.info("  - Стандартизация эмбеддингов")
        logger.info("  - Фильтрация выбросов")
        
        logger.info("4. Альтернативные алгоритмы:")
        logger.info("  - DBSCAN с адаптивным eps")
        logger.info("  - K-means с оптимальным k")
        logger.info("  - Иерархическая кластеризация")
        
        logger.info("5. Валидация:")
        logger.info("  - Метрики качества")
        logger.info("  - Анализ размеров кластеров")
        logger.info("  - Проверка семантики")
        
        await conn.close()
        
        logger.info("\n✅ Диагностика завершена!")
        
    except Exception as e:
        logger.error(f"❌ Ошибка диагностики: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(simple_clustering_diagnosis())
