#!/usr/bin/env python3
"""
Диагностика проблемы с пустым парсингом
"""
import asyncio
from datetime import datetime, timedelta
from config_utils import get_config
from parser_app.telegram_client_manager import TelegramClientManager
from parser_app.channel_parser import ChannelParser

async def debug_parsing():
    """Диагностика проблемы с парсингом"""
    print("🔍 Диагностика проблемы с пустым парсингом")
    print("=" * 60)
    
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
        # Получаем список каналов из конфига
        from parser_app.channel_provider import load_channels_from_file
        channels = load_channels_from_file("channel_sources/channels.json")
        
        if not channels:
            print("❌ Каналы не найдены в конфиге")
            return
            
        print(f"\n📺 Найдено каналов в конфиге: {len(channels)}")
        
        # Тестируем первые 3 канала
        for i, channel in enumerate(channels[:3], 1):
            print(f"\n🔍 Тестируем канал {i}: {channel.get('name', channel.get('title', 'Unknown'))}")
            print(f"   ID: {channel.get('id')}")
            print(f"   Username: {channel.get('username', 'N/A')}")
            
            try:
                # Пробуем получить информацию о канале (используем username, так как ID нет)
                channel_identifier = channel.get('username')
                if not channel_identifier:
                    print("   ❌ Нет username для канала")
                    continue
                    
                chat = await parser.get_channel_info(channel_identifier)
                
                if not chat:
                    print("   ❌ Канал недоступен")
                    continue
                    
                print(f"   ✅ Канал доступен: {chat.title}")
                
                # Тестируем парсинг без фильтра (последние 5 сообщений)
                print("   🔍 Тестируем парсинг без фильтра (5 сообщений)...")
                result_no_filter = await parser.parse_channel_complete(
                    channel_identifier=channel_identifier,
                    limit=5,
                    days_back=0
                )
                
                if result_no_filter['success']:
                    print(f"   ✅ Без фильтра: {result_no_filter['message_count']} сообщений")
                    
                    # Показываем даты сообщений
                    for j, msg in enumerate(result_no_filter['messages'][:3], 1):
                        if hasattr(msg, 'date') and msg.date:
                            print(f"      {j}. {msg.date.strftime('%Y-%m-%d %H:%M:%S')} UTC - {msg.text[:50]}...")
                else:
                    print(f"   ❌ Ошибка без фильтра: {result_no_filter['error']}")
                
                # Тестируем парсинг с фильтром
                print("   🔍 Тестируем парсинг с фильтром (3 дня)...")
                result_with_filter = await parser.parse_channel_complete(
                    channel_identifier=channel_identifier,
                    limit=10,
                    days_back=3
                )
                
                if result_with_filter['success']:
                    print(f"   ✅ С фильтром: {result_with_filter['message_count']} сообщений")
                    
                    if result_with_filter['message_count'] == 0:
                        print("   ⚠️  Фильтр отсеивает все сообщения!")
                        
                        # Проверяем, есть ли сообщения в нужном диапазоне
                        print("   🔍 Проверяем сообщения в диапазоне...")
                        client = await client_manager.get_client()
                        recent_messages = []
                        async for msg in client.get_chat_history(chat.id, limit=20):
                            recent_messages.append(msg)
                            if len(recent_messages) >= 20:
                                break
                        
                        print(f"   📊 Последние 20 сообщений:")
                        for j, msg in enumerate(recent_messages[:10], 1):
                            if hasattr(msg, 'date') and msg.date:
                                is_in_range = msg.date >= offset_utc
                                status = "✅" if is_in_range else "❌"
                                print(f"      {j}. {status} {msg.date.strftime('%Y-%m-%d %H:%M:%S')} UTC - {msg.text[:50]}...")
                else:
                    print(f"   ❌ Ошибка с фильтром: {result_with_filter['error']}")
                    
            except Exception as e:
                print(f"   ❌ Ошибка: {e}")
                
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
    asyncio.run(debug_parsing())
