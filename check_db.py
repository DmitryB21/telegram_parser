#!/usr/bin/env python3
"""
Скрипт для проверки данных в БД через psycopg2
"""
import psycopg2
from psycopg2.extras import RealDictCursor

def check_db_data():
    """Проверяет данные в БД"""
    try:
        # Используем правильные параметры из .env
        connection_params = [
            "postgresql://postgres:rutrut@localhost:5432/telegram_parser_db",
            "postgresql://user:password@localhost:5432/telegram_data_customer"
        ]
        
        conn = None
        for dsn in connection_params:
            try:
                print(f"🔧 Попытка подключения: {dsn}")
                conn = psycopg2.connect(dsn)
                print("✅ Подключение успешно!")
                break
            except Exception as e:
                print(f"❌ Ошибка подключения: {e}")
                continue
        
        if not conn:
            print("❌ Не удалось подключиться к БД!")
            return False
        
        # Проверяем данные
        with conn.cursor(cursor_factory=RealDictCursor) as cursor:
            # Количество сообщений
            cursor.execute("SELECT COUNT(*) FROM messages WHERE text_content IS NOT NULL")
            count = cursor.fetchone()[0]
            print(f"📊 Сообщений с текстом в БД: {count}")
            
            # Количество уже проиндексированных
            cursor.execute("SELECT COUNT(*) FROM embeddings")
            indexed_count = cursor.fetchone()[0]
            print(f"📈 Уже проиндексировано: {indexed_count}")
            
            # Проверяем таблицы Pro-режима
            cursor.execute("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public' 
                AND (table_name LIKE '%pro%' OR table_name IN ('topics', 'embeddings', 'message_topics', 'dedup_clusters'))
            """)
            tables = [row[0] for row in cursor.fetchall()]
            print(f"📋 Таблицы Pro-режима: {tables}")
            
            # Проверяем темы
            cursor.execute("SELECT COUNT(*) FROM topics")
            topics_count = cursor.fetchone()[0]
            print(f"🏷️ Тем в БД: {topics_count}")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        return False

if __name__ == "__main__":
    success = check_db_data()
    if success:
        print("\n✅ БД доступна!")
    else:
        print("\n💥 Проблемы с БД.")
