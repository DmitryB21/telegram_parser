#!/usr/bin/env python3
"""
Скрипт для проверки данных в БД и запуска индексации
"""
import asyncio
import sys
import os
import asyncpg

async def check_data_and_index():
    """Проверяет данные в БД и запускает индексацию"""
    try:
        # Подключение к БД
        print("🔧 Подключение к БД...")
        conn = await asyncpg.connect("postgresql://postgres:password@localhost:5432/telegram_parser")
        
        # Проверяем количество сообщений
        count = await conn.fetchval("SELECT COUNT(*) FROM messages WHERE text_content IS NOT NULL")
        print(f"📊 Сообщений с текстом в БД: {count}")
        
        if count == 0:
            print("⚠️ Нет сообщений для индексации!")
            return False
        
        # Проверяем количество уже проиндексированных сообщений
        indexed_count = await conn.fetchval("SELECT COUNT(*) FROM embeddings")
        print(f"📈 Уже проиндексировано: {indexed_count}")
        
        await conn.close()
        
        if indexed_count >= count:
            print("✅ Все сообщения уже проиндексированы!")
            return True
        
        print(f"🚀 Нужно проиндексировать: {count - indexed_count} сообщений")
        
        # Запускаем индексацию через API
        import requests
        
        print("📡 Запуск индексации через API...")
        response = requests.post("http://localhost:5000/pro/api/index/run", 
                                json={"limit": 100})
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Индексация запущена: {result}")
            return True
        else:
            print(f"❌ Ошибка запуска индексации: {response.status_code} - {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        return False

if __name__ == "__main__":
    success = asyncio.run(check_data_and_index())
    if success:
        print("\n🎉 Готово!")
    else:
        print("\n💥 Что-то пошло не так.")
        sys.exit(1)
