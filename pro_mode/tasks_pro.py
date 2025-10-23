"""
Huey задачи для индексации сообщений в Qdrant (Pro-режим)
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional

import asyncpg

from huey_config import huey
from config_utils import get_config
from pro_mode import pro_mode_service
from pro_mode.embedding_service import embedding_service

logger = logging.getLogger(__name__)


async def _fetch_messages(conn, limit: int = 1000, since: Optional[str] = None):
    where = []
    params = []
    if since:
        where.append("m.published_at >= $1")
        params.append(datetime.fromisoformat(since))
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    sql = f"""
        SELECT m.id as message_id, m.channel_id, m.text_content as text, m.published_at
        FROM messages m
        LEFT JOIN embeddings e ON m.id = e.message_id
        WHERE e.message_id IS NULL
        AND m.text_content IS NOT NULL 
        AND m.text_content != '' 
        AND LENGTH(m.text_content) >= 10
        {where_sql}
        ORDER BY m.published_at ASC
        LIMIT {limit}
    """
    rows = await conn.fetch(sql, *params)
    return rows


async def _index_batch(limit: int = 1000, since: Optional[str] = None):
    config = get_config()
    # ensure initialized
    await pro_mode_service.initialize()
    dsn = config['postgresql']['dsn']
    conn = await asyncpg.connect(dsn=dsn)
    try:
        rows = await _fetch_messages(conn, limit=limit, since=since)
        logger.info(f"Индексация: получено {len(rows)} сообщений")
        
        if not rows:
            logger.info("Нет сообщений для индексации")
            return {"processed": 0, "indexed": 0}
        
        processed = 0
        indexed = 0
        
        for row in rows:
            text = row['text'] or ''
            if not text.strip():
                logger.info(f"Пропускаем сообщение {row['message_id']} - пустой текст")
                continue
            
            try:
                await embedding_service.process_message(
                    message_id=row['message_id'],
                    text=text,
                    channel_id=row['channel_id'],
                    published_at=(row['published_at'].isoformat() if row['published_at'] else None)
                )
                indexed += 1
                logger.info(f"Сообщение {row['message_id']} успешно проиндексировано")
            except Exception as e:
                logger.error(f"Ошибка индексации сообщения {row['message_id']}: {e}")
            
            processed += 1
            
            if processed % 10 == 0:
                logger.info(f"Обработано {processed}/{len(rows)} сообщений, проиндексировано: {indexed}")
        
        logger.info(f"Индексация завершена: обработано {processed}, проиндексировано {indexed}")
        return {"processed": processed, "indexed": indexed}
        
    except Exception as e:
        logger.error(f"Ошибка в _index_batch: {e}")
        raise
    finally:
        await conn.close()


@huey.task()
def reprocess_deduplication_task(threshold: float = 0.75, limit: int = 1000):
    """Задача переобработки дедупликации с улучшенными параметрами"""
    return asyncio.run(_reprocess_deduplication(threshold=threshold, limit=limit))

@huey.task()
def reclassify_messages_task(threshold: float = 0.8, limit: int = 1000):
    """Задача переклассификации сообщений с новым порогом"""
    return asyncio.run(_reclassify_messages(threshold=threshold, limit=limit))


async def _reprocess_deduplication(threshold: float = 0.75, limit: int = 1000):
    """Переобработать дедупликацию с новыми параметрами"""
    try:
        from pro_mode.deduplication_service import deduplication_service
        
        logger.info(f"Начинаем переобработку дедупликации с порогом {threshold} и лимитом {limit}")
        
        result = await deduplication_service.reprocess_all_messages(threshold, limit)
        
        logger.info(f"Переобработка завершена: {result}")
        return result
        
    except Exception as e:
        logger.error(f"Ошибка переобработки дедупликации: {e}")
        raise

async def _reclassify_messages(threshold: float = 0.8, limit: int = 1000):
    """Переклассифицировать сообщения с новым порогом"""
    try:
        from pro_mode.classification_service import classification_service
        import asyncpg
        from config_utils import get_config
        
        logger.info(f"Начинаем переклассификацию с порогом {threshold} и лимитом {limit}")
        
        config = get_config()
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        # Очищаем существующие классификации
        await conn.execute("DELETE FROM message_topics")
        logger.info("Существующие классификации очищены")
        
        # Получаем сообщения для переклассификации
        messages = await conn.fetch("""
            SELECT m.id, m.text_content 
            FROM messages m 
            WHERE m.text_content IS NOT NULL 
            AND LENGTH(m.text_content) > 10
            ORDER BY m.id DESC
            LIMIT $1
        """, limit)
        
        logger.info(f"Найдено {len(messages)} сообщений для переклассификации")
        
        processed = 0
        classified = 0
        
        for message in messages:
            try:
                message_id = message['id']
                text = message['text_content']
                
                # Классифицируем сообщение
                classifications = await classification_service.classify_message(message_id, text)
                
                if classifications:
                    classified += 1
                
                processed += 1
                
                if processed % 50 == 0:
                    logger.info(f"Обработано {processed}/{len(messages)} сообщений")
                    
            except Exception as e:
                logger.error(f"Ошибка классификации сообщения {message['id']}: {e}")
                continue
        
        await conn.close()
        
        result = {
            'processed': processed,
            'classified': classified,
            'threshold': threshold
        }
        
        logger.info(f"Переклассификация завершена: {result}")
        return result
        
    except Exception as e:
        logger.error(f"Ошибка переклассификации: {e}")
        raise


@huey.task()
def index_messages_batch(limit: int = 1000, since: Optional[str] = None):
    """Поставить задачу индексации батча сообщений"""
    return asyncio.run(_index_batch(limit=limit, since=since))


@huey.task()
def index_new_messages_worker():
    """Периодическая индексация новых сообщений (каждые 10 минут)"""
    # Индексируем последние ~1000 по дате
    return asyncio.run(_index_batch(limit=1000))


