#!/usr/bin/env python3
"""
Скрипт для полного перезапуска Pro-режима с новой моделью sbert_large_nlu_ru
"""

import asyncio
import sys
sys.path.append('.')
from config_utils import get_config
import asyncpg
from pro_mode.embedding_service import embedding_service

async def reset_pro_mode():
    """Полный сброс Pro-режима с новой моделью"""
    try:
        print("🔄 Начинаем полный сброс Pro-режима...")
        
        config = get_config()
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        # 1. Очищаем все таблицы Pro-режима
        print("🗑️ Очищаем таблицы Pro-режима...")
        await conn.execute("DELETE FROM cluster_messages")
        await conn.execute("DELETE FROM dedup_clusters") 
        await conn.execute("DELETE FROM message_topics")
        await conn.execute("DELETE FROM embeddings")
        print("✅ Таблицы очищены")
        
        # 2. Очищаем Qdrant коллекцию
        print("🗑️ Очищаем Qdrant коллекцию...")
        try:
            await embedding_service.qdrant.delete_collection("telegram_messages")
            print("✅ Qdrant коллекция удалена")
        except Exception as e:
            print(f"⚠️ Ошибка удаления Qdrant коллекции: {e}")
        
        # 3. Создаем новую коллекцию с правильной размерностью
        print("🆕 Создаем новую Qdrant коллекцию...")
        try:
            await embedding_service.qdrant.create_collection(1024)  # Размерность sbert_large_nlu_ru
            print("✅ Новая Qdrant коллекция создана")
        except Exception as e:
            print(f"❌ Ошибка создания Qdrant коллекции: {e}")
            return False
        
        await conn.close()
        
        print("\n🎉 Полный сброс завершен!")
        print("📋 Следующие шаги:")
        print("1. Запустите индексацию сообщений")
        print("2. Запустите классификацию с порогом 0.85")
        print("3. Запустите дедупликацию")
        
        return True
        
    except Exception as e:
        print(f"❌ Ошибка сброса: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = asyncio.run(reset_pro_mode())
    if success:
        print("\n✅ Готово к работе с новой моделью!")
    else:
        print("\n💥 Ошибка при сбросе")
