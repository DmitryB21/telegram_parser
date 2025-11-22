"""
Тестирование разных форматов запросов к Yandex Cloud AI API
"""
import asyncio
import aiohttp
import json
from config_utils import get_config

async def test_different_formats():
    """Тестирование разных форматов запросов"""
    config = get_config()
    api_key = config['yandex_cloud'].get('api_key', '').strip()
    folder_id = config['yandex_cloud'].get('folder_id', '').strip()
    
    print("=" * 60)
    print("🧪 Тестирование форматов запросов к Yandex Cloud AI")
    print("=" * 60)
    print(f"API Key: {api_key[:10]}...{api_key[-5:]}")
    print(f"Folder ID: {folder_id}")
    print()
    
    test_text = "Тест"
    
    # Вариант 1: С x-folder-id в заголовках
    print("Вариант 1: Api-Key + x-folder-id в заголовках")
    headers1 = {
        "Authorization": f"Api-Key {api_key}",
        "x-folder-id": folder_id,
        "Content-Type": "application/json"
    }
    payload1 = {
        "modelUri": f"emb://{folder_id}/text-search-yandex-query-doc-v1",
        "text": test_text
    }
    await try_request(headers1, payload1, "https://llm.api.cloud.yandex.net/foundationModels/v1/textEmbedding")
    
    # Вариант 2: Только Api-Key, folder-id в modelUri
    print("\nВариант 2: Только Api-Key")
    headers2 = {
        "Authorization": f"Api-Key {api_key}",
        "Content-Type": "application/json"
    }
    payload2 = {
        "modelUri": f"emb://{folder_id}/text-search-yandex-query-doc-v1",
        "text": test_text
    }
    await try_request(headers2, payload2, "https://llm.api.cloud.yandex.net/foundationModels/v1/textEmbedding")
    
    # Вариант 3: Bearer токен (если это не API ключ)
    print("\nВариант 3: Bearer токен")
    headers3 = {
        "Authorization": f"Bearer {api_key}",
        "x-folder-id": folder_id,
        "Content-Type": "application/json"
    }
    payload3 = {
        "modelUri": f"emb://{folder_id}/text-search-yandex-query-doc-v1",
        "text": test_text
    }
    await try_request(headers3, payload3, "https://llm.api.cloud.yandex.net/foundationModels/v1/textEmbedding")
    
    # Вариант 4: Проверка доступных моделей
    print("\nВариант 4: Получение списка моделей")
    headers4 = {
        "Authorization": f"Api-Key {api_key}",
        "x-folder-id": folder_id
    }
    await try_list_models(headers4)

async def try_request(headers, payload, url):
    """Попытка выполнить запрос"""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                url,
                headers=headers,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=10)
            ) as response:
                response_text = await response.text()
                print(f"   Status: {response.status}")
                
                if response.status == 200:
                    data = json.loads(response_text)
                    embedding = data.get("embedding", [])
                    print(f"   ✅ УСПЕХ! Размерность: {len(embedding)}")
                    return True
                else:
                    try:
                        error_data = json.loads(response_text)
                        error_msg = error_data.get("message", response_text)
                        print(f"   ❌ Ошибка: {error_msg}")
                    except:
                        print(f"   ❌ Ошибка: {response_text[:200]}")
                    return False
    except Exception as e:
        print(f"   ❌ Исключение: {e}")
        return False

async def try_list_models(headers):
    """Попытка получить список доступных моделей"""
    try:
        url = "https://llm.api.cloud.yandex.net/foundationModels/v1/models"
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=10)
            ) as response:
                response_text = await response.text()
                print(f"   Status: {response.status}")
                if response.status == 200:
                    data = json.loads(response_text)
                    models = data.get("models", [])
                    print(f"   ✅ Доступно моделей: {len(models)}")
                    if models:
                        print(f"   Первая модель: {models[0].get('name', 'N/A')}")
                else:
                    print(f"   ❌ Ошибка: {response_text[:200]}")
    except Exception as e:
        print(f"   ❌ Исключение: {e}")

if __name__ == "__main__":
    asyncio.run(test_different_formats())

