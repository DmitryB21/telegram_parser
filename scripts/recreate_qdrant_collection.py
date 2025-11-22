#!/usr/bin/env python3
"""
Пересоздание коллекции Qdrant с правильной размерностью для новой модели
"""

import asyncio
import logging
from pro_mode.embedding_service import embedding_service

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def recreate_collection():
    """Пересоздать коллекцию Qdrant с правильной размерностью"""
    try:
        logger.info("🔄 ПЕРЕСОЗДАНИЕ КОЛЛЕКЦИИ QDRANT")
        logger.info("=" * 50)
        
        # Получаем размерность новой модели
        dimension = embedding_service.provider.get_dimension()
        logger.info(f"Размерность новой модели: {dimension}")
        
        # Удаляем старую коллекцию
        try:
            await embedding_service.qdrant.delete_collection("telegram_messages")
            logger.info("✅ Старая коллекция удалена")
        except Exception as e:
            logger.warning(f"Ошибка удаления старой коллекции: {e}")
        
        # Создаем новую коллекцию с правильной размерностью
        await embedding_service.qdrant.create_collection(dimension)
        logger.info(f"✅ Новая коллекция создана с размерностью {dimension}")
        
        # Проверяем создание
        collections = await embedding_service.qdrant.get_collections()
        logger.info(f"Доступные коллекции: {[c.name for c in collections.collections]}")
        
        logger.info("✅ КОЛЛЕКЦИЯ УСПЕШНО ПЕРЕСОЗДАНА!")
        
    except Exception as e:
        logger.error(f"❌ Ошибка пересоздания коллекции: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(recreate_collection())
