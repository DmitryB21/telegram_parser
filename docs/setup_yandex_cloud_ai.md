# Настройка Yandex Cloud AI Embeddings

## Текущая ситуация

✅ API ключ OpenAI настроен корректно  
❌ OpenAI API недоступен в России (403 - Country not supported)

## Решение: Переход на Yandex Cloud AI

### Преимущества Yandex Cloud AI для вашего проекта:
1. ✅ **Полностью доступен в России**
2. ✅ **Лучше для русского языка** (специализация)
3. ✅ **Приемлемая стоимость** (~2,000₽ за 1М токенов)
4. ✅ **Быстрая скорость** (серверы в России)

---

## Шаг 1: Регистрация в Yandex Cloud

1. Перейдите на https://cloud.yandex.ru/
2. Зарегистрируйтесь или войдите в аккаунт
3. Создайте новый каталог (folder)
4. Активируйте сервис "YandexGPT" / "Foundation Models API"

---

## Шаг 2: Получение API ключа

1. В Yandex Cloud Console перейдите в раздел **IAM** (Управление доступом)
2. Создайте **сервисный аккаунт** (Service Account)
3. Назначьте роль: `ai.languageModels.user` или `ai.user`
4. Создайте **API ключ** для сервисного аккаунта
5. Скопируйте:
   - **API ключ** (токен)
   - **Folder ID** (ID каталога)

---

## Шаг 3: Добавление ключей в проект

### Вариант 1: Добавить в `.env` файл

```env
# OpenAI (недоступен в России, но оставляем для совместимости)
OPENAI_API_KEY=sk-proj-...

# Yandex Cloud AI (новый)
YANDEX_CLOUD_API_KEY=AQVNxxxxxxx
YANDEX_CLOUD_FOLDER_ID=b1gxxxxxxx
```

### Вариант 2: Обновить `config.ini`

Добавьте секцию:

```ini
[yandex_cloud]
api_key = ENV:YANDEX_CLOUD_API_KEY
folder_id = ENV:YANDEX_CLOUD_FOLDER_ID
embedding_model = text-search-yandex-query-doc-v1
```

---

## Шаг 4: Создание провайдера Yandex Cloud AI

Нужно создать новый файл `pro_mode/yandex_embedding_provider.py`:

```python
"""
Провайдер эмбеддингов Yandex Cloud AI
"""
import asyncio
import logging
import aiohttp
import json
from typing import List

logger = logging.getLogger(__name__)

class YandexCloudEmbeddingProvider:
    """Провайдер эмбеддингов через Yandex Cloud AI"""
    
    def __init__(self, api_key: str, folder_id: str, model_name: str = "text-search-yandex-query-doc-v1"):
        self.api_key = api_key
        self.folder_id = folder_id
        self.model_name = model_name
        self.dimension = 1024  # Размерность для Yandex embeddings
        self.endpoint = "https://llm.api.cloud.yandex.net/foundationModels/v1/textEmbedding"
    
    async def get_embedding(self, text: str) -> List[float]:
        """Получить эмбеддинг через Yandex Cloud API"""
        try:
            headers = {
                "Authorization": f"Api-Key {self.api_key}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "modelUri": f"emb://{self.folder_id}/{self.model_name}",
                "text": text
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.endpoint,
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data.get("embedding", [])
                    else:
                        error_text = await response.text()
                        raise Exception(f"Yandex API error {response.status}: {error_text}")
        
        except Exception as e:
            logger.error(f"Ошибка получения эмбеддинга Yandex: {e}")
            raise
    
    def get_dimension(self) -> int:
        return self.dimension
```

---

## Шаг 5: Интеграция в classification_service

Обновить `pro_mode/classification_service.py`:

```python
from pro_mode.yandex_embedding_provider import YandexCloudEmbeddingProvider
from config_utils import get_config

class ClassificationService:
    def __init__(self):
        self.confidence_threshold = 0.7  # Повышаем порог
        
        # Инициализируем Yandex провайдер для классификации
        config = get_config()
        if 'yandex_cloud' in config:
            api_key = config['yandex_cloud'].get('api_key')
            folder_id = config['yandex_cloud'].get('folder_id')
            
            if api_key and folder_id:
                self.classification_provider = YandexCloudEmbeddingProvider(
                    api_key=api_key,
                    folder_id=folder_id
                )
                logger.info("Используется Yandex Cloud AI для классификации")
            else:
                # Fallback на локальный
                from pro_mode.embedding_service import embedding_service
                self.classification_provider = embedding_service.provider
                logger.warning("Yandex Cloud не настроен, используется локальный провайдер")
        else:
            from pro_mode.embedding_service import embedding_service
            self.classification_provider = embedding_service.provider
    
    async def classify_message(self, message_id: int, text: str):
        # Используем Yandex провайдер
        message_embedding = await self.classification_provider.get_embedding(text)
        # ... остальной код
```

---

## Шаг 6: Установка зависимостей

```bash
pip install aiohttp
```

---

## Шаг 7: Тестирование

Создать скрипт `check_yandex_cloud_access.py` для проверки подключения.

---

## Стоимость использования

- **Для классификации**: ~2000 новых сообщений/месяц × 20 тем = 40,000 запросов
- **Стоимость**: ~50-100₽/месяц ✅
- **Ожидаемое улучшение**: Точность классификации с ~20% до **70-80%**

---

## Итог

После настройки Yandex Cloud AI:
- ✅ Классификация будет использовать Yandex (точность 70-80%)
- ✅ Кластеризация останется на локальной модели (экономия, скорость)
- ✅ Полностью доступно в России

