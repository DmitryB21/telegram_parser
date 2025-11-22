#!/usr/bin/env python3
"""
Скрипт для анализа данных в базе данных после индексации
"""

import asyncio
import asyncpg
from config_utils import get_config
import json
from datetime import datetime, timedelta

async def analyze_database():
    """Анализ данных в базе данных"""
    try:
        config = get_config()
        
        # Получаем DSN из конфигурации
        dsn = config['postgresql']['dsn']
        if dsn.startswith('ENV:'):
            import os
            dsn = os.getenv(dsn[4:])
        
        if not dsn:
            raise Exception("PostgreSQL DSN не найден в переменных окружения")
        
        conn = await asyncpg.connect(dsn)
        
        print("🔍 АНАЛИЗ ДАННЫХ В БАЗЕ ДАННЫХ")
        print("=" * 50)
        
        # 1. Общая статистика по таблицам
        print("\n📊 ОБЩАЯ СТАТИСТИКА ПО ТАБЛИЦАМ:")
        print("-" * 40)
        
        tables = ['channels', 'messages', 'embeddings', 'message_topics', 'cluster_messages', 'dedup_clusters']
        for table in tables:
            try:
                count = await conn.fetchval(f'SELECT COUNT(*) FROM {table}')
                print(f"📋 {table}: {count:,} записей")
            except Exception as e:
                print(f"❌ {table}: ошибка - {e}")
        
        # 2. Анализ каналов
        print("\n📺 АНАЛИЗ КАНАЛОВ:")
        print("-" * 40)
        
        channels_stats = await conn.fetch("""
            SELECT 
                c.username,
                c.name,
                COUNT(m.id) as message_count,
                MIN(m.published_at) as first_message,
                MAX(m.published_at) as last_message
            FROM channels c
            LEFT JOIN messages m ON c.id = m.channel_id
            GROUP BY c.id, c.username, c.name
            ORDER BY message_count DESC
        """)
        
        print(f"📊 Всего каналов: {len(channels_stats)}")
        for channel in channels_stats:
            print(f"  📺 {channel['name']} ({channel['username']}): {channel['message_count']} сообщений")
            if channel['first_message']:
                print(f"      📅 Период: {channel['first_message'].strftime('%Y-%m-%d')} - {channel['last_message'].strftime('%Y-%m-%d')}")
        
        # 3. Анализ сообщений
        print("\n💬 АНАЛИЗ СООБЩЕНИЙ:")
        print("-" * 40)
        
        # Общая статистика сообщений
        total_messages = await conn.fetchval('SELECT COUNT(*) FROM messages')
        messages_with_text = await conn.fetchval('SELECT COUNT(*) FROM messages WHERE text_content IS NOT NULL AND text_content != \'\'')
        messages_with_embeddings = await conn.fetchval('SELECT COUNT(*) FROM embeddings')
        
        print(f"📊 Всего сообщений: {total_messages:,}")
        print(f"📝 С текстом: {messages_with_text:,}")
        print(f"🔍 С эмбеддингами: {messages_with_embeddings:,}")
        print(f"📈 Процент проиндексированных: {(messages_with_embeddings/messages_with_text*100):.1f}%" if messages_with_text > 0 else "📈 Процент проиндексированных: 0%")
        
        # Статистика по датам
        date_stats = await conn.fetch("""
            SELECT 
                DATE(published_at) as date,
                COUNT(*) as message_count
            FROM messages 
            WHERE published_at IS NOT NULL
            GROUP BY DATE(published_at)
            ORDER BY date DESC
            LIMIT 10
        """)
        
        print(f"\n📅 ТОП-10 ДНЕЙ ПО КОЛИЧЕСТВУ СООБЩЕНИЙ:")
        for stat in date_stats:
            print(f"  📅 {stat['date']}: {stat['message_count']} сообщений")
        
        # 4. Анализ эмбеддингов
        print("\n🔍 АНАЛИЗ ЭМБЕДДИНГОВ:")
        print("-" * 40)
        
        # Сначала проверим структуру таблицы
        embedding_columns = await conn.fetch("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'embeddings'
            ORDER BY ordinal_position
        """)
        
        print("📋 Структура таблицы embeddings:")
        for col in embedding_columns:
            print(f"   📊 {col['column_name']}: {col['data_type']}")
        
        # Простой анализ эмбеддингов
        embedding_count = await conn.fetchval('SELECT COUNT(*) FROM embeddings')
        print(f"\n📊 Всего эмбеддингов: {embedding_count:,}")
        
        # Проверим, есть ли колонка model_name
        has_model_name = any(col['column_name'] == 'model_name' for col in embedding_columns)
        if has_model_name:
            embedding_stats = await conn.fetch("""
                SELECT 
                    model_name,
                    COUNT(*) as count,
                    AVG(LENGTH(vector_data)) as avg_vector_length
                FROM embeddings
                GROUP BY model_name
            """)
            
            for stat in embedding_stats:
                print(f"🤖 Модель: {stat['model_name']}")
                print(f"   📊 Количество: {stat['count']:,}")
                print(f"   📏 Средняя длина вектора: {stat['avg_vector_length']:.0f} символов")
        else:
            print("⚠️ Колонка model_name не найдена в таблице embeddings")
        
        # 5. Анализ тем
        print("\n🏷️ АНАЛИЗ ТЕМ:")
        print("-" * 40)
        
        # Сначала проверим структуру таблицы message_topics
        topic_columns = await conn.fetch("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'message_topics'
            ORDER BY ordinal_position
        """)
        
        print("📋 Структура таблицы message_topics:")
        for col in topic_columns:
            print(f"   📊 {col['column_name']}: {col['data_type']}")
        
        # Простой анализ тем
        topic_count = await conn.fetchval('SELECT COUNT(*) FROM message_topics')
        print(f"\n📊 Всего записей в message_topics: {topic_count:,}")
        
        if topic_count > 0:
            # Проверим, есть ли колонка topic
            has_topic = any(col['column_name'] == 'topic' for col in topic_columns)
            if has_topic:
                topic_stats = await conn.fetch("""
                    SELECT 
                        topic,
                        COUNT(*) as count
                    FROM message_topics
                    GROUP BY topic
                    ORDER BY count DESC
                    LIMIT 10
                """)
                
                print(f"📈 ТОП-10 ТЕМ:")
                for stat in topic_stats:
                    print(f"  🏷️ {stat['topic']}: {stat['count']} сообщений")
            else:
                print("⚠️ Колонка topic не найдена в таблице message_topics")
        else:
            print("⚠️ Таблица message_topics пуста")
        
        # 6. Анализ дедупликации
        print("\n🔄 АНАЛИЗ ДЕДУПЛИКАЦИИ:")
        print("-" * 40)
        
        # Сначала проверим структуру таблиц дедупликации
        cluster_columns = await conn.fetch("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'cluster_messages'
            ORDER BY ordinal_position
        """)
        
        dedup_columns = await conn.fetch("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'dedup_clusters'
            ORDER BY ordinal_position
        """)
        
        print("📋 Структура таблицы cluster_messages:")
        for col in cluster_columns:
            print(f"   📊 {col['column_name']}: {col['data_type']}")
        
        print("\n📋 Структура таблицы dedup_clusters:")
        for col in dedup_columns:
            print(f"   📊 {col['column_name']}: {col['data_type']}")
        
        # Простой анализ дедупликации
        cluster_count = await conn.fetchval('SELECT COUNT(*) FROM cluster_messages')
        dedup_count = await conn.fetchval('SELECT COUNT(*) FROM dedup_clusters')
        
        print(f"\n📊 Всего записей в cluster_messages: {cluster_count:,}")
        print(f"📊 Всего записей в dedup_clusters: {dedup_count:,}")
        
        # Анализ размеров кластеров
        cluster_sizes = await conn.fetch("""
            SELECT 
                cluster_id,
                COUNT(*) as size
            FROM cluster_messages
            GROUP BY cluster_id
            ORDER BY size DESC
            LIMIT 10
        """)
        
        print(f"\n📈 ТОП-10 КЛАСТЕРОВ ПО РАЗМЕРУ:")
        for cluster in cluster_sizes:
            print(f"  🔄 Кластер {cluster['cluster_id']}: {cluster['size']} сообщений")
        
        # Статистика по размерам кластеров
        size_stats = await conn.fetch("""
            SELECT 
                COUNT(*) as cluster_count,
                AVG(size) as avg_size,
                MAX(size) as max_size,
                MIN(size) as min_size
            FROM (
                SELECT cluster_id, COUNT(*) as size
                FROM cluster_messages
                GROUP BY cluster_id
            ) as sizes
        """)
        
        if size_stats:
            stat = size_stats[0]
            print(f"\n📊 СТАТИСТИКА КЛАСТЕРОВ:")
            print(f"   📊 Всего кластеров: {stat['cluster_count']:,}")
            if stat['avg_size'] is not None:
                print(f"   📊 Средний размер: {stat['avg_size']:.1f} сообщений")
            if stat['max_size'] is not None:
                print(f"   📊 Максимальный размер: {stat['max_size']} сообщений")
            if stat['min_size'] is not None:
                print(f"   📊 Минимальный размер: {stat['min_size']} сообщений")
        
        # 7. Статистика по длине текста
        print("\n📏 АНАЛИЗ ДЛИНЫ ТЕКСТА:")
        print("-" * 40)
        
        text_length_stats = await conn.fetch("""
            SELECT 
                AVG(LENGTH(text_content)) as avg_length,
                MIN(LENGTH(text_content)) as min_length,
                MAX(LENGTH(text_content)) as max_length,
                COUNT(CASE WHEN LENGTH(text_content) < 50 THEN 1 END) as short_messages,
                COUNT(CASE WHEN LENGTH(text_content) BETWEEN 50 AND 200 THEN 1 END) as medium_messages,
                COUNT(CASE WHEN LENGTH(text_content) > 200 THEN 1 END) as long_messages
            FROM messages 
            WHERE text_content IS NOT NULL AND text_content != ''
        """)
        
        if text_length_stats[0]['avg_length']:
            stats = text_length_stats[0]
            print(f"📊 Средняя длина текста: {stats['avg_length']:.0f} символов")
            print(f"📊 Минимальная длина: {stats['min_length']} символов")
            print(f"📊 Максимальная длина: {stats['max_length']} символов")
            print(f"📊 Короткие сообщения (<50): {stats['short_messages']:,}")
            print(f"📊 Средние сообщения (50-200): {stats['medium_messages']:,}")
            print(f"📊 Длинные сообщения (>200): {stats['long_messages']:,}")
        
        # 8. Проверка целостности данных
        print("\n🔍 ПРОВЕРКА ЦЕЛОСТНОСТИ ДАННЫХ:")
        print("-" * 40)
        
        # Проверяем orphaned embeddings
        orphaned_embeddings = await conn.fetchval("""
            SELECT COUNT(*) FROM embeddings e
            LEFT JOIN messages m ON e.message_id = m.id
            WHERE m.id IS NULL
        """)
        
        print(f"🔗 Эмбеддинги без сообщений: {orphaned_embeddings}")
        
        # Проверяем orphaned message_topics
        orphaned_topics = await conn.fetchval("""
            SELECT COUNT(*) FROM message_topics mt
            LEFT JOIN messages m ON mt.message_id = m.id
            WHERE m.id IS NULL
        """)
        
        print(f"🔗 Темы без сообщений: {orphaned_topics}")
        
        # Проверяем orphaned cluster_messages
        orphaned_clusters = await conn.fetchval("""
            SELECT COUNT(*) FROM cluster_messages cm
            LEFT JOIN messages m ON cm.message_id = m.id
            WHERE m.id IS NULL
        """)
        
        print(f"🔗 Сообщения в кластерах без сообщений: {orphaned_clusters}")
        
        await conn.close()
        
        print("\n✅ Анализ завершен!")
        
    except Exception as e:
        print(f"❌ Ошибка анализа: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(analyze_database())
