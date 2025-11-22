#!/usr/bin/env python3
"""
Тест исправления фильтра дат
"""
import asyncio
from datetime import datetime, timedelta
from config_utils import get_config
from parser_app.telegram_client_manager import TelegramClientManager
from parser_app.channel_parser import ChannelParser

async def test_date_filter():
    """Тестируем исправленный фильтр дат"""
    print("🧪 Тест исправленного фильтра дат")
    print("=" * 50)
    
    # Текущее время
    now_utc = datetime.utcnow()
    now_local = datetime.now()
    
    print(f"🕐 Текущее время UTC: {now_utc.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"🕐 Текущее время локальное: {now_local.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"🕐 Разница: {(now_local - now_utc).total_seconds() / 3600:.1f} часов")
    
    # Тестируем фильтр "за последние 3 дня"
    days_back = 3
    offset_utc = now_utc - timedelta(days=days_back)
    offset_local = now_local - timedelta(days=days_back)
    
    print(f"\n📅 Фильтр 'за последние {days_back} дня':")
    print(f"   UTC: с {offset_utc.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"   Локальное: с {offset_local.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Инициализация клиента
    config = get_config()
    client_manager = TelegramClientManager(
        api_id=config['telegram']['api_id'],
        api_hash=config['telegram']['api_hash']
    )
    parser = ChannelParser(client_manager)
    
    try:
        # Тестируем на одном канале
        channel_id = -1001036362176  # RT на русском
        print(f"\n🔍 Тестируем парсинг канала {channel_id}")
        
        result = await parser.parse_channel_complete(
            channel_identifier=channel_id,
            limit=10,
            days_back=3
        )
        
        if result['success']:
            print(f"✅ Успешно спарсено {result['message_count']} сообщений")
            
            # Показываем даты сообщений
            for i, msg in enumerate(result['messages'][:5], 1):
                if hasattr(msg, 'date') and msg.date:
                    print(f"   {i}. {msg.date.strftime('%Y-%m-%d %H:%M:%S')} UTC - {msg.text[:50]}...")
        else:
            print(f"❌ Ошибка: {result['error']}")
            
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await client_manager.close()

if __name__ == "__main__":
    asyncio.run(test_date_filter())
