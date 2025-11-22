"""
Провайдер эмбеддингов Yandex Cloud AI
"""
import asyncio
import logging
import aiohttp
import json
import threading
from typing import List
from collections import deque
from time import time

logger = logging.getLogger(__name__)

class YandexCloudEmbeddingProvider:
    """Провайдер эмбеддингов через Yandex Cloud AI"""
    
    def __init__(self, api_key: str, folder_id: str, model_name: str = "text-search-doc"):
        self.api_key = api_key
        self.folder_id = folder_id
        self.model_name = model_name
        self.dimension = 256  # Размерность для Yandex embeddings (text-search-doc)
        self.endpoint = "https://llm.api.cloud.yandex.net/foundationModels/v1/textEmbedding"
        
        # Rate limiting: максимум 9 запросов в секунду (оставляем запас от лимита 10)
        self.max_requests_per_second = 9
        self.request_times = deque()
        # Используем threading.Lock вместо asyncio.Lock для избежания проблем с event loop
        # threading.Lock не привязан к конкретному event loop и работает в любом контексте
        self.rate_limit_lock = threading.Lock()
    
    async def _wait_for_rate_limit(self):
        """Ожидание для соблюдения rate limit (9 запросов в секунду)"""
        logger.info(f"🔒 Начало rate limit проверки...")
        sleep_time = 0.0  # Инициализируем переменную
        
        # Используем threading.Lock для синхронной части
        with self.rate_limit_lock:
            now = time()
            logger.info(f"🔒 Текущее время: {now}, количество запросов в истории: {len(self.request_times)}")
            # Удаляем старые запросы (старше 1 секунды)
            removed = 0
            while self.request_times and now - self.request_times[0] > 1.0:
                self.request_times.popleft()
                removed += 1
            if removed > 0:
                logger.info(f"🔒 Удалено {removed} старых запросов из истории")
            
            # Если достигнут лимит, вычисляем время ожидания
            if len(self.request_times) >= self.max_requests_per_second:
                sleep_time = 1.0 - (now - self.request_times[0])
                logger.info(f"🔒 Rate limit достигнут! Ожидание {sleep_time:.3f} секунд...")
                if sleep_time <= 0:
                    # Если sleep_time <= 0, просто добавляем запрос
                    self.request_times.append(now)
                    logger.info(f"🔒 Rate limit проверка завершена (запрос добавлен, sleep_time={sleep_time})")
                    return
                # Если sleep_time > 0, выходим из блока with, чтобы освободить lock перед sleep
            else:
                logger.info(f"🔒 Rate limit не достигнут ({len(self.request_times)}/{self.max_requests_per_second})")
                # Добавляем текущий запрос сразу
                self.request_times.append(now)
                logger.info(f"🔒 Rate limit проверка завершена (запрос добавлен в историю)")
                return
        
        # Если мы дошли сюда, значит нужно подождать (sleep_time > 0 и lock освобожден)
        if sleep_time > 0:
            logger.info(f"🔒 Освобождение lock перед ожиданием...")
            await asyncio.sleep(sleep_time)
            logger.info(f"🔒 Ожидание завершено, пересчитываем историю...")
            # Пересчитываем после ожидания (снова с lock)
            with self.rate_limit_lock:
                now = time()
                logger.info(f"🔒 После ожидания: текущее время {now}, история: {len(self.request_times)} запросов")
                while self.request_times and now - self.request_times[0] > 1.0:
                    self.request_times.popleft()
                logger.info(f"🔒 После очистки старых запросов: {len(self.request_times)} запросов")
                # Добавляем текущий запрос
                self.request_times.append(now)
                logger.info(f"🔒 Запрос добавлен в историю, итого: {len(self.request_times)} запросов")
            logger.info(f"🔒 Rate limit проверка завершена (после ожидания)")
    
    async def get_embedding(self, text: str) -> List[float]:
        """Получить эмбеддинг через Yandex Cloud API"""
        try:
            if not text or not text.strip():
                raise ValueError("Текст не может быть пустым")
            
            # Соблюдаем rate limiting перед запросом
            logger.info(f"⏳ Ожидание rate limit для текста: {text[:50]}...")
            try:
                await self._wait_for_rate_limit()
                logger.info(f"✅ Rate limit пройден, отправка запроса...")
            except Exception as e:
                logger.error(f"❌ ОШИБКА в rate limit: {e}")
                import traceback
                logger.error(f"Трассировка: {traceback.format_exc()}")
                raise
            
            # Yandex Cloud использует заголовок x-folder-id и Api-Key для авторизации
            headers = {
                "Authorization": f"Api-Key {self.api_key}",
                "x-folder-id": self.folder_id,
                "Content-Type": "application/json"
            }
            
            # Формат modelUri для embeddings
            # Попробуем разные форматы в зависимости от модели
            if "text-search" in self.model_name:
                # Для моделей поиска используем формат без версии
                model_uri = f"emb://{self.folder_id}/{self.model_name}"
            else:
                model_uri = f"emb://{self.folder_id}/{self.model_name}"
            
            payload = {
                "modelUri": model_uri,
                "text": text
            }
            
            logger.info(f"📤 Отправка запроса к Yandex API для текста: {text[:50]}...")
            logger.info(f"🔗 Endpoint: {self.endpoint}, Model URI: {model_uri}")
            
            # Используем async with для автоматического закрытия сессии
            try:
                logger.info(f"⏳ Создание HTTP сессии и отправка запроса к Yandex API...")
                async with aiohttp.ClientSession() as session:
                    logger.info(f"⏳ Ожидание ответа от Yandex API (timeout: 30 сек)...")
                    async with session.post(
                        self.endpoint,
                        headers=headers,
                        json=payload,
                        timeout=aiohttp.ClientTimeout(total=30, connect=10)
                    ) as response:
                        logger.info(f"📥 Получен HTTP статус от Yandex API: {response.status}")
                        logger.info(f"📥 Начало чтения тела ответа...")
                        response_text = await response.text()
                        logger.info(f"📥 Тело ответа прочитано, длина: {len(response_text)} символов")
                        
                        if response.status == 200:
                            data = json.loads(response_text)
                            embedding = data.get("embedding", [])
                            if not embedding:
                                raise ValueError("Пустой эмбеддинг в ответе API")
                            logger.info(f"✅ Эмбеддинг успешно получен (размерность: {len(embedding)})")
                            return embedding
                        else:
                            try:
                                error_data = json.loads(response_text)
                                error_msg = error_data.get("message", response_text)
                            except:
                                error_msg = response_text
                            
                            # Если 429 ошибка (rate limit), ждем дольше
                            if response.status == 429:
                                logger.warning(f"⚠️ Rate limit достигнут, ожидаем 2 секунды перед повтором...")
                                await asyncio.sleep(2.0)
                                # Очищаем историю запросов после ожидания
                                with self.rate_limit_lock:
                                    self.request_times.clear()
                            
                            error_msg_full = f"Yandex API error {response.status}: {error_msg}"
                            logger.error(f"❌ {error_msg_full}")
                            logger.error(f"📄 Полный ответ: {response_text[:500]}")
                            raise Exception(error_msg_full)
            except asyncio.TimeoutError as e:
                logger.error(f"⏱️ TIMEOUT при запросе к Yandex API для текста: {text[:50]}...")
                logger.error(f"⏱️ Детали timeout: {e}")
                import traceback
                logger.error(f"⏱️ Трассировка timeout: {traceback.format_exc()}")
                raise Exception("Timeout при запросе к Yandex API (превышено 30 секунд)")
            except aiohttp.ClientError as e:
                logger.error(f"🔌 ОШИБКА ПОДКЛЮЧЕНИЯ к Yandex API: {e}")
                logger.error(f"🔌 Тип ошибки: {type(e).__name__}")
                import traceback
                logger.error(f"🔌 Трассировка: {traceback.format_exc()}")
                raise Exception(f"Ошибка подключения к Yandex API: {e}")
            except Exception as e:
                logger.error(f"❌ НЕОЖИДАННАЯ ОШИБКА при запросе к Yandex API: {e}")
                logger.error(f"❌ Тип ошибки: {type(e).__name__}")
                import traceback
                logger.error(f"❌ Трассировка: {traceback.format_exc()}")
                raise
        
        except asyncio.TimeoutError:
            logger.error(f"⏱️ Timeout при запросе к Yandex API для текста: {text[:50]}...")
            raise Exception("Timeout при запросе к Yandex API (превышено 30 секунд)")
        except aiohttp.ClientError as e:
            logger.error(f"🔌 Ошибка HTTP при получении эмбеддинга Yandex: {e}")
            raise Exception(f"Ошибка подключения к Yandex API: {e}")
        except json.JSONDecodeError as e:
            logger.error(f"❌ Ошибка парсинга JSON ответа Yandex: {e}")
            raise Exception(f"Неверный формат ответа от Yandex API")
        except Exception as e:
            logger.error(f"❌ Ошибка получения эмбеддинга Yandex: {e}")
            import traceback
            logger.error(f"Трассировка: {traceback.format_exc()}")
            raise
    
    def get_dimension(self) -> int:
        """Получить размерность эмбеддингов"""
        return self.dimension

