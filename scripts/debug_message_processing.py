#!/usr/bin/env python3
"""
Диагностика обработки сообщений
"""
import asyncio
from config_utils import get_config
from parser_app.telegram_client_manager import TelegramClientManager
from parser_app.channel_parser import ChannelParser
from parser_app.message_processor import MessageProcessor

async def debug_message_processing():
    """Диагностика обработки сообщений"""
    print("🔍 Диагностика обработки сообщений")
    print("=" * 50)
    
    config = get_config()
    client_manager = TelegramClientManager(
        api_id=config['telegram']['api_id'],
        api_hash=config['telegram']['api_hash']
    )
    parser = ChannelParser(client_manager)
    
    try:
        # Тестируем канал
        channel_identifier = "rt_russian"
        print(f"🔍 Тестируем канал: @{channel_identifier}")
        
        # Получаем информацию о канале
        chat = await parser.get_channel_info(channel_identifier)
        if not chat:
            print("❌ Канал не найден")
            return
            
        print(f"✅ Канал найден: {chat.title} (ID: {chat.id})")
        
        # Тестируем _iter_messages напрямую
        print(f"\n🔍 Тестируем _iter_messages...")
        message_count = 0
        async for message in parser._iter_messages(chat, limit=3, days_back=0):
            message_count += 1
            print(f"   Сообщение {message_count}: {message.date} - {message.text[:50] if message.text else '[медиа]'}")
            
            # Тестируем MessageProcessor
            try:
                processed = MessageProcessor.process_message(message)
                print(f"      ✅ Обработано: ID={processed.get('message_id')}, дата={processed.get('date')}")
            except Exception as e:
                print(f"      ❌ Ошибка обработки: {e}")
                import traceback
                traceback.print_exc()
            
            if message_count >= 3:
                break
                
        print(f"✅ Получено {message_count} сообщений")
        
        # Тестируем parse_channel_complete
        print(f"\n🔍 Тестируем parse_channel_complete...")
        result = await parser.parse_channel_complete(
            channel_identifier=channel_identifier,
            limit=3,
            days_back=0
        )
        
        if result['success']:
            print(f"✅ parse_channel_complete успешен: {result['message_count']} сообщений")
        else:
            print(f"❌ parse_channel_complete ошибка: {result['error']}")
            
    except Exception as e:
        print(f"❌ Общая ошибка: {e}")
        import traceback
        traceback.print_exc()
    finally:
        try:
            await client_manager.close()
        except:
            pass

if __name__ == "__main__":
    asyncio.run(debug_message_processing())
