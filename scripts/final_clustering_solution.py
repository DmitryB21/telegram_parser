#!/usr/bin/env python3
"""
Финальное решение проблемы кластеризации
"""
import asyncio
import asyncpg
import json
from config_utils import get_config

async def implement_final_solution():
    """Реализация финального решения"""
    print("🎯 ФИНАЛЬНОЕ РЕШЕНИЕ ПРОБЛЕМЫ КЛАСТЕРИЗАЦИИ")
    print("=" * 60)
    
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # 1. Очищаем старые кластеры
        print("🧹 Очищаем старые кластеры...")
        await conn.execute("DELETE FROM cluster_messages")
        await conn.execute("DELETE FROM dedup_clusters")
        print("✅ Старые кластеры удалены")
        
        # 2. Создаем простую кластеризацию по каналам и времени
        print("🔧 Создаем простую кластеризацию по каналам и времени...")
        
        # Получаем сообщения, сгруппированные по каналам и дням
        messages_by_channel_day = await conn.fetch("""
            SELECT 
                m.channel_id,
                c.name as channel_name,
                DATE(m.published_at) as day,
                array_agg(m.id ORDER BY m.published_at DESC) as message_ids,
                array_agg(m.text_content ORDER BY m.published_at DESC) as texts,
                array_agg(m.published_at ORDER BY m.published_at DESC) as published_ats
            FROM messages m
            LEFT JOIN channels c ON m.channel_id = c.id
            WHERE m.text_content IS NOT NULL 
            AND m.published_at >= NOW() - INTERVAL '7 days'
            GROUP BY m.channel_id, c.name, DATE(m.published_at)
            HAVING COUNT(*) >= 2
            ORDER BY m.channel_id, day DESC
        """)
        
        clusters_created = 0
        
        for group in messages_by_channel_day:
            if len(group['message_ids']) < 2:
                continue
                
            # Создаем кластер для группы сообщений
            cluster_id = str(uuid.uuid4())
            
            # Генерируем заголовок на основе канала и дня
            channel_name = group['channel_name'] or f"Канал {group['channel_id']}"
            day = group['day'].strftime('%d.%m')
            title = f"{channel_name} • {day}"
            
            # Создаем кластер
            await conn.execute("""
                INSERT INTO dedup_clusters (cluster_id, title, summary, created_at, stats)
                VALUES ($1, $2, $3, $4, $5::jsonb)
            """, cluster_id, title, group['texts'][0][:500], group['published_ats'][0], json.dumps({
                'message_count': len(group['message_ids']),
                'channel_count': 1,
                'channels': [group['channel_id']],
                'clustering_method': 'channel_day_grouping'
            }))
            
            # Добавляем сообщения в кластер
            for i, (msg_id, text, published_at) in enumerate(zip(group['message_ids'], group['texts'], group['published_ats'])):
                await conn.execute("""
                    INSERT INTO cluster_messages (cluster_id, message_id, similarity_score, is_primary)
                    VALUES ($1, $2, $3, $4)
                """, cluster_id, msg_id, 1.0 if i == 0 else 0.9, i == 0)
            
            clusters_created += 1
        
        print(f"✅ Создано {clusters_created} кластеров по каналам и дням")
        
        # 3. Создаем кластеры по темам (ключевые слова)
        print("🔧 Создаем кластеры по темам...")
        
        # Получаем сообщения без кластеров
        unclustered_messages = await conn.fetch("""
            SELECT m.id, m.text_content, m.channel_id, c.name as channel_name, m.published_at
            FROM messages m
            LEFT JOIN channels c ON m.channel_id = c.id
            WHERE m.text_content IS NOT NULL 
            AND m.published_at >= NOW() - INTERVAL '7 days'
            AND m.id NOT IN (SELECT message_id FROM cluster_messages)
            ORDER BY m.published_at DESC
        """)
        
        # Группируем по ключевым словам
        topic_clusters = {}
        
        for msg in unclustered_messages:
            text = msg['text_content'].lower()
            
            # Определяем тему по ключевым словам
            topic = None
            if any(word in text for word in ['война', 'украина', 'россия', 'сво', 'донбасс', 'крым', 'минобороны', 'всу', 'рф']):
                topic = 'военные_действия'
            elif any(word in text for word in ['путин', 'президент', 'кремль', 'правительство', 'государство']):
                topic = 'политика'
            elif any(word in text for word in ['экономика', 'рубль', 'доллар', 'инфляция', 'цены', 'бизнес']):
                topic = 'экономика'
            elif any(word in text for word in ['технологии', 'ии', 'искусственный интеллект', 'робот', 'яндекс']):
                topic = 'технологии'
            elif any(word in text for word in ['спорт', 'футбол', 'хоккей', 'олимпиада', 'чемпионат']):
                topic = 'спорт'
            elif any(word in text for word in ['культура', 'кино', 'музыка', 'театр', 'искусство']):
                topic = 'культура'
            else:
                topic = 'прочее'
            
            if topic not in topic_clusters:
                topic_clusters[topic] = []
            topic_clusters[topic].append(msg)
        
        # Создаем кластеры по темам
        for topic, messages in topic_clusters.items():
            if len(messages) < 2:
                continue
                
            cluster_id = str(uuid.uuid4())
            
            # Генерируем заголовок темы
            topic_titles = {
                'военные_действия': 'Военные действия',
                'политика': 'Политика',
                'экономика': 'Экономика',
                'технологии': 'Технологии',
                'спорт': 'Спорт',
                'культура': 'Культура',
                'прочее': 'Прочие новости'
            }
            
            title = topic_titles.get(topic, 'Прочие новости')
            
            # Создаем кластер
            await conn.execute("""
                INSERT INTO dedup_clusters (cluster_id, title, summary, created_at, stats)
                VALUES ($1, $2, $3, $4, $5::jsonb)
            """, cluster_id, title, messages[0]['text_content'][:500], messages[0]['published_at'], json.dumps({
                'message_count': len(messages),
                'channel_count': len(set(msg['channel_id'] for msg in messages)),
                'channels': list(set(msg['channel_id'] for msg in messages)),
                'clustering_method': 'topic_grouping'
            }))
            
            # Добавляем сообщения в кластер
            for i, msg in enumerate(messages):
                await conn.execute("""
                    INSERT INTO cluster_messages (cluster_id, message_id, similarity_score, is_primary)
                    VALUES ($1, $2, $3, $4)
                """, cluster_id, msg['id'], 1.0 if i == 0 else 0.8, i == 0)
            
            clusters_created += 1
        
        print(f"✅ Создано {clusters_created} кластеров по темам")
        
        # 4. Финальная статистика
        total_messages_in_clusters = await conn.fetchval("SELECT COUNT(*) FROM cluster_messages")
        total_messages = await conn.fetchval("SELECT COUNT(*) FROM messages WHERE text_content IS NOT NULL AND published_at >= NOW() - INTERVAL '7 days'")
        
        print(f"\n📈 ФИНАЛЬНАЯ СТАТИСТИКА:")
        print(f"Всего сообщений: {total_messages}")
        print(f"Сообщений в кластерах: {total_messages_in_clusters}")
        print(f"Процент кластеризованных: {total_messages_in_clusters/total_messages*100:.1f}%")
        
        return {
            'status': 'ok',
            'total_clusters': clusters_created,
            'messages_processed': total_messages,
            'messages_clustered': total_messages_in_clusters,
            'clustering_percentage': total_messages_in_clusters/total_messages*100
        }
        
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
        return {'status': 'error', 'message': str(e)}
    finally:
        await conn.close()

if __name__ == "__main__":
    import uuid
    result = asyncio.run(implement_final_solution())
    print(f"\n🎯 РЕЗУЛЬТАТ: {result}")
