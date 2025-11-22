"""
Генератор заголовков событий через Yandex GPT
"""
import logging
import asyncio
import aiohttp
import hashlib
import json
from typing import List, Optional, Dict, Any
from collections import deque
from time import time
import threading

from config_utils import get_config

logger = logging.getLogger(__name__)


class LLMTitleGenerator:
    """Генератор заголовков через Yandex GPT"""
    
    def __init__(self, api_key: str = None, folder_id: str = None, 
                 model_name: str = "yandexgpt-lite", enable_cache: bool = True):
        """
        Инициализация генератора заголовков
        
        Args:
            api_key: API ключ Yandex Cloud
            folder_id: ID папки Yandex Cloud
            model_name: Название модели (yandexgpt-lite или yandexgpt)
            enable_cache: Включить кэширование
        """
        self.api_key = api_key
        self.folder_id = folder_id
        self.model_name = model_name
        self.enable_cache = enable_cache
        
        # Кэш для заголовков (hash текстов -> заголовок)
        self.cache: Dict[str, str] = {}
        
        # Rate limiting (9 запросов в секунду для Yandex Cloud)
        self.max_requests_per_second = 9
        self.request_times = deque()
        self.rate_limit_lock = threading.Lock()
        
        # Endpoint для генерации текста
        self.endpoint = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"
        
        # Проверяем доступность
        if not api_key or not folder_id:
            logger.warning("⚠️ Yandex Cloud API ключи не настроены. LLM генерация заголовков будет отключена.")
            self.enabled = False
        else:
            self.enabled = True
            logger.info(f"✅ LLM генератор заголовков инициализирован (модель: {model_name})")
    
    def _get_cache_key(self, texts: List[str]) -> str:
        """Получить ключ кэша на основе текстов"""
        # Сортируем тексты для консистентности
        texts_sorted = sorted(texts)
        # Создаем hash
        texts_str = "|".join(texts_sorted)
        return hashlib.md5(texts_str.encode('utf-8')).hexdigest()
    
    def _get_cached_title(self, cache_key: str) -> Optional[str]:
        """Получить заголовок из кэша"""
        if not self.enable_cache:
            return None
        return self.cache.get(cache_key)
    
    def _set_cached_title(self, cache_key: str, title: str):
        """Сохранить заголовок в кэш"""
        if not self.enable_cache:
            return
        self.cache[cache_key] = title
        # Ограничиваем размер кэша (храним последние 1000 заголовков)
        if len(self.cache) > 1000:
            # Удаляем самый старый (FIFO)
            oldest_key = next(iter(self.cache))
            del self.cache[oldest_key]
    
    async def _wait_for_rate_limit(self):
        """Ожидание для соблюдения rate limit (9 запросов в секунду)"""
        sleep_time = 0.0
        
        with self.rate_limit_lock:
            now = time()
            # Удаляем старые запросы (старше 1 секунды)
            while self.request_times and now - self.request_times[0] > 1.0:
                self.request_times.popleft()
            
            # Если достигнут лимит, вычисляем время ожидания
            if len(self.request_times) >= self.max_requests_per_second:
                sleep_time = 1.0 - (now - self.request_times[0])
                if sleep_time <= 0:
                    self.request_times.append(now)
                    return
            else:
                self.request_times.append(now)
                return
        
        # Если нужно подождать
        if sleep_time > 0:
            await asyncio.sleep(sleep_time)
            # Пересчитываем после ожидания
            with self.rate_limit_lock:
                now = time()
                while self.request_times and now - self.request_times[0] > 1.0:
                    self.request_times.popleft()
                self.request_times.append(now)
    
    def _prepare_prompt(self, texts: List[str], max_texts: int = 10, 
                       max_chars_per_text: int = 500) -> str:
        """
        Подготовка промпта для LLM
        
        Args:
            texts: Список текстов сообщений
            max_texts: Максимальное количество текстов для обработки
            max_chars_per_text: Максимальная длина каждого текста
        """
        # Ограничиваем количество текстов
        texts_limited = texts[:max_texts]
        
        # Ограничиваем длину каждого текста
        texts_processed = []
        for text in texts_limited:
            if len(text) > max_chars_per_text:
                text = text[:max_chars_per_text] + "..."
            texts_processed.append(text.strip())
        
        # Формируем промпт
        messages_text = "\n\n".join([f"Сообщение {i+1}: {text}" for i, text in enumerate(texts_processed)])
        
        prompt = f"""Ты - помощник для генерации кратких информативных заголовков новостных событий.

На основе следующих сообщений из одного кластера создай краткий заголовок (до 10 слов):
- Заголовок должен быть информативным и понятным
- Используй ключевые имена, места и события
- Избегай общих слов
- Заголовок должен быть на русском языке
- Не используй эмодзи и специальные символы

Сообщения:
{messages_text}

Заголовок:"""
        
        return prompt
    
    async def generate_title(self, texts: List[str], cluster_id: str = None,
                            max_texts: int = 10, max_chars_per_text: int = 500) -> Optional[str]:
        """
        Генерирует заголовок через LLM
        
        Args:
            texts: Список текстов сообщений в кластере
            cluster_id: ID кластера (для логирования)
            max_texts: Максимальное количество текстов для обработки
            max_chars_per_text: Максимальная длина каждого текста
        
        Returns:
            Сгенерированный заголовок (до 100 символов) или None при ошибке
        """
        if not self.enabled:
            logger.debug(f"LLM генерация отключена (кластер {cluster_id})")
            return None
        
        if not texts:
            logger.warning(f"Пустой список текстов для генерации заголовка (кластер {cluster_id})")
            return None
        
        try:
            # Проверяем кэш
            cache_key = self._get_cache_key(texts)
            cached_title = self._get_cached_title(cache_key)
            if cached_title:
                logger.debug(f"✅ Заголовок из кэша для кластера {cluster_id}")
                return cached_title
            
            # Подготавливаем промпт
            prompt = self._prepare_prompt(texts, max_texts, max_chars_per_text)
            
            logger.info(f"🤖 Генерация заголовка через LLM для кластера {cluster_id} ({len(texts)} сообщений)")
            
            # Соблюдаем rate limit
            await self._wait_for_rate_limit()
            
            # Формируем запрос
            # Для Yandex GPT modelUri имеет формат: gpt://folder-id/model-name/latest
            model_uri = f"gpt://{self.folder_id}/{self.model_name}/latest"
            
            payload = {
                "modelUri": model_uri,
                "completionOptions": {
                    "stream": False,
                    "temperature": 0.3,  # Низкая температура для более точных заголовков
                    "maxTokens": 50  # Короткие заголовки
                },
                "messages": [
                    {
                        "role": "user",
                        "text": prompt
                    }
                ]
            }
            
            logger.debug(f"📤 Отправка запроса к Yandex GPT для генерации заголовка (кластер {cluster_id})")
            
            # Отправляем запрос
            async with aiohttp.ClientSession() as session:
                timeout = aiohttp.ClientTimeout(total=30)
                async with session.post(
                    self.endpoint,
                    headers={
                        "Authorization": f"Api-Key {self.api_key}",
                        "x-folder-id": self.folder_id,
                        "Content-Type": "application/json"
                    },
                    json=payload,
                    timeout=timeout
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        # Извлекаем текст ответа
                        if "result" in data and "alternatives" in data["result"]:
                            if len(data["result"]["alternatives"]) > 0:
                                title = data["result"]["alternatives"][0]["message"]["text"].strip()
                                
                                # Очищаем заголовок от лишних символов
                                title = title.replace("\n", " ").replace("\r", " ")
                                # Убираем кавычки если они есть
                                if title.startswith('"') and title.endswith('"'):
                                    title = title[1:-1]
                                if title.startswith("'") and title.endswith("'"):
                                    title = title[1:-1]
                                
                                # Ограничиваем длину
                                title = title[:100]
                                
                                # Сохраняем в кэш
                                self._set_cached_title(cache_key, title)
                                
                                logger.info(f"✅ Заголовок сгенерирован для кластера {cluster_id}: {title[:50]}...")
                                return title
                            else:
                                logger.warning(f"⚠️ Пустой ответ от LLM для кластера {cluster_id}")
                                return None
                        else:
                            logger.warning(f"⚠️ Неожиданный формат ответа от LLM для кластера {cluster_id}: {data}")
                            return None
                    elif response.status == 429:
                        logger.warning(f"⚠️ Rate limit достигнут для кластера {cluster_id}, ожидание...")
                        await asyncio.sleep(2)
                        # Рекурсивный вызов с задержкой
                        return await self.generate_title(texts, cluster_id, max_texts, max_chars_per_text)
                    else:
                        error_text = await response.text()
                        logger.error(f"❌ Ошибка LLM генерации для кластера {cluster_id}: {response.status} - {error_text}")
                        return None
                        
        except asyncio.TimeoutError:
            logger.error(f"⏱️ Timeout при генерации заголовка для кластера {cluster_id}")
            return None
        except Exception as e:
            logger.error(f"❌ Ошибка генерации заголовка через LLM для кластера {cluster_id}: {e}")
            import traceback
            logger.debug(f"Трассировка: {traceback.format_exc()}")
            return None
    
    def clear_cache(self):
        """Очистить кэш"""
        self.cache.clear()
        logger.info("🗑️ Кэш заголовков очищен")


def get_llm_title_generator() -> Optional[LLMTitleGenerator]:
    """
    Получить экземпляр генератора заголовков из конфигурации
    
    Returns:
        LLMTitleGenerator или None если не настроен
    """
    try:
        config = get_config()
        
        if 'yandex_cloud' not in config:
            logger.debug("Секция yandex_cloud не найдена в конфиге")
            return None
        
        yandex_config = config['yandex_cloud']
        
        # Получаем ключи
        api_key = yandex_config.get('api_key', '').strip()
        folder_id = yandex_config.get('folder_id', '').strip()
        
        # Проверяем переменные окружения если ключи из ENV
        if api_key.startswith('ENV:'):
            import os
            env_key = api_key[4:]
            api_key = os.getenv(env_key, '')
        
        if folder_id.startswith('ENV:'):
            import os
            env_key = folder_id[4:]
            folder_id = os.getenv(env_key, '')
        
        # Модель для генерации
        model_name = yandex_config.get('generation_model', 'yandexgpt-lite')
        
        # Включить/выключить генерацию
        enable_generation = yandex_config.get('enable_title_generation', 'true').lower() == 'true'
        
        # Включить/выключить кэш
        enable_cache = yandex_config.get('enable_title_cache', 'true').lower() == 'true'
        
        if not api_key or not folder_id:
            logger.debug("API ключи Yandex Cloud не настроены для генерации заголовков")
            return None
        
        if not enable_generation:
            logger.debug("LLM генерация заголовков отключена в конфиге")
            return None
        
        generator = LLMTitleGenerator(
            api_key=api_key,
            folder_id=folder_id,
            model_name=model_name,
            enable_cache=enable_cache
        )
        
        return generator if generator.enabled else None
        
    except Exception as e:
        logger.error(f"Ошибка инициализации LLM генератора заголовков: {e}")
        import traceback
        logger.debug(f"Трассировка: {traceback.format_exc()}")
        return None

