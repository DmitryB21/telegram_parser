#!/usr/bin/env python3
"""
Скрипт для проверки переменных окружения и подключения к БД
"""
import os
import asyncio
import asyncpg

async def check_env_and_db():
    """Проверяет переменные окружения и подключение к БД"""
    print("🔍 Проверка переменных окружения...")
    
    # Проверяем переменные окружения
    postgres_dsn = os.getenv('POSTGRES_DSN')
    postgres_customer_dsn = os.getenv('POSTGRES_CUSTOMER_DSN')
    
    print(f"POSTGRES_DSN: {postgres_dsn}")
    print(f"POSTGRES_CUSTOMER_DSN: {postgres_customer_dsn}")
    
    # Пробуем подключиться к БД
    dsn_to_try = postgres_dsn or postgres_customer_dsn
    
    if not dsn_to_try:
        print("❌ Не найдены переменные окружения для подключения к БД!")
        return False
    
    try:
        print(f"🔧 Попытка подключения к БД: {dsn_to_try}")
        conn = await asyncpg.connect(dsn_to_try)
        
        # Проверяем количество сообщений
        count = await conn.fetchval("SELECT COUNT(*) FROM messages WHERE text_content IS NOT NULL")
        print(f"📊 Сообщений с текстом в БД: {count}")
        
        # Проверяем количество уже проиндексированных сообщений
        indexed_count = await conn.fetchval("SELECT COUNT(*) FROM embeddings")
        print(f"📈 Уже проиндексировано: {indexed_count}")
        
        await conn.close()
        return True
        
    except Exception as e:
        print(f"❌ Ошибка подключения к БД: {e}")
        return False

if __name__ == "__main__":
    success = asyncio.run(check_env_and_db())
    if success:
        print("\n✅ БД доступна!")
    else:
        print("\n💥 Проблемы с БД.")
