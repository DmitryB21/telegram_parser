"""
Тестирование доступных моделей эмбеддингов Yandex Cloud
"""
import asyncio
import aiohttp
import json
from config_utils import get_config

async def test_embedding_models():
    """Тестирование разных моделей эмбеддингов"""
    config = get_config()
    api_key = config['yandex_cloud'].get('api_key', '').strip()
    folder_id = config['yandex_cloud'].get('folder_id', '').strip()
    
    print("=" * 60)
    print("🧪 Тестирование моделей эмбеддингов Yandex Cloud")
    print("=" * 60)
    print()
    
    # Варианты моделей для тестирования (Yandex Cloud использует формат с версией в modelUri)
    models_to_test = [
        # Варианты без /latest (API может добавлять автоматически)
        f"emb://{folder_id}/text-search-yandex-query-doc-v1",
        f"emb://{folder_id}/yandexgpt/latest",
        f"emb://{folder_id}/text-search-doc",
        # Варианты с явным указанием версии
        f"emb://{folder_id}/text-search-yandex-query-doc-v1/latest",
        f"emb://{folder_id}/yandexgpt/latest/latest",
        # Варианты без emb:// префикса
        f"emb://yandexgpt/latest",
        f"emb://text-search-yandex-query-doc-v1/latest",
    ]
    
    headers = {
        "Authorization": f"Api-Key {api_key}",
        "x-folder-id": folder_id,
        "Content-Type": "application/json"
    }
    
    test_text = "Тест подключения"
    
    for model_name in models_to_test:
        print(f"Тестирую модель: {model_name}")
        
        # Формируем modelUri
        if model_name.startswith("emb://"):
            model_uri = model_name
        else:
            model_uri = f"emb://{folder_id}/{model_name}"
        
        payload = {
            "modelUri": model_uri,
            "text": test_text
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    "https://llm.api.cloud.yandex.net/foundationModels/v1/textEmbedding",
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    response_text = await response.text()
                    
                    if response.status == 200:
                        data = json.loads(response_text)
                        embedding = data.get("embedding", [])
                        print(f"   ✅ УСПЕХ! Размерность: {len(embedding)}")
                        print(f"   ✅ Правильный формат: {model_uri}")
                        print()
                        print("=" * 60)
                        print(f"✅ Рабочая модель найдена: {model_name}")
                        print(f"   Используйте этот формат в config.ini")
                        print("=" * 60)
                        return model_name
                    else:
                        try:
                            error_data = json.loads(response_text)
                            error_msg = error_data.get("message", response_text)
                            print(f"   ❌ {response.status}: {error_msg[:100]}")
                        except:
                            print(f"   ❌ {response.status}: {response_text[:100]}")
        except Exception as e:
            print(f"   ❌ Исключение: {str(e)[:100]}")
        
        print()
    
    print("=" * 60)
    print("❌ Ни одна из моделей не подошла")
    print("=" * 60)
    print()
    print("💡 Попробуйте:")
    print("   1. Проверить документацию Yandex Cloud AI для правильного имени модели")
    print("   2. Проверить, что модель доступна в вашем каталоге")
    print("   3. Использовать другой формат modelUri")
    
    return None

if __name__ == "__main__":
    result = asyncio.run(test_embedding_models())

