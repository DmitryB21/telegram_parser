"""
Скрипт для проверки доступности OpenAI API
Проверяет подключение, валидность ключа и возможность получения эмбеддингов
"""

import asyncio
import os
import sys

# Используем config_utils для правильной загрузки конфигурации
try:
    from config_utils import get_config
    config = get_config()
    
    # Получаем API ключ через config_utils (он правильно читает .env)
    if 'openai' in config:
        api_key_from_config = config['openai'].get('api_key', '')
        print(f"📁 Конфигурация загружена через config_utils")
    else:
        api_key_from_config = ''
except Exception as e:
    print(f"⚠️ Ошибка загрузки через config_utils: {e}")
    api_key_from_config = ''

async def test_openai_connection():
    """Проверка подключения к OpenAI API"""
    
    print("=" * 60)
    print("🔍 Проверка доступа к OpenAI API")
    print("=" * 60)
    print()
    
    # Шаг 1: Проверка наличия API ключа
    # Используем ключ из config_utils (он уже загружен в начале скрипта)
    api_key = api_key_from_config.strip() if api_key_from_config else ''
    
    # Если ключ пустой, пробуем из переменных окружения
    if not api_key or api_key == '' or api_key == 'ENV:OPENAI_API_KEY':
        import os
        from dotenv import load_dotenv
        
        # Загружаем .env
        _project_root = os.path.dirname(os.path.abspath(__file__))
        _env_path = os.path.join(_project_root, '.env')
        
        for path in [_env_path, os.path.join(os.getcwd(), '.env')]:
            if os.path.exists(path):
                load_dotenv(dotenv_path=path, override=True)
                break
        else:
            load_dotenv(override=True)
        
        api_key = os.environ.get('OPENAI_API_KEY', '').strip()
    
    if not api_key or api_key == '' or api_key == 'ENV:OPENAI_API_KEY':
        print("❌ OPENAI_API_KEY не найден")
        print("   Проверьте:")
        print("   1. Файл .env существует в корне проекта")
        print("   2. Строка OPENAI_API_KEY=ваш_ключ присутствует")
        print("   3. Ключ не пустой и не содержит ENV: префикс")
        return False
    
    # Маскируем ключ для безопасности
    masked_key = api_key[:7] + "..." + api_key[-4:] if len(api_key) > 11 else "***"
    print(f"✅ API ключ найден: {masked_key}")
    print()
    
    # Шаг 2: Проверка подключения к OpenAI
    try:
        from openai import AsyncOpenAI
        
        client = AsyncOpenAI(api_key=api_key)
        
        print("🔌 Проверка подключения к OpenAI...")
        
        # Тест 1: Проверка доступности API через простой запрос эмбеддингов
        try:
            print("   → Тестируем получение эмбеддингов...")
            response = await client.embeddings.create(
                model="text-embedding-3-small",  # Используем small для экономии
                input="Тест подключения"
            )
            
            embedding = response.data[0].embedding
            dimension = len(embedding)
            
            print(f"   ✅ Эмбеддинг получен успешно!")
            print(f"   📊 Размерность вектора: {dimension}")
            print()
            
        except Exception as e:
            error_msg = str(e)
            
            if "401" in error_msg or "unauthorized" in error_msg.lower():
                print(f"   ❌ Ошибка авторизации: неверный API ключ")
                print(f"   💡 Проверьте правильность ключа в .env файле")
                return False
            elif "403" in error_msg or "forbidden" in error_msg.lower():
                print(f"   ❌ Доступ запрещен: {error_msg}")
                
                if "unsupported_country" in error_msg.lower() or "country" in error_msg.lower():
                    print(f"   🌍 ПРОБЛЕМА: OpenAI недоступен в вашем регионе (Россия)")
                    print(f"   💡 РЕШЕНИЕ: Используйте Yandex Cloud AI Embeddings")
                    print(f"      - Доступен в России ✅")
                    print(f"      - Лучше для русского языка ✅")
                    print(f"      - Инструкция: см. setup_yandex_cloud_ai.md")
                else:
                    print(f"   💡 Возможные причины:")
                    print(f"      - API ключ не имеет прав на использование embeddings")
                    print(f"      - Аккаунт заблокирован или ограничен")
                return False
            elif "429" in error_msg or "rate limit" in error_msg.lower():
                print(f"   ⚠️ Превышен лимит запросов: {error_msg}")
                print(f"   💡 Подождите некоторое время и попробуйте снова")
                return False
            elif "connection" in error_msg.lower() or "timeout" in error_msg.lower():
                print(f"   ❌ Ошибка подключения: {error_msg}")
                print(f"   💡 Возможные причины:")
                print(f"      - Нет подключения к интернету")
                print(f"      - OpenAI недоступен в вашем регионе (нужен VPN)")
                print(f"      - Проблемы с сетевым соединением")
                return False
            else:
                print(f"   ❌ Ошибка: {error_msg}")
                return False
        
        # Тест 2: Проверка модели text-embedding-3-large (если используется)
        try:
            print("   → Проверяем модель text-embedding-3-large...")
            response = await client.embeddings.create(
                model="text-embedding-3-large",
                input="Тест модели"
            )
            
            embedding = response.data[0].embedding
            dimension = len(embedding)
            
            print(f"   ✅ Модель text-embedding-3-large доступна!")
            print(f"   📊 Размерность вектора: {dimension}")
            print()
            
        except Exception as e:
            error_msg = str(e)
            if "model" in error_msg.lower() and "not found" in error_msg.lower():
                print(f"   ⚠️ Модель text-embedding-3-large недоступна: {error_msg}")
                print(f"   💡 Используйте text-embedding-3-small или другую доступную модель")
            else:
                print(f"   ⚠️ Ошибка при тестировании модели: {error_msg}")
            print()
        
        # Тест 3: Проверка информации об аккаунте (если доступно)
        try:
            print("   → Проверяем информацию об аккаунте...")
            # Пытаемся получить баланс через список моделей (косвенный способ)
            models = await client.models.list()
            print(f"   ✅ Доступ к API получен")
            print(f"   📋 Доступно моделей: {len(list(models))}")
            print()
        except Exception as e:
            print(f"   ⚠️ Не удалось получить информацию об аккаунте: {str(e)}")
            print()
        
        print("=" * 60)
        print("✅ OpenAI API доступен и работает!")
        print("=" * 60)
        print()
        print("📋 Результаты проверки:")
        print("   ✅ API ключ валидный")
        print("   ✅ Подключение к OpenAI установлено")
        print("   ✅ Эмбеддинги можно получать")
        print()
        print("💡 Рекомендация: Можно использовать OpenAI embeddings для классификации")
        return True
        
    except ImportError:
        print("❌ Библиотека openai не установлена")
        print("   Установите: pip install openai")
        return False
    except Exception as e:
        error_msg = str(e)
        print(f"❌ Ошибка при проверке OpenAI API: {error_msg}")
        print()
        print("💡 Возможные причины:")
        print("   1. OpenAI недоступен в России (нужен VPN)")
        print("   2. Неверный формат API ключа")
        print("   3. Проблемы с сетью")
        print("   4. Аккаунт заблокирован или ограничен")
        print()
        print("💡 Альтернатива: Используйте Yandex Cloud AI Embeddings")
        print("   (доступен в России, лучше для русского языка)")
        return False

async def main():
    """Основная функция"""
    try:
        # Проверяем аргументы командной строки для API ключа
        if len(sys.argv) > 1:
            api_key_arg = sys.argv[1]
            if api_key_arg.startswith('sk-'):
                print("🔑 Использован API ключ из аргумента командной строки")
                global api_key_from_config
                api_key_from_config = api_key_arg
        
        success = await test_openai_connection()
        
        if not success:
            print()
            print("=" * 60)
            print("⚠️ OpenAI API недоступен")
            print("=" * 60)
            print()
            print("💡 Рекомендуемые действия:")
            print("   1. Если вы в России: используйте Yandex Cloud AI вместо OpenAI")
            print("   2. Если есть VPN: проверьте подключение через VPN")
            print("   3. Проверьте правильность API ключа в .env")
            print("   4. Проверьте баланс на аккаунте OpenAI")
            sys.exit(1)
        else:
            sys.exit(0)
            
    except KeyboardInterrupt:
        print("\n\n⚠️ Проверка прервана пользователем")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Критическая ошибка: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())

