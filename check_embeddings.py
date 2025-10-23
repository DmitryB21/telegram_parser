import asyncio
import asyncpg
from config_utils import get_config

async def check_embeddings():
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    # Проверяем количество эмбеддингов
    count = await conn.fetchval("SELECT COUNT(*) FROM embeddings")
    print(f'Total embeddings: {count}')
    
    # Проверяем есть ли эмбеддинги с правильной моделью
    model_count = await conn.fetchval("""
        SELECT COUNT(*) FROM embeddings 
        WHERE model_name = 'sberbank-ai/sbert_large_nlu_ru'
    """)
    print(f'Embeddings with correct model: {model_count}')
    
    # Проверяем есть ли сообщения с эмбеддингами
    messages_with_embeddings = await conn.fetchval("""
        SELECT COUNT(DISTINCT m.id) FROM messages m
        JOIN embeddings e ON m.id = e.message_id
        WHERE e.model_name = 'sberbank-ai/sbert_large_nlu_ru'
    """)
    print(f'Messages with embeddings: {messages_with_embeddings}')
    
    # Показываем первые несколько эмбеддингов
    if count > 0:
        rows = await conn.fetch("""
            SELECT e.message_id, e.model_name, m.text_content
            FROM embeddings e
            JOIN messages m ON e.message_id = m.id
            WHERE e.model_name = 'sberbank-ai/sbert_large_nlu_ru'
            LIMIT 3
        """)
        print('\nFirst 3 embeddings:')
        for row in rows:
            print(f'  Message ID: {row["message_id"]}, Model: {row["model_name"]}')
            print(f'  Text: {row["text_content"][:100]}...')
    
    await conn.close()

if __name__ == "__main__":
    asyncio.run(check_embeddings())
