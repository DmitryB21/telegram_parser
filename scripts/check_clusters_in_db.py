#!/usr/bin/env python3
"""
Проверка кластеров в БД
"""
import asyncio
from config_utils import get_config
import asyncpg

async def check_clusters_in_db():
    """Проверка кластеров в БД"""
    print("🔍 Проверка кластеров в БД")
    print("=" * 40)
    
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # Проверяем кластеры
        clusters = await conn.fetch("""
            SELECT 
                cluster_id,
                title,
                created_at,
                stats->>'message_count' as message_count,
                stats->>'channel_count' as channel_count
            FROM dedup_clusters
            ORDER BY created_at DESC
            LIMIT 10
        """)
        
        print(f"📊 Найдено кластеров: {len(clusters)}")
        
        if clusters:
            print(f"\n🔍 Последние кластеры:")
            for i, cluster in enumerate(clusters, 1):
                print(f"{i}. ID: {cluster['cluster_id'][:8]}...")
                print(f"   Заголовок: {cluster['title'][:100]}...")
                print(f"   Создан: {cluster['created_at']}")
                print(f"   Сообщений: {cluster['message_count']}")
                print(f"   Каналов: {cluster['channel_count']}")
                print()
        
        # Проверяем сообщения в кластерах
        cluster_messages = await conn.fetch("""
            SELECT 
                cm.cluster_id,
                COUNT(*) as message_count,
                array_agg(cm.message_id ORDER BY cm.message_id) as message_ids
            FROM cluster_messages cm
            GROUP BY cm.cluster_id
            ORDER BY message_count DESC
            LIMIT 10
        """)
        
        print(f"📊 Сообщения в кластерах:")
        for i, cm in enumerate(cluster_messages, 1):
            print(f"{i}. Кластер {cm['cluster_id'][:8]}...: {cm['message_count']} сообщений")
            print(f"   ID сообщений: {cm['message_ids'][:5]}{'...' if len(cm['message_ids']) > 5 else ''}")
        
        # Статистика
        total_clusters = await conn.fetchval("SELECT COUNT(*) FROM dedup_clusters")
        total_messages_in_clusters = await conn.fetchval("SELECT COUNT(*) FROM cluster_messages")
        
        print(f"\n📈 Общая статистика:")
        print(f"Всего кластеров: {total_clusters}")
        print(f"Всего сообщений в кластерах: {total_messages_in_clusters}")
        
    except Exception as e:
        print(f"❌ Ошибка проверки: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(check_clusters_in_db())
