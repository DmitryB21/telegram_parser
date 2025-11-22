#!/usr/bin/env python3
"""
Скрипт для добавления каналов в базу данных после сброса
"""

import asyncio
import asyncpg
from config_utils import get_config

# Список популярных каналов для добавления
POPULAR_CHANNELS = [
    {"username": "@mash", "name": "Mash"},
    {"username": "@rian_ru", "name": "РИА Новости"},
    {"username": "@bazabazon", "name": "Baza"},
    {"username": "@ostorozhno_novosti", "name": "Осторожно, новости"},
    {"username": "@shot_shot", "name": "Shot"},
    {"username": "@meduzaproject", "name": "Meduza"},
    {"username": "@tass_agency", "name": "ТАСС"},
    {"username": "@lentaruofficial", "name": "Лента.ру"},
    {"username": "@gazeta_ru", "name": "Газета.Ru"},
    {"username": "@rbc_news", "name": "РБК"}
]

async def add_channels():
    """Добавить каналы в базу данных"""
    try:
        config = get_config()
        conn = await asyncpg.connect(
            host=config['database']['host'],
            port=int(config['database']['port']),
            user=config['database']['user'],
            password=config['database']['password'],
            database=config['database']['name']
        )
        
        print("🔍 Проверяем существующие каналы...")
        existing_channels = await conn.fetch('SELECT username FROM channels')
        existing_usernames = {ch['username'] for ch in existing_channels}
        
        print(f"📊 Найдено {len(existing_channels)} существующих каналов")
        
        # Добавляем новые каналы
        added_count = 0
        for channel in POPULAR_CHANNELS:
            if channel['username'] not in existing_usernames:
                await conn.execute(
                    'INSERT INTO channels (username, name, is_active, created_at) VALUES ($1, $2, $3, NOW())',
                    channel['username'], channel['name'], True
                )
                print(f"✅ Добавлен канал: {channel['name']} ({channel['username']})")
                added_count += 1
            else:
                print(f"⚠️ Канал уже существует: {channel['name']} ({channel['username']})")
        
        print(f"\n🎉 Добавлено {added_count} новых каналов")
        
        # Показываем все каналы
        print("\n📋 Все каналы в базе:")
        all_channels = await conn.fetch('SELECT id, username, name FROM channels ORDER BY id')
        for channel in all_channels:
            print(f"ID: {channel['id']}, Username: {channel['username']}, Name: {channel['name']}")
        
        await conn.close()
        
    except Exception as e:
        print(f"❌ Ошибка: {e}")

if __name__ == "__main__":
    asyncio.run(add_channels())
