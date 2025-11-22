# 📋 ДЕТАЛЬНОЕ ОПИСАНИЕ ПРОЦЕССА КЛАССИФИКАЦИИ

## 🎯 ОБЗОР

Классификация сообщений происходит через **semantic similarity** на основе векторных представлений (эмбеддингов) текста. Система использует два возможных провайдера эмбеддингов:
1. **Yandex Cloud AI Embeddings** (приоритетный, если настроен)
2. **Локальная модель sentence-transformers** (fallback)

---

## 📦 ЭТАП 1: ИНИЦИАЛИЗАЦИЯ СЕРВИСА

### 1.1 Создание экземпляра `ClassificationService`

**Файл:** `pro_mode/classification_service.py:14-23`

При запуске приложения создается глобальный экземпляр:
```python
classification_service = ClassificationService()
```

**Что происходит:**
- Устанавливается порог уверенности по умолчанию: `0.7`
- Вызывается метод `_init_embedding_provider()` для выбора провайдера эмбеддингов

### 1.2 Выбор провайдера эмбеддингов

**Файл:** `pro_mode/classification_service.py:25-63`

**Алгоритм выбора:**

1. **Попытка подключения к Yandex Cloud AI:**
   - Читается конфигурация из `config.ini` → секция `[yandex_cloud]`
   - Проверяются ключи:
     - `api_key` (должен быть заполнен и не содержать `ENV:YANDEX_CLOUD_API_KEY`)
     - `folder_id` (должен быть заполнен и не содержать `ENV:YANDEX_CLOUD_FOLDER_ID`)
   - Если ключи валидны:
     - Импортируется `YandexCloudEmbeddingProvider`
     - Читается название модели из конфига (по умолчанию: `text-search-doc`)
     - Создается провайдер с параметрами:
       - `api_key`
       - `folder_id`
       - `model_name`
     - **Успех:** Логируется сообщение `"✅ Используется Yandex Cloud AI для классификации"`
     - **Ошибка:** Fallback на локальный провайдер

2. **Fallback на локальный провайдер:**
   - Импортируется `LocalEmbeddingProvider` из `pro_mode/embedding_service.py`
   - Используется модель `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
   - Логируется сообщение `"Используется локальный провайдер эмбеддингов для классификации"`

**Важно:** Система **НЕ использует** `embedding_service.provider`, чтобы избежать попыток подключения к OpenAI (которая недоступна в России).

---

## 🚀 ЭТАП 2: ЗАПУСК КЛАССИФИКАЦИИ

### 2.1 API Endpoint

**Файл:** `pro_mode/api.py` → endpoint `/api/classify/run` (POST)

**Параметры запроса:**
- `limit`: количество сообщений для обработки (по умолчанию: 1000)
- `threshold`: порог уверенности (по умолчанию: 0.7, из UI может приходить 0.5)
- `topic_ids`: список ID тем (опционально, если не указан - используются все)
- `channel_ids`: список ID каналов для фильтрации (опционально)

### 2.2 Метод `classify_recent_messages`

**Файл:** `pro_mode/classification_service.py:202-298`

**Пошаговый процесс:**

1. **Установка порога уверенности:**
   ```python
   if threshold is not None:
       old_threshold = self.confidence_threshold
       self.confidence_threshold = threshold  # Временно меняем порог
   ```

2. **Построение SQL-запроса:**
   - Базовый запрос: `SELECT id, text_content FROM messages WHERE text_content IS NOT NULL AND length(text_content) > 0`
   - Если указаны `channel_ids`: добавляется `AND channel_id = ANY($1)`
   - Добавляется сортировка: `ORDER BY published_at DESC LIMIT $N`

3. **Загрузка тем:**
   - Если указаны `topic_ids`: вызывается `_get_topics_by_ids(topic_ids)`
   - Иначе: вызывается `_get_all_topics()`
   - Темы загружаются из таблицы `topics` со всеми полями: `id, name, description, synonyms`

4. **Итерация по сообщениям:**
   Для каждого сообщения вызывается `_classify_message_with_topics()`

---

## 🔍 ЭТАП 3: КЛАССИФИКАЦИЯ ОДНОГО СООБЩЕНИЯ

### 3.1 Метод `_classify_message_with_topics`

**Файл:** `pro_mode/classification_service.py:330-427`

### Шаг 1: Фильтрация неинформативных сообщений

**Файл:** `pro_mode/classification_service.py:334-343`

```python
text_clean = text.strip()
if not text_clean or len(text_clean) < 10:
    return []  # Пропускаем короткие сообщения

if text_clean.startswith('@') and len(text_clean.split()) <= 1:
    return []  # Пропускаем служебные сообщения (например, "@meduza_io")
```

### Шаг 2: Получение эмбеддинга сообщения

**Файл:** `pro_mode/classification_service.py:345-353`

```python
provider = self.classification_provider  # Yandex или Local
message_embedding = await provider.get_embedding(text_clean)
```

**Как работает получение эмбеддинга:**

#### A) Yandex Cloud AI Provider:

**Файл:** `pro_mode/yandex_embedding_provider.py:50-119`

1. **Rate Limiting:**
   - Перед каждым запросом вызывается `_wait_for_rate_limit()`
   - Система ограничивает до 9 запросов в секунду (запас от лимита 10)
   - Используется `deque` для хранения временных меток запросов

2. **HTTP Запрос:**
   ```
   POST https://llm.api.cloud.yandex.net/foundationModels/v1/textEmbedding
   
   Headers:
   - Authorization: Api-Key {api_key}
   - x-folder-id: {folder_id}
   - Content-Type: application/json
   
   Body:
   {
     "modelUri": "emb://{folder_id}/{model_name}",
     "text": "{текст сообщения}"
   }
   ```

3. **Обработка ответа:**
   - При успехе (200): извлекается `embedding` из JSON ответа
   - Размерность: **256** (для модели `text-search-doc`)
   - При ошибке 429 (rate limit): ожидание 2 секунды + очистка истории запросов

#### B) Local Embedding Provider:

**Файл:** `pro_mode/embedding_service.py:31-103`

1. **Загрузка модели:**
   - Модель: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
   - Загружается при первом обращении через `_get_model()`
   - Используется `threading.Lock` для потокобезопасности

2. **Генерация эмбеддинга:**
   ```python
   # Выполняется в отдельном потоке (ThreadPoolExecutor)
   embedding = model.encode([text])[0].tolist()
   ```
   - Размерность: **384** (для этой модели)
   - Блокировка модели на время выполнения для избежания конфликтов

### Шаг 3: Итерация по темам и вычисление схожести

**Файл:** `pro_mode/classification_service.py:357-395`

Для каждой темы происходит:

#### 3.1 Формирование текста темы

**Файл:** `pro_mode/classification_service.py:358-376`

**Процесс:**

1. **Извлечение данных темы:**
   ```python
   topic_name = topic['name']          # Например: "⚽ Спорт"
   topic_description = topic.get('description', '')  # "Спортивные новости, соревнования, достижения"
   topic_synonyms = ' '.join(topic['synonyms'] or [])  # Синонимы через пробел
   ```

2. **Очистка эмодзи из названия:**
   ```python
   emoji_clean = topic_name.replace('⚽', 'Спорт ')
                        .replace('📰', 'Новости ')
                        .replace('💰', 'Финансы ')
                        # ... и т.д. для всех эмодзи
   ```
   **Цель:** Эмодзи заменяются на слова для лучшего понимания модели эмбеддингов

3. **Формирование структурированного текста:**
   ```python
   topic_parts = []
   if emoji_clean:
       topic_parts.append(f"Тема: {emoji_clean}")
   if topic_description:
       topic_parts.append(f"Описание: {topic_description}")
   if topic_synonyms:
       topic_parts.append(f"Синонимы: {topic_synonyms}")
   
   topic_text = ". ".join(topic_parts)
   ```

   **Пример результата:**
   ```
   "Тема: Спорт. Описание: Спортивные новости, соревнования, достижения. Синонимы: футбол хоккей олимпиада"
   ```

   **Важность структуры:**
   - Формат "Тема: ... Описание: ... Синонимы: ..." помогает модели лучше понять контекст
   - Описание расширяет семантическое пространство темы
   - Синонимы добавляют альтернативные формулировки

4. **Получение эмбеддинга темы:**
   ```python
   topic_embedding = await provider.get_embedding(topic_text)
   ```
   Тот же провайдер, что и для сообщения (Yandex или Local)

#### 3.2 Вычисление косинусного сходства

**Файл:** `pro_mode/classification_service.py:381`

```python
similarity = self._cosine_similarity(message_embedding, topic_embedding)
```

**Метод `_cosine_similarity`:**

**Файл:** `pro_mode/classification_service.py:144-158`

```python
import numpy as np

vec1_np = np.array(vec1)  # Эмбеддинг сообщения
vec2_np = np.array(vec2)  # Эмбеддинг темы

dot_product = np.dot(vec1_np, vec2_np)  # Скалярное произведение
norm1 = np.linalg.norm(vec1_np)         # Норма вектора сообщения
norm2 = np.linalg.norm(vec2_np)         # Норма вектора темы

similarity = dot_product / (norm1 * norm2)  # Косинус угла между векторами
```

**Математика:**
- Косинусное сходство = `cos(θ)`, где θ - угол между векторами
- Диапазон значений: **[-1, 1]**, но для нормализованных эмбеддингов обычно **[0, 1]**
- **1.0** = векторы полностью идентичны (направление одинаковое)
- **0.0** = векторы ортогональны (не связаны)
- **-1.0** = векторы противоположны (редко для нормализованных)

**Где выполняются вычисления:**
- На стороне **сервера** (backend Python)
- Используется библиотека **NumPy** для векторных операций
- Выполняется **синхронно** в асинхронном контексте (NumPy операции быстрые)

#### 3.3 Применение порога уверенности

**Файл:** `pro_mode/classification_service.py:383-395`

```python
# Дополнительная проверка для низких порогов
min_acceptable_score = self.confidence_threshold
if self.confidence_threshold <= 0.55:
    min_acceptable_score = self.confidence_threshold + 0.05  # Добавляем 0.05 для уверенности

if similarity >= min_acceptable_score:
    classifications.append({
        'topic_id': topic['id'],
        'topic_name': topic['name'],
        'score': similarity,
        'method': 'embedding_similarity'
    })
```

**Логика:**
- Если порог ≤ 0.55: фактический минимальный score = порог + 0.05
- Например, при пороге 0.5 принимаются только классификации с score ≥ 0.55
- **Цель:** Фильтрация нерелевантных классификаций с очень низкой уверенностью

### Шаг 4: Выбор лучшей классификации (Top-1)

**Файл:** `pro_mode/classification_service.py:397-414`

Если найдено несколько тем, выбирается лучшая:

```python
if len(classifications) > 1:
    classifications.sort(key=lambda x: x['score'], reverse=True)  # Сортировка по убыванию score
    best_classification = classifications[0]
    second_best = classifications[1]
    
    score_gap = best_classification['score'] - second_best['score']  # Разница между лучшей и второй
    
    if score_gap > 0.03 or best_classification['score'] > 0.70:
        # Выбираем лучшую, если она значительно лучше или score очень высокий
        classifications = [best_classification]
    elif best_classification['score'] < 0.60:
        # Отклоняем все, если score слишком низкий и разница маленькая
        classifications = []
```

**Логика выбора:**
1. **Если разница > 0.03** между лучшей и второй темой → выбираем лучшую
2. **Если лучший score > 0.70** → выбираем лучшую (высокая уверенность)
3. **Если лучший score < 0.60 И разница маленькая** → отклоняем все (неоднозначная классификация)

### Шаг 5: Сохранение результатов

**Файл:** `pro_mode/classification_service.py:416-421`

```python
if classifications:
    await self._save_classifications(message_id, classifications)
```

**Метод `_save_classifications`:**

**Файл:** `pro_mode/classification_service.py:160-200`

```python
INSERT INTO message_topics (message_id, topic_id, score, method)
VALUES ($1, $2, $3, $4)
ON CONFLICT (message_id, topic_id) DO UPDATE SET
    score = EXCLUDED.score,
    method = EXCLUDED.method,
    created_at = NOW()
```

**Что сохраняется:**
- `message_id`: ID сообщения
- `topic_id`: ID темы
- `score`: Значение косинусного сходства (например, 0.73)
- `method`: Всегда `'embedding_similarity'`
- `created_at`: Текущая дата/время

---

## 🔬 ТЕХНИЧЕСКИЕ ДЕТАЛИ

### Размерности эмбеддингов

| Провайдер | Модель | Размерность |
|-----------|--------|-------------|
| **Yandex Cloud AI** | `text-search-doc` | **256** |
| **Local (sentence-transformers)** | `paraphrase-multilingual-MiniLM-L12-v2` | **384** |

**Важно:** Размерности разные, но косинусное сходство работает корректно, так как векторы нормализованы.

### Влияние описания и синонимов на точность

**Как работает:**

1. **Только название темы:**
   - Эмбеддинг: `"Спорт"`
   - **Проблема:** Слишком узкий контекст, модель может не понять все аспекты темы

2. **Название + описание:**
   - Эмбеддинг: `"Тема: Спорт. Описание: Спортивные новости, соревнования, достижения"`
   - **Улучшение:** Описание расширяет семантическое пространство
   - Модель лучше понимает, что относится к спорту (новости, соревнования, достижения)

3. **Название + описание + синонимы:**
   - Эмбеддинг: `"Тема: Спорт. Описание: ... Синонимы: футбол хоккей олимпиада"`
   - **Улучшение:** Синонимы добавляют конкретные примеры
   - Модель получает больше ключевых слов для сопоставления

**Эмпирический эффект:**
- **Без описания:** Score часто ниже на 0.05-0.10
- **С описанием:** Score повышается, классификация становится более релевантной
- **С синонимами:** Дополнительный прирост на 0.02-0.05 для сообщений, содержащих слова из синонимов

### Проблема замены эмодзи

**Почему важно:**
- Эмодзи (⚽, 📰, 💰) могут плохо обрабатываться моделями эмбеддингов
- Замена на слова ("Спорт", "Новости", "Финансы") улучшает понимание модели
- Структурированный формат ("Тема: ...") помогает модели выделить ключевую информацию

---

## 📊 ПРОИЗВОДИТЕЛЬНОСТЬ

### Yandex Cloud AI
- **Rate Limit:** 9 запросов/секунду (с запасом от лимита 10)
- **Латентность:** ~100-200ms на запрос (зависит от сети)
- **Стоимость:** Платно, но высокая точность для русского языка

### Local Model
- **Rate Limit:** Не ограничен (локальная модель)
- **Латентность:** ~10-50ms на запрос (зависит от CPU/GPU)
- **Стоимость:** Бесплатно, но может быть менее точной для специфических тем

### Оптимизации
1. **Batch processing:** Сообщения обрабатываются последовательно (не параллельно)
2. **Кэширование эмбеддингов тем:** Нет (эмбеддинги тем пересчитываются для каждого сообщения)
3. **Rate limiting для Yandex:** Автоматическое ограничение запросов

---

## 🎯 ВЫВОДЫ

1. **Процесс:** Асинхронный, последовательный (по одному сообщению)
2. **Вычисления:** На стороне сервера, используя NumPy
3. **Точность:** Зависит от качества описаний тем и синонимов
4. **Масштабируемость:** Ограничена rate limit Yandex (9 req/s) или производительностью CPU для локальной модели

---

## 🔧 РЕКОМЕНДАЦИИ ПО УЛУЧШЕНИЮ

1. **Кэширование эмбеддингов тем:** Эмбеддинги тем не меняются, можно кэшировать
2. **Batch-обработка для Yandex:** API может поддерживать batch-запросы
3. **Параллельная обработка сообщений:** Для локальной модели можно распараллелить
4. **Улучшение описаний тем:** Более детальные описания повысят точность

