#!/usr/bin/env python3
"""
Полная переиндексация с новой моделью paraphrase-multilingual-MiniLM-L12-v2
"""

import asyncio
import logging
from pro_mode.embedding_service import embedding_service
from pro_mode.deduplication_service import clustering_service
from config_utils import get_config
import asyncpg

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def reindex_with_new_model():
    """Полная переиндексация с новой моделью"""
    try:
        logger.info("🚀 ПОЛНАЯ ПЕРЕИНДЕКСАЦИЯ С НОВОЙ МОДЕЛЬЮ")
        logger.info("=" * 60)
        
        # 1. Очистка старых данных
        logger.info("🧹 Очистка старых данных...")
        config = get_config()
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        # Очищаем кластеры и эмбеддинги
        await conn.execute("DELETE FROM cluster_messages")
        await conn.execute("DELETE FROM dedup_clusters")
        await conn.execute("DELETE FROM embeddings")
        
        # Очищаем Qdrant
        try:
            await embedding_service.qdrant.delete_collection("telegram_messages")
            logger.info("✅ Qdrant коллекция удалена")
        except Exception as e:
            logger.warning(f"Ошибка удаления Qdrant коллекции: {e}")
        
        # Создаем новую коллекцию с правильной размерностью
        await embedding_service.qdrant.create_collection(384)  # 384 для новой модели
        logger.info("✅ Новая Qdrant коллекция создана с размерностью 384")
        
        await conn.close()
        
        # 2. Получаем все сообщения для переиндексации
        logger.info("📊 Получение сообщений для переиндексации...")
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        messages = await conn.fetch("""
            SELECT m.id, m.text_content, m.channel_id, m.published_at
            FROM messages m
            WHERE m.text_content IS NOT NULL 
              AND LENGTH(m.text_content) > 10
            ORDER BY m.published_at DESC
        """)
        
        total_messages = len(messages)
        logger.info(f"📊 Найдено {total_messages} сообщений для переиндексации")
        
        await conn.close()
        
        # 3. Переиндексация сообщений
        logger.info("🔄 Начинаем переиндексацию...")
        processed = 0
        indexed = 0
        
        for i, message in enumerate(messages):
            try:
                # Обрабатываем сообщение через embedding_service
                await embedding_service.process_message(
                    message_id=message['id'],
                    text=message['text_content'],
                    channel_id=message['channel_id'],
                    published_at=message['published_at'].isoformat()
                )
                
                indexed += 1
                processed += 1
                
                if processed % 50 == 0:
                    logger.info(f"📈 Обработано {processed}/{total_messages} сообщений ({processed/total_messages*100:.1f}%)")
                    
            except Exception as e:
                logger.error(f"❌ Ошибка обработки сообщения {message['id']}: {e}")
                processed += 1
                continue
        
        logger.info(f"✅ Переиндексация завершена: {indexed}/{total_messages} сообщений проиндексировано")
        
        # 4. Запуск кластеризации
        logger.info("🎯 Запуск кластеризации с новой моделью...")
        
        result = await clustering_service.run_clustering(
            limit=total_messages,
            min_cluster_size=2,
            pca_dimensions=50,
            time_window_days=30
        )
        
        if result.get('status') == 'ok':
            logger.info(f"✅ Кластеризация завершена:")
            logger.info(f"  📊 Создано кластеров: {result.get('clusters_created', 0)}")
            logger.info(f"  📊 Обработано сообщений: {result.get('messages_processed', 0)}")
            logger.info(f"  📊 Шумовых сообщений: {result.get('noise_messages', 0)}")
            
            metrics = result.get('metrics', {})
            if metrics:
                logger.info(f"  📈 Silhouette score: {metrics.get('silhouette_score', 'N/A')}")
                logger.info(f"  📈 PCA variance: {metrics.get('pca_variance_explained', 'N/A')}")
        else:
            logger.error(f"❌ Ошибка кластеризации: {result.get('message', 'Unknown error')}")
        
        # 5. Финальная статистика
        logger.info("📊 Финальная статистика:")
        stats = await clustering_service.get_clustering_statistics()
        logger.info(f"  📊 Всего кластеров: {stats.get('total_clusters', 0)}")
        logger.info(f"  📊 Сообщений в кластерах: {stats.get('total_messages_in_clusters', 0)}")
        logger.info(f"  📊 Средний размер кластера: {stats.get('avg_cluster_size', 0)}")
        logger.info(f"  📊 Максимальный размер: {stats.get('max_cluster_size', 0)}")
        
        sim_stats = stats.get('similarity_score', {})
        if sim_stats:
            logger.info(f"  📈 Средний similarity: {sim_stats.get('avg', 0)}")
            logger.info(f"  📈 Мин similarity: {sim_stats.get('min', 0)}")
            logger.info(f"  📈 Макс similarity: {sim_stats.get('max', 0)}")
        
        logger.info("🎉 ПЕРЕИНДЕКСАЦИЯ ЗАВЕРШЕНА УСПЕШНО!")
        logger.info("Новая модель paraphrase-multilingual-MiniLM-L12-v2 готова к использованию")
        
    except Exception as e:
        logger.error(f"❌ Ошибка переиндексации: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(reindex_with_new_model())
