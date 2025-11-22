#!/usr/bin/env python3
"""
Проверка дат в существующих сообщениях в базе данных
"""
import asyncio
import asyncpg
from config_utils import get_config

async def check_dates():
    """Проверяем даты в базе данных"""
    print("🔍 Проверка дат в существующих сообщениях")
    print("=" * 50)
    
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # Получаем последние 10 сообщений
        rows = await conn.fetch("""
            SELECT message_id, text_content, published_at, channel_id
            FROM messages 
            ORDER BY published_at DESC 
            LIMIT 10
        """)
        
        print(f"📊 Найдено сообщений: {len(rows)}")
        print("\n📅 Анализ дат:")
        print("-" * 50)
        
        for i, row in enumerate(rows, 1):
            print(f"\n📝 Сообщение {i}:")
            print(f"   ID: {row['message_id']}")
            print(f"   Дата: {row['published_at']}")
            print(f"   Тип даты: {type(row['published_at'])}")
            print(f"   Канал: {row['channel_id']}")
            print(f"   Текст: {row['text_content'][:100]}..." if row['text_content'] else "   Текст: [пусто]")
            
            # Проверяем год
            if hasattr(row['published_at'], 'year'):
                year = row['published_at'].year
                if year == 2025:
                    print(f"   ⚠️  ПРОБЛЕМА: Год 2025 (должен быть 2024)")
                elif year == 2024:
                    print(f"   ✅ Год корректный: 2024")
                else:
                    print(f"   ❓ Неожиданный год: {year}")
        
        # Статистика по годам
        print(f"\n📈 Статистика по годам:")
        year_stats = await conn.fetch("""
            SELECT 
                EXTRACT(YEAR FROM published_at) as year,
                COUNT(*) as count
            FROM messages 
            GROUP BY EXTRACT(YEAR FROM published_at)
            ORDER BY year DESC
        """)
        
        for stat in year_stats:
            year = int(stat['year'])
            count = stat['count']
            print(f"   {year}: {count} сообщений")
            
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(check_dates())
