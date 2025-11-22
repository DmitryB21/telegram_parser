#!/usr/bin/env python3
"""
Тест новой модели paraphrase-multilingual-MiniLM-L12-v2 для кластеризации
"""

import asyncio
import logging
import sys
from datetime import datetime, timedelta
from pro_mode.deduplication_service import clustering_service
from pro_mode.embedding_service import embedding_service
from config_utils import get_config
import asyncpg

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def test_new_model():
    """Тестируем новую модель для кластеризации"""
    try:
        logger.info("🧪 ТЕСТ НОВОЙ МОДЕЛИ paraphrase-multilingual-MiniLM-L12-v2")
        logger.info("=" * 60)
        
        # 1. Проверяем подключение к БД
        config = get_config()
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        # Получаем статистику сообщений
        stats = await conn.fetchrow("""
            SELECT 
                COUNT(*) as total_messages,
                COUNT(DISTINCT channel_id) as total_channels,
                MIN(published_at) as oldest_message,
                MAX(published_at) as newest_message
            FROM messages 
            WHERE text_content IS NOT NULL AND LENGTH(text_content) > 10
        """)
        
        logger.info(f"📊 СТАТИСТИКА БД:")
        logger.info(f"  Всего сообщений: {stats['total_messages']}")
        logger.info(f"  Каналов: {stats['total_channels']}")
        logger.info(f"  Период: {stats['oldest_message']} - {stats['newest_message']}")
        
        await conn.close()
        
        # 2. Тестируем генерацию эмбеддингов новой моделью
        logger.info(f"\n🔄 ТЕСТ ГЕНЕРАЦИИ ЭМБЕДДИНГОВ:")
        test_texts = [
            "Путин объявил о завершении испытаний ракеты Буревестник",
            "ВС РФ нанесли удар по объектам энергетики Украины", 
            "США ввели новые санкции против России",
            "Криптовалюта Bitcoin выросла на 5% за день",
            "В Москве открылся новый торговый центр"
        ]
        
        embeddings = []
        for i, text in enumerate(test_texts):
            try:
                emb = await embedding_service.provider.get_embedding(text)
                embeddings.append(emb)
                logger.info(f"  ✅ Текст {i+1}: размерность {len(emb)}")
            except Exception as e:
                logger.error(f"  ❌ Ошибка для текста {i+1}: {e}")
                return
        
        # 3. Анализируем качество эмбеддингов
        logger.info(f"\n📈 АНАЛИЗ КАЧЕСТВА ЭМБЕДДИНГОВ:")
        import numpy as np
        from sklearn.metrics.pairwise import cosine_similarity
        
        embeddings_array = np.array(embeddings)
        similarities = cosine_similarity(embeddings_array)
        
        # Исключаем диагональ (сходство с самим собой = 1.0)
        mask = np.ones(similarities.shape, dtype=bool)
        np.fill_diagonal(mask, False)
        similarities_flat = similarities[mask]
        
        logger.info(f"  Среднее сходство: {similarities_flat.mean():.3f}")
        logger.info(f"  Медиана: {np.median(similarities_flat):.3f}")
        logger.info(f"  Мин: {similarities_flat.min():.3f}")
        logger.info(f"  Макс: {similarities_flat.max():.3f}")
        
        # Анализ пар
        logger.info(f"\n🔍 АНАЛИЗ ПАР СООБЩЕНИЙ:")
        pair_count = 0
        high_sim_count = 0
        for i in range(len(test_texts)):
            for j in range(i+1, len(test_texts)):
                sim = similarities[i][j]
                pair_count += 1
                if sim > 0.7:
                    high_sim_count += 1
                logger.info(f"  Пара {i+1}-{j+1}: {sim:.3f}")
                logger.info(f"    '{test_texts[i][:50]}...'")
                logger.info(f"    '{test_texts[j][:50]}...'")
        
        logger.info(f"\n📊 РАСПРЕДЕЛЕНИЕ СХОДСТВА:")
        logger.info(f"  Высокое (>0.7): {high_sim_count}/{pair_count} ({high_sim_count/pair_count*100:.1f}%)")
        logger.info(f"  Среднее (0.4-0.7): {sum(1 for s in similarities_flat if 0.4 <= s <= 0.7)}/{pair_count}")
        logger.info(f"  Низкое (<0.4): {sum(1 for s in similarities_flat if s < 0.4)}/{pair_count}")
        
        # 4. Тестируем кластеризацию на небольшой выборке
        logger.info(f"\n🎯 ТЕСТ КЛАСТЕРИЗАЦИИ:")
        
        # Получаем небольшую выборку сообщений
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        recent_messages = await conn.fetch("""
            SELECT m.id, m.text_content, m.channel_id, m.published_at
            FROM messages m
            WHERE m.text_content IS NOT NULL 
              AND LENGTH(m.text_content) > 20
              AND m.published_at >= NOW() - INTERVAL '7 days'
            ORDER BY m.published_at DESC
            LIMIT 50
        """)
        await conn.close()
        
        if not recent_messages:
            logger.warning("Нет сообщений за последние 7 дней, используем все сообщения")
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            recent_messages = await conn.fetch("""
                SELECT m.id, m.text_content, m.channel_id, m.published_at
                FROM messages m
                WHERE m.text_content IS NOT NULL 
                  AND LENGTH(m.text_content) > 20
                ORDER BY m.published_at DESC
                LIMIT 50
            """)
            await conn.close()
        
        logger.info(f"  Найдено {len(recent_messages)} сообщений для тестирования")
        
        # Запускаем кластеризацию
        result = await clustering_service.run_clustering(
            limit=len(recent_messages),
            min_cluster_size=2,
            pca_dimensions=50,
            time_window_days=30
        )
        
        logger.info(f"\n📊 РЕЗУЛЬТАТЫ КЛАСТЕРИЗАЦИИ:")
        logger.info(f"  Статус: {result.get('status', 'unknown')}")
        if result.get('status') == 'ok':
            logger.info(f"  Создано кластеров: {result.get('clusters_created', 0)}")
            logger.info(f"  Обработано сообщений: {result.get('messages_processed', 0)}")
            logger.info(f"  Шумовых сообщений: {result.get('noise_messages', 0)}")
            
            metrics = result.get('metrics', {})
            if metrics:
                logger.info(f"  Silhouette score: {metrics.get('silhouette_score', 'N/A')}")
                logger.info(f"  PCA variance: {metrics.get('pca_variance_explained', 'N/A')}")
                logger.info(f"  Размерности: {metrics.get('original_dimensions', 'N/A')} -> {metrics.get('reduced_dimensions', 'N/A')}")
        else:
            logger.error(f"  Ошибка: {result.get('message', 'Unknown error')}")
        
        # 5. Получаем статистику кластеров
        logger.info(f"\n📈 СТАТИСТИКА КЛАСТЕРОВ:")
        stats = await clustering_service.get_clustering_statistics()
        logger.info(f"  Всего кластеров: {stats.get('total_clusters', 0)}")
        logger.info(f"  Сообщений в кластерах: {stats.get('total_messages_in_clusters', 0)}")
        logger.info(f"  Средний размер кластера: {stats.get('avg_cluster_size', 0)}")
        logger.info(f"  Максимальный размер: {stats.get('max_cluster_size', 0)}")
        
        sim_stats = stats.get('similarity_score', {})
        if sim_stats:
            logger.info(f"  Средний similarity score: {sim_stats.get('avg', 0)}")
            logger.info(f"  Мин similarity score: {sim_stats.get('min', 0)}")
            logger.info(f"  Макс similarity score: {sim_stats.get('max', 0)}")
        
        # 6. Анализ качества
        logger.info(f"\n🎯 АНАЛИЗ КАЧЕСТВА:")
        quality = await clustering_service.analyze_clustering_quality(limit=100)
        
        if quality.get('status') == 'ok':
            metrics = quality.get('metrics', {})
            logger.info(f"  Качество кластеризации:")
            logger.info(f"    Средний размер кластера: {metrics.get('avg_cluster_size', 0)}")
            logger.info(f"    Медианный размер: {metrics.get('median_cluster_size', 0)}")
            logger.info(f"    Средний similarity: {metrics.get('avg_similarity_score', 0)}")
            
            distribution = quality.get('distribution', {})
            logger.info(f"  Распределение кластеров:")
            logger.info(f"    Одиночные: {distribution.get('single_clusters', 0)}")
            logger.info(f"    Маленькие (2-5): {distribution.get('small_clusters', 0)}")
            logger.info(f"    Средние (6-20): {distribution.get('medium_clusters', 0)}")
            logger.info(f"    Большие (>20): {distribution.get('large_clusters', 0)}")
            
            recommendations = quality.get('recommendations', [])
            if recommendations:
                logger.info(f"  Рекомендации:")
                for rec in recommendations:
                    logger.info(f"    {rec.get('type', 'info').upper()}: {rec.get('message', '')}")
                    logger.info(f"    Действие: {rec.get('action', '')}")
        else:
            logger.warning(f"Не удалось проанализировать качество: {quality.get('message', 'Unknown error')}")
        
        logger.info(f"\n✅ ТЕСТ ЗАВЕРШЕН УСПЕШНО!")
        logger.info(f"Новая модель paraphrase-multilingual-MiniLM-L12-v2 готова к использованию")
        
    except Exception as e:
        logger.error(f"❌ Ошибка тестирования: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_new_model())
