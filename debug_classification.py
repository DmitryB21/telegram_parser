import asyncio
import sys
sys.path.append('.')
from config_utils import get_config
import asyncpg

async def debug_classification():
    try:
        config = get_config()
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        # Проверим одно сообщение
        query = '''
            SELECT m.id, COUNT(mt.topic_id) as topic_count
            FROM messages m
            LEFT JOIN message_topics mt ON m.id = mt.message_id
            GROUP BY m.id
            HAVING COUNT(mt.topic_id) > 0
            ORDER BY topic_count DESC
            LIMIT 3
        '''
        
        rows = await conn.fetch(query)
        print('Сообщения с темами:')
        for row in rows:
            msg_id = row['id']
            topic_count = row['topic_count']
            print(f'- ID {msg_id}: {topic_count} тем')
        
        # Проверим конкретное сообщение
        query2 = '''
            SELECT mt.topic_id, t.name, mt.score
            FROM message_topics mt
            JOIN topics t ON mt.topic_id = t.id
            WHERE mt.message_id = $1
            ORDER BY mt.score DESC
        '''
        
        if rows:
            first_msg_id = rows[0]['id']
            topic_rows = await conn.fetch(query2, first_msg_id)
            print(f'\nТемы для сообщения {first_msg_id}:')
            for topic_row in topic_rows:
                topic_name = topic_row['name']
                score = topic_row['score']
                print(f'- {topic_name}: {score}')
        
        await conn.close()
    except Exception as e:
        print(f'Ошибка: {e}')
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(debug_classification())
