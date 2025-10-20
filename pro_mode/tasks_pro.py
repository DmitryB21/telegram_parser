"""
Huey задачи для индексации сообщений в Qdrant (Pro-режим)
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional

import asyncpg

from ..huey_config import huey
from ..config_utils import get_config
from . import pro_mode_service
from .embedding_service import embedding_service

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
        {where_sql}
        ORDER BY m.published_at DESC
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
        for row in rows:
            text = row['text'] or ''
            if not text.strip():
                continue
            await embedding_service.process_message(
                message_id=row['message_id'],
                text=text,
                channel_id=row['channel_id'],
                published_at=(row['published_at'].isoformat() if row['published_at'] else None)
            )
    finally:
        await conn.close()


@huey.task()
def index_messages_batch(limit: int = 1000, since: Optional[str] = None):
    """Поставить задачу индексации батча сообщений"""
    return asyncio.run(_index_batch(limit=limit, since=since))


@huey.task()
def index_new_messages_worker():
    """Периодическая индексация новых сообщений (каждые 10 минут)"""
    # Индексируем последние ~1000 по дате
    return asyncio.run(_index_batch(limit=1000))


