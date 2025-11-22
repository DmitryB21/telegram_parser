#!/usr/bin/env python3
"""
Простой скрипт для проверки данных в БД
"""
import psycopg2
from psycopg2.extras import RealDictCursor

def check_db_data():
    """Проверяет данные в БД"""
    # Подключаемся к БД
    conn = psycopg2.connect("postgresql://postgres:rutrut@localhost:5432/telegram_parser_db")
    print("✅ Подключение к БД успешно!")
    
    with conn.cursor(cursor_factory=RealDictCursor) as cursor:
        # Количество сообщений
        cursor.execute("SELECT COUNT(*) FROM messages WHERE text_content IS NOT NULL")
        count = cursor.fetchone()['count']
        print(f"📊 Сообщений с текстом в БД: {count}")
        
        # Количество уже проиндексированных
        cursor.execute("SELECT COUNT(*) FROM embeddings")
        indexed_count = cursor.fetchone()['count']
        print(f"📈 Уже проиндексировано: {indexed_count}")
        
        # Проверяем таблицы Pro-режима
        cursor.execute("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND (table_name LIKE '%pro%' OR table_name IN ('topics', 'embeddings', 'message_topics', 'dedup_clusters'))
        """)
        tables = [row['table_name'] for row in cursor.fetchall()]
        print(f"📋 Таблицы Pro-режима: {tables}")
        
        # Проверяем темы
        cursor.execute("SELECT COUNT(*) FROM topics")
        topics_count = cursor.fetchone()['count']
        print(f"🏷️ Тем в БД: {topics_count}")
    
    conn.close()
    return True

if __name__ == "__main__":
    success = check_db_data()
    if success:
        print("\n✅ БД доступна!")
    else:
        print("\n💥 Проблемы с БД.")
