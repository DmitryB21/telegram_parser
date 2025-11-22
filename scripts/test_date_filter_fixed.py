#!/usr/bin/env python3
"""
Тест исправленного фильтра дат
"""
import asyncio
from config_utils import get_config
from parser_app.telegram_client_manager import TelegramClientManager
from parser_app.channel_parser import ChannelParser

async def test_date_filter():
    """Тестируем исправленный фильтр дат"""
    print("🧪 Тест исправленного фильтра дат")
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
        
        # Тест 1: Без фильтра (все сообщения)
        print(f"\n📅 Тест 1: Без фильтра (5 сообщений)")
        result1 = await parser.parse_channel_complete(
            channel_identifier=channel_identifier,
            limit=5,
            days_back=0
        )
        
        if result1['success']:
            print(f"✅ Без фильтра: {result1['message_count']} сообщений")
            for i, msg in enumerate(result1['messages'][:3], 1):
                if hasattr(msg, 'date') and msg.date:
                    print(f"   {i}. {msg.date.strftime('%Y-%m-%d %H:%M:%S')} UTC")
        else:
            print(f"❌ Ошибка без фильтра: {result1['error']}")
        
        # Тест 2: С фильтром "за последние 3 дня"
        print(f"\n📅 Тест 2: С фильтром 'за последние 3 дня' (10 сообщений)")
        result2 = await parser.parse_channel_complete(
            channel_identifier=channel_identifier,
            limit=10,
            days_back=3
        )
        
        if result2['success']:
            print(f"✅ С фильтром: {result2['message_count']} сообщений")
            for i, msg in enumerate(result2['messages'][:5], 1):
                if hasattr(msg, 'date') and msg.date:
                    print(f"   {i}. {msg.date.strftime('%Y-%m-%d %H:%M:%S')} UTC")
        else:
            print(f"❌ Ошибка с фильтром: {result2['error']}")
        
        # Тест 3: С фильтром "за последние 1 день"
        print(f"\n📅 Тест 3: С фильтром 'за последние 1 день' (10 сообщений)")
        result3 = await parser.parse_channel_complete(
            channel_identifier=channel_identifier,
            limit=10,
            days_back=1
        )
        
        if result3['success']:
            print(f"✅ С фильтром 1 день: {result3['message_count']} сообщений")
            for i, msg in enumerate(result3['messages'][:5], 1):
                if hasattr(msg, 'date') and msg.date:
                    print(f"   {i}. {msg.date.strftime('%Y-%m-%d %H:%M:%S')} UTC")
        else:
            print(f"❌ Ошибка с фильтром 1 день: {result3['error']}")
            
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
    asyncio.run(test_date_filter())
