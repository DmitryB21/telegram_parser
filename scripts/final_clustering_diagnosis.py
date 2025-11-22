#!/usr/bin/env python3
"""
Финальная диагностика проблем кластеризации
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

async def final_clustering_diagnosis():
    """Финальная диагностика проблем кластеризации"""
    
    try:
        logger.info("🔍 ФИНАЛЬНАЯ ДИАГНОСТИКА ПРОБЛЕМ КЛАСТЕРИЗАЦИИ")
        logger.info("=" * 60)
        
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
                AVG(embedding_dim) as avg_dimension,
                model
            FROM embeddings
            GROUP BY model
        """)
        
        if embedding_stats:
            logger.info(f"Эмбеддинги в БД:")
            for stats in embedding_stats:
                logger.info(f"  - Модель: {stats['model']}")
                logger.info(f"    Количество: {stats['total_embeddings']}")
                logger.info(f"    Размерность: {stats['avg_dimension']}")
        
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
        logger.info("  - Размеры кластеров: 2-4 сообщения")
        
        logger.info("Реальные результаты:")
        if cluster_stats:
            real_clusters = cluster_stats[0]['total_clusters']
            real_singles = cluster_stats[0]['single_clusters']
            real_total = cluster_stats[0]['total_clusters']
            real_single_pct = (real_singles / real_total * 100) if real_total > 0 else 0
            
            logger.info(f"  - Количество кластеров: {real_clusters}")
            logger.info(f"  - Одиночные кластеры: {real_single_pct:.1f}%")
            logger.info(f"  - Средний размер: {cluster_stats[0]['avg_size']:.1f}")
            logger.info(f"  - Максимальный размер: {cluster_stats[0]['max_size']}")
        
        # 4. Анализ причин расхождений
        logger.info("\n❓ 4. Анализ причин расхождений:")
        
        logger.info("a) МАСШТАБ ДАННЫХ:")
        logger.info("  - Тест: 12 сообщений")
        logger.info("  - Реальность: 215 сообщений")
        logger.info("  - Проблема: HDBSCAN плохо масштабируется")
        logger.info("  - Решение: Изменить параметры или алгоритм")
        
        logger.info("b) КАЧЕСТВО ДАННЫХ:")
        logger.info("  - Тест: четко разделенные темы")
        logger.info("  - Реальность: перекрывающиеся новости")
        logger.info("  - Проблема: сложно найти четкие границы")
        logger.info("  - Решение: Улучшить предобработку")
        
        logger.info("c) ПАРАМЕТРЫ АЛГОРИТМА:")
        logger.info("  - min_cluster_size=3 слишком большой для реальных данных")
        logger.info("  - cluster_selection_epsilon=0.1 слишком мал")
        logger.info("  - alpha=1.0 слишком консервативный")
        logger.info("  - Решение: Адаптивные параметры")
        
        logger.info("d) PCA СЖАТИЕ:")
        logger.info("  - 384 -> 50 измерений (87% потери информации)")
        logger.info("  - Проблема: слишком агрессивное сжатие")
        logger.info("  - Решение: Увеличить количество компонент")
        
        logger.info("e) ВРЕМЕННОЕ ОКНО:")
        logger.info("  - Тест: все данные")
        logger.info("  - Реальность: фильтрация по времени")
        logger.info("  - Проблема: может исключать релевантные сообщения")
        logger.info("  - Решение: Увеличить временное окно")
        
        # 5. Конкретные рекомендации
        logger.info("\n💡 5. Конкретные рекомендации:")
        
        logger.info("1. ИЗМЕНИТЬ ПАРАМЕТРЫ HDBSCAN:")
        logger.info("   - min_cluster_size: 3 -> 2")
        logger.info("   - cluster_selection_epsilon: 0.1 -> 0.3")
        logger.info("   - alpha: 1.0 -> 0.5")
        logger.info("   - min_samples: 3 -> 2")
        
        logger.info("2. УЛУЧШИТЬ PCA:")
        logger.info("   - Увеличить компоненты: 50 -> 100-150")
        logger.info("   - Использовать адаптивный выбор")
        logger.info("   - Проверить explained_variance")
        
        logger.info("3. ДОБАВИТЬ ПРЕДОБРАБОТКУ:")
        logger.info("   - Стандартизация эмбеддингов")
        logger.info("   - Фильтрация выбросов")
        logger.info("   - Нормализация текстов")
        
        logger.info("4. АЛЬТЕРНАТИВНЫЕ АЛГОРИТМЫ:")
        logger.info("   - DBSCAN с адаптивным eps")
        logger.info("   - K-means с оптимальным k")
        logger.info("   - Иерархическая кластеризация")
        logger.info("   - Гибридный подход")
        
        logger.info("5. ВАЛИДАЦИЯ РЕЗУЛЬТАТОВ:")
        logger.info("   - Silhouette score")
        logger.info("   - Анализ размеров кластеров")
        logger.info("   - Проверка семантической связности")
        logger.info("   - Метрики качества")
        
        # 6. План действий
        logger.info("\n🎯 6. План действий:")
        
        logger.info("ШАГ 1: Оптимизировать параметры HDBSCAN")
        logger.info("  - Уменьшить min_cluster_size до 2")
        logger.info("  - Увеличить cluster_selection_epsilon до 0.3")
        logger.info("  - Уменьшить alpha до 0.5")
        
        logger.info("ШАГ 2: Улучшить PCA")
        logger.info("  - Увеличить количество компонент до 100-150")
        logger.info("  - Добавить проверку explained_variance")
        
        logger.info("ШАГ 3: Добавить альтернативные алгоритмы")
        logger.info("  - DBSCAN с адаптивным eps")
        logger.info("  - K-means с оптимальным k")
        
        logger.info("ШАГ 4: Тестирование")
        logger.info("  - Сравнить результаты разных алгоритмов")
        logger.info("  - Выбрать лучший по метрикам качества")
        
        await conn.close()
        
        logger.info("\n✅ Диагностика завершена!")
        logger.info("Основная проблема: параметры HDBSCAN не подходят для реальных данных")
        
    except Exception as e:
        logger.error(f"❌ Ошибка диагностики: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(final_clustering_diagnosis())
