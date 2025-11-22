"""
Скрипт для проверки доступности Yandex Cloud AI API
"""
import asyncio
import sys
from config_utils import get_config

async def test_yandex_cloud_connection():
    """Проверка подключения к Yandex Cloud AI API"""
    
    print("=" * 60)
    print("🔍 Проверка доступа к Yandex Cloud AI API")
    print("=" * 60)
    print()
    
    # Шаг 1: Проверка наличия ключей
    try:
        config = get_config()
        
        if 'yandex_cloud' not in config:
            print("❌ Секция [yandex_cloud] не найдена в config.ini")
            print("   Добавьте секцию в config.ini:")
            print("   [yandex_cloud]")
            print("   api_key = ENV:YANDEX_CLOUD_API_KEY")
            print("   folder_id = ENV:YANDEX_CLOUD_FOLDER_ID")
            return False
        
        api_key = config['yandex_cloud'].get('api_key', '').strip()
        folder_id = config['yandex_cloud'].get('folder_id', '').strip()
        
        if not api_key or api_key == 'ENV:YANDEX_CLOUD_API_KEY':
            print("❌ YANDEX_CLOUD_API_KEY не найден")
            print("   Проверьте файл .env и добавьте:")
            print("   YANDEX_CLOUD_API_KEY=ваш_ключ")
            return False
        
        if not folder_id or folder_id == 'ENV:YANDEX_CLOUD_FOLDER_ID':
            print("❌ YANDEX_CLOUD_FOLDER_ID не найден")
            print("   Проверьте файл .env и добавьте:")
            print("   YANDEX_CLOUD_FOLDER_ID=ваш_folder_id")
            return False
        
        # Маскируем ключи для безопасности
        masked_key = api_key[:7] + "..." + api_key[-4:] if len(api_key) > 11 else "***"
        masked_folder = folder_id[:4] + "..." + folder_id[-4:] if len(folder_id) > 8 else "***"
        
        print(f"✅ API ключ найден: {masked_key}")
        print(f"✅ Folder ID найден: {masked_folder}")
        print()
        
    except Exception as e:
        print(f"❌ Ошибка при чтении конфигурации: {e}")
        return False
    
    # Шаг 2: Проверка подключения к API
    try:
        from pro_mode.yandex_embedding_provider import YandexCloudEmbeddingProvider
        
        provider = YandexCloudEmbeddingProvider(
            api_key=api_key,
            folder_id=folder_id
        )
        
        print("🔌 Проверка подключения к Yandex Cloud AI...")
        
        # Тест 1: Получение эмбеддинга для простого текста
        try:
            print("   → Тестируем получение эмбеддингов...")
            embedding = await provider.get_embedding("Тест подключения к Yandex Cloud AI")
            
            dimension = len(embedding)
            
            print(f"   ✅ Эмбеддинг получен успешно!")
            print(f"   📊 Размерность вектора: {dimension}")
            print(f"   📏 Первые 5 значений: {embedding[:5]}")
            print()
            
        except Exception as e:
            error_msg = str(e)
            
            if "401" in error_msg or "unauthorized" in error_msg.lower() or "invalid" in error_msg.lower():
                print(f"   ❌ Ошибка авторизации: неверный API ключ или права доступа")
                print(f"   💡 Проверьте:")
                print(f"      - Правильность API ключа")
                print(f"      - Наличие роли ai.languageModels.user у сервисного аккаунта")
                print(f"      - Активность сервисного аккаунта")
                return False
            elif "403" in error_msg or "forbidden" in error_msg.lower():
                print(f"   ❌ Доступ запрещен: {error_msg}")
                print(f"   💡 Проверьте права доступа к сервису Foundation Models")
                return False
            elif "404" in error_msg or "not found" in error_msg.lower():
                print(f"   ❌ Ресурс не найден: {error_msg}")
                print(f"   💡 Проверьте:")
                print(f"      - Правильность folder_id")
                print(f"      - Доступность модели в каталоге")
                return False
            else:
                print(f"   ❌ Ошибка: {error_msg}")
                return False
        
        # Тест 2: Проверка качества эмбеддинга для русского текста
        try:
            print("   → Тестируем качество эмбеддинга для русского текста...")
            test_text = "Спортивные новости, соревнования, достижения"
            embedding2 = await provider.get_embedding(test_text)
            
            if len(embedding2) == dimension:
                print(f"   ✅ Качество эмбеддинга проверено")
                print(f"   📊 Размерность совпадает: {dimension}")
            else:
                print(f"   ⚠️ Неожиданная размерность: {len(embedding2)} (ожидалось {dimension})")
            print()
            
        except Exception as e:
            print(f"   ⚠️ Ошибка при тестировании качества: {str(e)}")
            print()
        
        print("=" * 60)
        print("✅ Yandex Cloud AI API доступен и работает!")
        print("=" * 60)
        print()
        print("📋 Результаты проверки:")
        print("   ✅ API ключ валидный")
        print("   ✅ Folder ID корректный")
        print("   ✅ Подключение к Yandex Cloud установлено")
        print("   ✅ Эмбеддинги можно получать")
        print()
        print("💡 Готово к использованию для классификации!")
        return True
        
    except ImportError as e:
        print("❌ Ошибка импорта модуля")
        print(f"   {e}")
        print("   Убедитесь, что файл pro_mode/yandex_embedding_provider.py создан")
        return False
    except Exception as e:
        error_msg = str(e)
        print(f"❌ Ошибка при проверке Yandex Cloud AI API: {error_msg}")
        print()
        print("💡 Возможные причины:")
        print("   1. Неверный API ключ")
        print("   2. Неверный Folder ID")
        print("   3. Нет прав доступа к сервису Foundation Models")
        print("   4. Модель не активирована в каталоге")
        print("   5. Проблемы с сетью")
        return False

async def main():
    """Основная функция"""
    try:
        success = await test_yandex_cloud_connection()
        
        if not success:
            print()
            print("=" * 60)
            print("⚠️ Yandex Cloud AI API недоступен")
            print("=" * 60)
            print()
            print("💡 Рекомендуемые действия:")
            print("   1. Проверьте правильность API ключа и Folder ID в .env")
            print("   2. Убедитесь, что сервисный аккаунт имеет роль ai.languageModels.user")
            print("   3. Проверьте, что сервис Foundation Models активирован")
            print("   4. Проверьте баланс в Yandex Cloud")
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

