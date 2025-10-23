#!/usr/bin/env python3
"""
Скрипт для создания коллекции Qdrant
"""
import asyncio
import sys
import os
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

async def create_collection():
    """Создает коллекцию telegram_messages в Qdrant"""
    try:
        print("🔧 Подключение к Qdrant...")
        client = QdrantClient(host="localhost", port=6333)
        
        # Проверяем существующие коллекции
        collections = client.get_collections()
        print(f"📋 Существующие коллекции: {[c.name for c in collections.collections]}")
        
        if any(c.name == 'telegram_messages' for c in collections.collections):
            print("⚠️ Коллекция telegram_messages уже существует!")
            return True
        
        print("🗄️ Создание коллекции telegram_messages...")
        
        # Создаем коллекцию с размерностью 384 (для локального провайдера)
        client.create_collection(
            collection_name="telegram_messages",
            vectors_config=VectorParams(size=384, distance=Distance.COSINE)
        )
        
        print("✅ Коллекция telegram_messages создана успешно!")
        
        # Проверяем создание
        collections = client.get_collections()
        print(f"📋 Доступные коллекции: {[c.name for c in collections.collections]}")
        
        # Проверяем количество точек
        count = client.count("telegram_messages")
        print(f"📊 Количество точек в коллекции: {count.count}")
        
    except Exception as e:
        print(f"❌ Ошибка создания коллекции: {e}")
        return False
    
    return True

if __name__ == "__main__":
    success = asyncio.run(create_collection())
    if success:
        print("\n🎉 Готово! Теперь можно запускать индексацию.")
    else:
        print("\n💥 Не удалось создать коллекцию.")
        sys.exit(1)