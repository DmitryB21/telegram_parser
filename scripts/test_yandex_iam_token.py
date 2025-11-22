"""
Проверка использования IAM токена вместо API ключа
"""
import asyncio
import aiohttp
import json
import subprocess
import sys
from config_utils import get_config

async def test_with_iam_token():
    """Попытка использовать IAM токен"""
    config = get_config()
    folder_id = config['yandex_cloud'].get('folder_id', '').strip()
    
    print("=" * 60)
    print("🔍 Тестирование с IAM токеном")
    print("=" * 60)
    print()
    
    # Пробуем получить IAM токен через YC CLI
    try:
        print("Попытка получить IAM токен через 'yc iam create-token'...")
        result = subprocess.run(
            ['yc', 'iam', 'create-token'],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode == 0:
            iam_token = result.stdout.strip()
            print(f"✅ IAM токен получен: {iam_token[:20]}...")
            
            headers = {
                "Authorization": f"Bearer {iam_token}",
                "x-folder-id": folder_id,
                "Content-Type": "application/json"
            }
            
            payload = {
                "modelUri": f"emb://{folder_id}/text-search-yandex-query-doc-v1",
                "text": "Тест"
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    "https://llm.api.cloud.yandex.net/foundationModels/v1/textEmbedding",
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    response_text = await response.text()
                    print(f"Status: {response.status}")
                    
                    if response.status == 200:
                        data = json.loads(response_text)
                        embedding = data.get("embedding", [])
                        print(f"✅ УСПЕХ! Размерность: {len(embedding)}")
                        print()
                        print("💡 РЕШЕНИЕ: Используйте IAM токен вместо API ключа!")
                        return True
                    else:
                        print(f"❌ Ошибка: {response_text[:200]}")
                        return False
        else:
            print("❌ YC CLI не установлен или не настроен")
            print(f"   Ошибка: {result.stderr}")
    except FileNotFoundError:
        print("❌ YC CLI не установлен")
        print("   Установите: https://cloud.yandex.ru/docs/cli/quickstart")
    except Exception as e:
        print(f"❌ Ошибка: {e}")
    
    print()
    print("=" * 60)
    print("⚠️ Не удалось получить IAM токен")
    print("=" * 60)
    print()
    print("💡 Альтернативные варианты:")
    print("   1. Установите YC CLI и используйте IAM токен")
    print("   2. Проверьте, что API ключ - это именно API ключ сервисного аккаунта")
    print("   3. Убедитесь, что сервисный аккаунт имеет роль ai.languageModels.user")
    
    return False

if __name__ == "__main__":
    asyncio.run(test_with_iam_token())

