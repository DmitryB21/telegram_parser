#!/usr/bin/env python3
"""
Диагностика информации о чате
"""
import asyncio
from config_utils import get_config
from parser_app.telegram_client_manager import TelegramClientManager

async def debug_chat_info():
    """Диагностика информации о чате"""
    print("🔍 Диагностика информации о чате")
    print("=" * 50)
    
    config = get_config()
    client_manager = TelegramClientManager(
        api_id=config['telegram']['api_id'],
        api_hash=config['telegram']['api_hash']
    )
    
    try:
        client = await client_manager.get_client()
        
        # Тестируем канал по username
        username = "rt_russian"
        print(f"🔍 Тестируем канал: @{username}")
        
        chat = await client.get_chat(username)
        print(f"✅ Канал найден:")
        print(f"   ID: {chat.id}")
        print(f"   Title: {chat.title}")
        print(f"   Username: {chat.username}")
        print(f"   Type: {type(chat.id)}")
        
        if chat.id is None:
            print("❌ ПРОБЛЕМА: chat.id = None!")
        else:
            print(f"✅ chat.id корректный: {chat.id}")
            
            # Тестируем get_chat_history
            print(f"\n🔍 Тестируем get_chat_history...")
            try:
                message_count = 0
                async for message in client.get_chat_history(chat.id, limit=3):
                    message_count += 1
                    text_preview = message.text[:50] + "..." if message.text else "[медиа/пусто]"
                    print(f"   Сообщение {message_count}: {message.date} - {text_preview}")
                    if message_count >= 3:
                        break
                print(f"✅ Успешно получено {message_count} сообщений")
            except Exception as e:
                print(f"❌ Ошибка get_chat_history: {e}")
                import traceback
                traceback.print_exc()
                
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
    asyncio.run(debug_chat_info())
