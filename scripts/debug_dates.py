#!/usr/bin/env python3
"""
Скрипт для диагностики проблемы с датами в Telegram сообщениях
"""
import asyncio
from datetime import datetime
from parser_app.telegram_client_manager import TelegramClientManager
from parser_app.channel_parser import ChannelParser
from parser_app.message_processor import MessageProcessor

async def debug_dates():
    """Диагностика дат в сообщениях"""
    print("🔍 Диагностика дат в Telegram сообщениях")
    print("=" * 50)
    
    # Инициализация клиента
    from config_utils import get_config
    config = get_config()
    client_manager = TelegramClientManager(
        api_id=config['telegram']['api_id'],
        api_hash=config['telegram']['api_hash']
    )
    parser = ChannelParser(client_manager)
    
    try:
        # Получаем информацию о канале
        channel_id = -1001036362176  # RT на русском
        chat = await parser.get_channel_info(channel_id)
        
        if not chat:
            print("❌ Канал не найден")
            return
            
        print(f"📺 Канал: {chat.title}")
        print(f"🆔 ID: {chat.id}")
        
        # Получаем несколько последних сообщений
        print("\n📅 Анализ дат в сообщениях:")
        print("-" * 50)
        
        client = await client_manager.get_client()
        message_count = 0
        
        async for message in client.get_chat_history(chat.id, limit=5):
            message_count += 1
            
            print(f"\n📝 Сообщение {message_count}:")
            print(f"   ID: {message.id}")
            print(f"   Дата (raw): {message.date}")
            print(f"   Дата (type): {type(message.date)}")
            print(f"   Дата (iso): {message.date.isoformat()}")
            print(f"   Дата (UTC): {message.date.utctimetuple()}")
            print(f"   Текст: {message.text[:100]}..." if message.text else "   Текст: [медиа]")
            
            # Обрабатываем через MessageProcessor
            processed = MessageProcessor.process_message(message)
            print(f"   Обработанная дата: {processed['date']}")
            
            if message_count >= 3:  # Ограничиваем для краткости
                break
                
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await client_manager.close()

if __name__ == "__main__":
    asyncio.run(debug_dates())
