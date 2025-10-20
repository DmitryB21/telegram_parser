# app.py
import os
import sys
import asyncio
import csv
import uuid
import json
from datetime import datetime
from dotenv import load_dotenv
load_dotenv()

from flask import Flask, request, jsonify, render_template, send_from_directory
from redis import Redis
from functools import wraps
from .config_utils import get_config

# Импорт задач - убираем импорт TASK_STATUS, так как теперь используем Redis
from .tasks import (
    orchestrate_parsing_from_file, 
    orchestrate_adhoc_parsing
)
from .parser_app.telegram_client_manager import TelegramClientManager
from .parser_app.channel_searcher import ChannelSearcher

# Импорт Pro-режима
from .pro_mode.api import pro_bp


app = Flask(__name__)

# Регистрация Blueprint для Pro-режима
app.register_blueprint(pro_bp)

config = get_config()
REDIS_HOST = config['redis']['host']
REDIS_PORT = int(config['redis']['port'])
REDIS_DB = int(config['redis'].get('db', 0))
API_ID = int(config['telegram']['api_id']) if config['telegram']['api_id'] else 0
API_HASH = config['telegram']['api_hash']
PHONE_NUMBER = config['telegram'].get('phone_number', '') 
CHANNELS_SOURCES_DIR = config['application']['channel_source_directory']

if not os.path.isabs(CHANNELS_SOURCES_DIR):
    CHANNELS_SOURCES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), CHANNELS_SOURCES_DIR)

# --- Redis подключение ---
redis_conn = Redis(
    host=REDIS_HOST, 
    port=REDIS_PORT, 
    db=REDIS_DB,
    decode_responses=True
)

# Глобальные переменные для хранения клиент-менеджера и поисковика
client_manager = None
channel_searcher = None

# Функция для получения клиент-менеджера (создает новый, если текущий не работает)
async def get_client_manager():
    global client_manager, channel_searcher
    
    # Если клиент-менеджер не существует, создаем новый
    if client_manager is None:
        client_manager = TelegramClientManager(api_id=API_ID, api_hash=API_HASH)
        channel_searcher = ChannelSearcher(client_manager)
        return client_manager
    
    # Проверяем, работает ли текущий клиент
    try:
        # Пробуем получить клиент и проверить соединение
        client = await client_manager.get_client()
        if await client_manager.test_connection():
            return client_manager
        else:
            # Если соединение не работает, пересоздаем клиент
            try:
                await client_manager.stop()
            except:
                pass  # Игнорируем ошибки при остановке
            
            client_manager = TelegramClientManager(api_id=API_ID, api_hash=API_HASH)
            channel_searcher = ChannelSearcher(client_manager)
            return client_manager
    except Exception as e:
        print(f"Ошибка при проверке клиента: {e}")
        # Если произошла ошибка, пересоздаем клиент
        try:
            if client_manager:
                await client_manager.stop()
        except:
            pass  # Игнорируем ошибки при остановке
        
        client_manager = TelegramClientManager(api_id=API_ID, api_hash=API_HASH)
        channel_searcher = ChannelSearcher(client_manager)
        return client_manager

# Flask декоратор для асинхронных функций
def async_action(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(f(*args, **kwargs))
        finally:
            loop.close()
    return wrapped

# --- Главная страница ---
@app.route('/')
def index():
    return render_template('index.html')

# --- API эндпоинты ---

@app.route('/api/v1/sources/files', methods=['GET'])
def list_source_files():
    """Получение списка CSV файлов с каналами"""
    try:
        if not os.path.isdir(CHANNELS_SOURCES_DIR):
            os.makedirs(CHANNELS_SOURCES_DIR, exist_ok=True)
            print(f"Создана директория: {CHANNELS_SOURCES_DIR}")
            return jsonify({'files': []})

        print(f"Поиск файлов в: {CHANNELS_SOURCES_DIR}")
        files = [f for f in os.listdir(CHANNELS_SOURCES_DIR) if f.endswith(('.csv', '.json'))]
        print(f"Найдено {len(files)} файлов")
        
        if not files:
            all_files = os.listdir(CHANNELS_SOURCES_DIR)
            print(f"Все файлы в директории: {all_files}")
            
        return jsonify({'files': files})
        
    except Exception as e:
        error_message = f"Ошибка получения списка файлов: {str(e)}"
        print(error_message)
        return jsonify({'error': error_message}), 500

@app.route('/api/v1/sources/file-info', methods=['GET'])
def get_file_info():
    """Получение информации о файле с каналами"""
    filename = request.args.get('file')
    
    if not filename:
        return jsonify({'error': 'Параметр file обязателен'}), 400
    
    if os.path.basename(filename) != filename:
        return jsonify({'error': 'Недопустимое имя файла'}), 400
    
    filepath = os.path.join(CHANNELS_SOURCES_DIR, filename)
    
    if not os.path.exists(filepath):
        return jsonify({'error': f'Файл не найден: {filename}'}), 404
    
    try:
        # Подсчет каналов в CSV
        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            next(reader, None)  # Пропускаем заголовок
            channel_count = sum(1 for _ in reader)
        
        return jsonify({
            'filename': filename,
            'channel_count': channel_count,
            'filepath': filepath
        })
    except Exception as e:
        error_message = f"Ошибка чтения файла {filename}: {str(e)}"
        print(error_message)
        return jsonify({'error': error_message}), 500

@app.route('/api/v1/parse/from-file', methods=['POST'])
def parse_from_file():
    """Запуск парсинга из файла"""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'Тело запроса должно быть в формате JSON'}), 400
    
    source_file = data.get('source_file')
    limit = data.get('limit_per_channel')
    channel_limit = data.get('channel_limit')
    
    if not source_file:
        return jsonify({'error': 'Параметр source_file обязателен'}), 400
    
    if os.path.basename(source_file) != source_file:
        return jsonify({'error': 'Недопустимое имя файла'}), 400
    
    full_path = os.path.join(CHANNELS_SOURCES_DIR, source_file)
    print(f"Полный путь: {full_path}")
    
    if not os.path.exists(full_path):
        return jsonify({'error': f'Файл не найден: {source_file}'}), 404
    
    # Создание уникального ID задачи Huey
    task_id = str(uuid.uuid4())
    
    # Пишем первоначальный статус в Redis, чтобы избежать 404 при раннем опросе
    try:
        redis_conn.hset(f"task_status:{task_id}", mapping={
            'status': 'queued',
            'progress': '{}',
            'error': '',
            'start_time': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat()
        })
    except Exception:
        pass

    # Запуск задачи
    orchestrate_parsing_from_file(full_path, limit_per_channel=limit, channel_limit=channel_limit, task_id=task_id)
    
    return jsonify({
        'message': 'Парсинг из файла запущен.',
        'task_id': task_id
    }), 202

@app.route('/api/v1/parse/from-search', methods=['POST'])
def parse_from_search():
    """Запуск ad-hoc парсинга из результатов поиска"""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'Тело запроса должно быть в формате JSON'}), 400
    
    channels = data.get('channels')
    limit = data.get('limit_per_channel')
    
    if not channels or not isinstance(channels, list):
        return jsonify({'error': 'Параметр channels должен быть непустым списком'}), 400
    
    # Создание уникального ID задачи Huey
    task_id = str(uuid.uuid4())
    
    # Пишем первоначальный статус в Redis, чтобы избежать 404 при раннем опросе
    try:
        redis_conn.hset(f"task_status:{task_id}", mapping={
            'status': 'queued',
            'progress': '{}',
            'error': '',
            'start_time': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat()
        })
    except Exception:
        pass

    # Запуск задачи
    orchestrate_adhoc_parsing(channels, limit, task_id=task_id)
    
    return jsonify({
        'message': 'Ad-hoc парсинг запущен.',
        'task_id': task_id
    }), 202

@app.route('/api/v1/search/channels', methods=['GET'])
@async_action
async def search_channels_api():
    """Поиск каналов по ключевому слову"""
    query = request.args.get('q')
    
    if not query:
        return jsonify({'error': 'Параметр запроса q обязателен.'}), 400
    
    try:
        # Создаем новый клиент-менеджер для каждого запроса поиска
        search_client = TelegramClientManager(api_id=API_ID, api_hash=API_HASH)
        
        # Создаем поисковик
        searcher = ChannelSearcher(search_client)
        
        # Выполняем поиск
        print(f"🔍 Начинаем поиск каналов по запросу: {query}")
        results = await searcher.search(query)
        print(f"✅ Поиск завершен, найдено {len(results)} каналов")
        
        # Закрываем клиент после использования
        await search_client.stop()
        
        return jsonify({'results': results})
    except Exception as e:
        error_msg = f"Ошибка при поиске каналов: {str(e)}"
        print(error_msg)
        
        # Пытаемся закрыть клиент в случае ошибки
        try:
            if 'search_client' in locals() and search_client:
                await search_client.stop()
        except:
            pass
            
        return jsonify({'error': error_msg, 'results': []}), 500

@app.route('/api/v1/tasks/status/<task_id>', methods=['GET'])
def get_task_status_api(task_id):
    """Получение статуса задачи из Redis"""
    key = f"task_status:{task_id}"
    status_data_raw = redis_conn.hgetall(key)
    
    if not status_data_raw:
        return jsonify({'error': 'Task not found'}), 404
    
    # Обработка данных из Redis
    status_data = {
        'status': status_data_raw.get('status', 'unknown'),
        'progress': json.loads(status_data_raw.get('progress', '{}')),
        'error': status_data_raw.get('error'),
        'updated_at': status_data_raw.get('updated_at'),
        'start_time': status_data_raw.get('start_time')
    }
    
    # Форматирование данных для фронтенда
    formatted_status = {
        'task_id': task_id,
        'status': status_data['status'],
        'progress': status_data['progress'],
        'error': status_data['error'],
        'updated_at': status_data['updated_at'],
        'start_time': status_data['start_time'],
        'duration': None
    }
    
    # Вычисление длительности
    if status_data['start_time'] and status_data['updated_at']:
        try:
            start = datetime.fromisoformat(status_data['start_time'])
            updated = datetime.fromisoformat(status_data['updated_at'])
            duration = (updated - start).total_seconds()
            formatted_status['duration'] = duration
        except (ValueError, TypeError):
            # В случае ошибки парсинга дат
            formatted_status['duration'] = None
    
    return jsonify(formatted_status)

@app.route('/api/v1/tasks/list', methods=['GET'])
def list_tasks():
    """Получение списка всех задач из Redis"""
    tasks_list = []
    
    # Получаем все ключи задач из Redis
    task_keys = redis_conn.keys("task_status:*")
    
    for key in task_keys:
        task_id = key.split(":", 1)[1]  # Извлекаем ID задачи из ключа
        status_data_raw = redis_conn.hgetall(key)
        
        if not status_data_raw:
            continue
            
        # Обработка данных из Redis
        try:
            progress = json.loads(status_data_raw.get('progress', '{}'))
        except json.JSONDecodeError:
            progress = {}
            
        task_info = {
            'task_id': task_id,
            'status': status_data_raw.get('status', 'unknown'),
            'updated_at': status_data_raw.get('updated_at'),
            'start_time': status_data_raw.get('start_time'),
            'progress': progress,
            'error': status_data_raw.get('error')
        }
        
        # Добавление информации о длительности
        if status_data_raw.get('start_time') and status_data_raw.get('updated_at'):
            try:
                start = datetime.fromisoformat(status_data_raw['start_time'])
                updated = datetime.fromisoformat(status_data_raw['updated_at'])
                duration = (updated - start).total_seconds()
                task_info['duration'] = duration
            except (ValueError, TypeError):
                # В случае ошибки парсинга дат
                task_info['duration'] = None
        
        tasks_list.append(task_info)
    
    # Сортировка по времени начала (последние первые)
    tasks_list.sort(key=lambda x: x.get('start_time', ''), reverse=True)
    
    return jsonify({'tasks': tasks_list})

@app.route('/api/v1/logs/progress', methods=['GET'])
def get_progress_logs():
    """Получение логов прогресса"""
    try:
        limit = int(request.args.get('limit', 100))
        task_id = request.args.get('task_id')
        
        logs = []
        
        if os.path.exists('parser_progress.log'):
            with open('parser_progress.log', 'r', encoding='utf-8') as f:
                lines = f.readlines()
                
            # Берем последние строки
            recent_lines = lines[-limit:] if len(lines) > limit else lines
            
            for line in recent_lines:
                if 'PROGRESS' in line and line.strip():
                    try:
                        # Извлекаем JSON часть
                        json_start = line.find('{')
                        if json_start != -1:
                            json_data = json.loads(line[json_start:])
                            
                            # Фильтрация по task_id если указан
                            if task_id and json_data.get('task_id') != task_id:
                                continue
                                
                            logs.append(json_data)
                    except json.JSONDecodeError:
                        continue
        
        return jsonify({'logs': logs})
        
    except Exception as e:
        return jsonify({'error': f'Ошибка получения логов: {str(e)}'}), 500

@app.route('/static/<path:path>')
def send_static(path):
    return send_from_directory('static', path)

@app.route('/api/v1/system/info', methods=['GET'])
def system_info():
    """Системная информация"""
    # Получаем количество активных задач из Redis
    task_keys = redis_conn.keys("task_status:*")
    active_tasks_count = len(task_keys)
    
    # Проверка подключения к Redis
    redis_connected = False
    try:
        redis_connected = redis_conn.ping()
    except:
        pass
    
    # Проверка статуса Telegram клиента
    telegram_client_status = "not_initialized"
    if client_manager is not None:
        telegram_client_status = "initialized"
    
    return jsonify({
        'app_directory': os.path.abspath(os.path.dirname(__file__)),
        'sources_directory': CHANNELS_SOURCES_DIR,
        'sources_directory_exists': os.path.isdir(CHANNELS_SOURCES_DIR),
        'sources_files': os.listdir(CHANNELS_SOURCES_DIR) if os.path.isdir(CHANNELS_SOURCES_DIR) else [],
        'active_tasks': active_tasks_count,
        'redis_connected': redis_connected,
        'telegram_client': telegram_client_status
    })

@app.route('/api/v1/system/reinit-client', methods=['POST'])
@async_action
async def reinitialize_client():
    """Ручная реинициализация Telegram клиента"""
    global client_manager, channel_searcher
    
    try:
        # Останавливаем текущий клиент, если он существует
        if client_manager:
            try:
                await client_manager.stop()
                print("🔌 Текущий Telegram клиент остановлен")
            except Exception as e:
                print(f"⚠️ Ошибка при остановке клиента: {e}")
        
        # Создаем новый клиент
        client_manager = TelegramClientManager(api_id=API_ID, api_hash=API_HASH)
        channel_searcher = ChannelSearcher(client_manager)
        
        # Проверяем соединение
        await client_manager.get_client()
        if await client_manager.test_connection():
            print("✅ Telegram клиент успешно реинициализирован")
            return jsonify({'status': 'success', 'message': 'Клиент успешно реинициализирован'})
        else:
            print("⚠️ Telegram клиент инициализирован, но соединение не установлено")
            return jsonify({'status': 'warning', 'message': 'Клиент инициализирован, но соединение не установлено'}), 400
    except Exception as e:
        error_msg = f"Ошибка реинициализации Telegram клиента: {e}"
        print(f"❌ {error_msg}")
        return jsonify({'status': 'error', 'message': error_msg}), 500

if __name__ == '__main__':
    print(f"Текущая директория: {os.getcwd()}")
    print(f"Директория скрипта: {os.path.dirname(os.path.abspath(__file__))}")
    print(f"Директория каналов: {CHANNELS_SOURCES_DIR}")
    
    if not os.path.isdir(CHANNELS_SOURCES_DIR):
        os.makedirs(CHANNELS_SOURCES_DIR, exist_ok=True)
        print(f"Создана директория: {CHANNELS_SOURCES_DIR}")
    else:
        print(f"Директория существует: {CHANNELS_SOURCES_DIR}")
    
    app.run(debug=True, host='0.0.0.0')