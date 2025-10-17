# huey_config.py
import os
import configparser
from huey import RedisHuey
from .config_utils import get_config 

config = get_config()

# Получаем конфигурацию для подключения к Redis
config = get_config()
REDIS_HOST = config['redis']['host']
REDIS_PORT = int(config['redis']['port'])

# Создаем экземпляр Huey с подключением к Redis
huey = RedisHuey('telegram-parser', 
                host=REDIS_HOST, 
                port=REDIS_PORT,
                immediate=False, 
                utc=True)

print(f"Huey initialized with Redis at {REDIS_HOST}:{REDIS_PORT}")