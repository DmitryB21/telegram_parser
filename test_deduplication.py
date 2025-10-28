#!/usr/bin/env python3
"""
Тестирование дедупликации - проверка порогов схожести и алгоритма
"""

import asyncio
import asyncpg
from config_utils import get_config
from pro_mode.deduplication_service import deduplication_service
from pro_mode.embedding_service import embedding_service
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def test_similarity_thresholds():
    """Тестируем разные пороги схожести"""
    
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # Получаем несколько сообщений для тестирования
        messages = await conn.fetch("""
            SELECT id, text_content, channel_id, published_at
            FROM messages 
            WHERE text_content IS NOT NULL AND LENGTH(text_content) > 50
            ORDER BY published_at DESC
            LIMIT 10
        """)
        
        print(f"🔍 Тестируем дедупликацию на {len(messages)} сообщениях")
        print("=" * 60)
        
        # Тестируем разные пороги
        thresholds = [0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9]
        
        for threshold in thresholds:
            print(f"\n📊 Тестируем порог схожести: {threshold}")
            print("-" * 40)
            
            # Временно устанавливаем порог
            old_threshold = deduplication_service.similarity_threshold
            deduplication_service.similarity_threshold = threshold
            
            clustered_count = 0
            new_clusters = 0
            
            for i, message in enumerate(messages[:5]):  # Тестируем на первых 5 сообщениях
                try:
                    # Ищем похожие сообщения
                    embedding = await embedding_service.provider.get_embedding(message['text_content'])
                    similar_messages = await deduplication_service._find_similar_messages(
                        embedding, message['published_at'], limit=5
                    )
                    
                    print(f"  📝 Сообщение {message['id']}: {message['text_content'][:50]}...")
                    
                    if similar_messages:
                        best_score = similar_messages[0]['score']
                        print(f"    🎯 Лучший score: {best_score:.3f}")
                        
                        if best_score >= threshold:
                            print(f"    ✅ Будет добавлено к кластеру (score >= {threshold})")
                            clustered_count += 1
                        else:
                            print(f"    ❌ Создан новый кластер (score < {threshold})")
                            new_clusters += 1
                    else:
                        print(f"    ❌ Похожих сообщений не найдено")
                        new_clusters += 1
                        
                except Exception as e:
                    print(f"    ❌ Ошибка: {e}")
            
            print(f"\n📈 Результат для порога {threshold}:")
            print(f"   🔄 Кластеризовано: {clustered_count}")
            print(f"   🆕 Новых кластеров: {new_clusters}")
            
            # Восстанавливаем старый порог
            deduplication_service.similarity_threshold = old_threshold
            
    finally:
        await conn.close()

async def test_existing_clusters():
    """Проверяем существующие кластеры"""
    
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # Проверяем размеры кластеров
        cluster_sizes = await conn.fetch("""
            SELECT 
                cluster_id,
                COUNT(*) as size,
                array_agg(cm.message_id ORDER BY cm.added_at) as message_ids
            FROM cluster_messages cm
            GROUP BY cluster_id
            ORDER BY size DESC
            LIMIT 10
        """)
        
        print(f"\n🔍 АНАЛИЗ СУЩЕСТВУЮЩИХ КЛАСТЕРОВ:")
        print("=" * 60)
        
        for cluster in cluster_sizes:
            print(f"\n🔄 Кластер {cluster['cluster_id'][:8]}...")
            print(f"   📊 Размер: {cluster['size']} сообщений")
            print(f"   📝 ID сообщений: {cluster['message_ids'][:5]}{'...' if len(cluster['message_ids']) > 5 else ''}")
            
            # Проверяем payload в Qdrant для первого сообщения
            if cluster['message_ids']:
                first_message_id = cluster['message_ids'][0]
                try:
                    # Получаем данные из Qdrant через scroll (поиск по ID точки)
                    try:
                        # Используем scroll для получения точки по ID
                        scroll_results = embedding_service.qdrant.client.scroll(
                            collection_name="telegram_messages",
                            scroll_filter={
                                "must": [{
                                    "key": "message_id",
                                    "match": {"value": first_message_id}
                                }]
                            },
                            limit=1,
                            with_payload=True,
                            with_vectors=False
                        )
                        
                        if scroll_results and len(scroll_results[0]) > 0:
                            point = scroll_results[0][0]
                            payload = point.payload
                            qdrant_cluster_id = payload.get('cluster_id')
                            print(f"   🎯 Qdrant cluster_id: {qdrant_cluster_id[:8] if qdrant_cluster_id else 'None'}...")
                            
                            if qdrant_cluster_id != cluster['cluster_id']:
                                print(f"   ⚠️  НЕСООТВЕТСТВИЕ! PostgreSQL: {cluster['cluster_id'][:8]}..., Qdrant: {qdrant_cluster_id[:8] if qdrant_cluster_id else 'None'}...")
                            else:
                                print(f"   ✅ Соответствие с Qdrant")
                        else:
                            print(f"   ❌ Сообщение не найдено в Qdrant")
                            
                    except Exception as e:
                        print(f"   ❌ Ошибка проверки Qdrant: {e}")
                        
                except Exception as e:
                    print(f"   ❌ Ошибка проверки Qdrant: {e}")
        
    finally:
        await conn.close()

async def main():
    """Основная функция тестирования"""
    
    print("🧪 ТЕСТИРОВАНИЕ ДЕДУПЛИКАЦИИ")
    print("=" * 60)
    
    # Тест 1: Проверяем существующие кластеры
    await test_existing_clusters()
    
    # Тест 2: Тестируем разные пороги схожести
    await test_similarity_thresholds()
    
    print(f"\n✅ Тестирование завершено!")

if __name__ == "__main__":
    asyncio.run(main())
