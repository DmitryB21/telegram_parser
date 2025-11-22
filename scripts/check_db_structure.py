#!/usr/bin/env python3
"""
Проверка структуры базы данных
"""

import asyncio
from config_utils import get_config
import asyncpg

async def check_db_structure():
    try:
        config = get_config()
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        # Проверяем структуру таблицы embeddings
        result = await conn.fetch("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'embeddings'
            ORDER BY ordinal_position
        """)
        
        print("Структура таблицы embeddings:")
        for row in result:
            print(f"  {row['column_name']}: {row['data_type']}")
        
        # Проверяем данные в таблице
        count = await conn.fetchval("SELECT COUNT(*) FROM embeddings")
        print(f"\nКоличество записей в embeddings: {count}")
        
        # Проверяем первые несколько записей
        sample = await conn.fetch("SELECT * FROM embeddings LIMIT 3")
        if sample:
            print(f"\nПример записи:")
            for key, value in sample[0].items():
                if isinstance(value, list):
                    print(f"  {key}: [массив из {len(value)} элементов]")
                else:
                    print(f"  {key}: {value}")
        
        await conn.close()
        
    except Exception as e:
        print(f"Ошибка: {e}")

if __name__ == "__main__":
    asyncio.run(check_db_structure())
