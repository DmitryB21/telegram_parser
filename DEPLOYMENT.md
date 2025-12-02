# Развертывание приложения на внешнем сервере с Docker

Пошаговая инструкция по развертыванию Telegram Parser на внешнем сервере с использованием Docker.

## 📋 Предварительные требования

1. **Сервер с Docker и Docker Compose:**
   - Ubuntu 20.04+ / Debian 11+ / CentOS 8+
   - Docker 20.10+
   - Docker Compose 2.0+

2. **Минимальные системные требования:**
   - CPU: 4+ ядер
   - RAM: 8+ GB
   - Диск: 50+ GB (для моделей и данных)
   - Сеть: стабильное подключение к интернету

3. **Внешние сервисы:**
   - Telegram API credentials (API ID и API Hash)
   - OpenAI API key (для генерации заголовков)
   - Доменное имя (опционально, для HTTPS)

## 🚀 Шаг 1: Подготовка сервера

### 1.1 Установка Docker и Docker Compose

```bash
# Обновление пакетов
sudo apt-get update

# Установка Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Добавление пользователя в группу docker
sudo usermod -aG docker $USER

# Установка Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# Проверка установки
docker --version
docker-compose --version
```

### 1.2 Клонирование проекта

```bash
# Клонирование репозитория
git clone https://github.com/your-username/telegram_parser.git
cd telegram_parser

# Или загрузка проекта через scp/sftp
```

## 🔧 Шаг 2: Настройка переменных окружения

### 2.1 Создание файла .env

Создайте файл `.env` в корне проекта на основе `.env.example`:

```bash
cp .env.example .env
nano .env
```

### 2.2 Заполнение переменных окружения

**⚠️ ВАЖНО:** PostgreSQL, Redis и Qdrant развернуты на удаленном сервере `3.212.39.106`.

```env
# Telegram API credentials (ОБЯЗАТЕЛЬНО)
TELEGRAM_API_ID=your_telegram_api_id
TELEGRAM_API_HASH=your_telegram_api_hash
TELEGRAM_PHONE_NUMBER=+1234567890

# PostgreSQL (удаленный сервер)
POSTGRES_DSN=postgresql://indlab_user:indlab_pass@3.212.39.106:5432/indlab_db
POSTGRES_CUSTOMER_DSN=postgresql://indlab_user:indlab_pass@3.212.39.106:5432/telegram_data_customer

# Redis (удаленный сервер)
REDIS_HOST=3.212.39.106
REDIS_PORT=6379
REDIS_PASSWORD=indlab_redis_pass

# Qdrant (удаленный сервер)
QDRANT_HOST=3.212.39.106
QDRANT_PORT=6333

# OpenAI API (ОБЯЗАТЕЛЬНО для генерации заголовков)
OPENAI_API_KEY=sk-your-openai-api-key

# JWT и безопасность (ОБЯЗАТЕЛЬНО изменить!)
SECRET_KEY=your_very_strong_secret_key_min_32_chars_change_in_production
DEFAULT_ADMIN_PASSWORD=strong_admin_password_change_me
DEFAULT_ADMIN_EMAIL=admin@yourdomain.com
ACCESS_TOKEN_EXPIRE_MINUTES=60
```

**⚠️ ВАЖНО:** 
- Измените все пароли и секретные ключи!
- Используйте сильные пароли (минимум 32 символа для SECRET_KEY)
- Не коммитьте `.env` файл в Git!

## 📱 Шаг 3: Настройка Telegram сессии

### 3.1 Создание сессии локально (рекомендуется)

**На вашем локальном компьютере:**

```bash
# Активация виртуального окружения
python -m venv venv
source venv/bin/activate  # Linux/Mac
# или
venv\Scripts\activate  # Windows

# Установка зависимостей
pip install -r requirements.txt

# Создание Telegram сессии
python setup_main_session.py
```

После выполнения будет создан файл `telegram_parser.session`.

### 3.2 Копирование сессии на сервер

```bash
# С локального компьютера на сервер
scp telegram_parser.session user@your-server:/path/to/telegram_parser/
```

**⚠️ ВАЖНО:** Файл `telegram_parser.session` содержит ключи аутентификации. Храните его в безопасности!

## 🗄️ Шаг 4: Настройка конфигурации

### 4.1 Настройка config.ini для Docker

Приложение автоматически использует `config.ini.docker` при сборке Docker образа. Этот файл настроен для работы с Docker Compose и использует переменные окружения для хостов.

**Важно:** Если вы хотите использовать локальный `config.ini`, обновите его вручную:

```ini
[redis]
host = ENV:REDIS_HOST
port = ENV:REDIS_PORT

[qdrant]
host = ENV:QDRANT_HOST
port = ENV:QDRANT_PORT
```

Или скопируйте Docker конфигурацию:

```bash
cp config.ini.docker config.ini
```

**Примечание:** В Docker Compose имена сервисов (`redis`, `qdrant`, `postgres`) используются как хосты и автоматически передаются через переменные окружения.

## 🐳 Шаг 5: Запуск с Docker Compose

### 5.1 Базовый запуск (development)

```bash
# Сборка образов
docker-compose build

# Запуск всех сервисов
docker-compose up -d

# Просмотр логов
docker-compose logs -f

# Проверка статуса
docker-compose ps
```

### 5.2 Production запуск с Nginx

```bash
# Создание директории для SSL сертификатов
mkdir -p nginx/ssl

# Генерация самоподписанного сертификата (для тестирования)
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout nginx/ssl/key.pem \
  -out nginx/ssl/cert.pem

# Или использование Let's Encrypt (рекомендуется для production)
# Установите certbot и получите сертификаты

# Запуск с production конфигурацией
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

## 🔍 Шаг 6: Проверка работы

### 6.1 Проверка сервисов

```bash
# Проверка статуса всех контейнеров
docker-compose ps

# Проверка логов
docker-compose logs web
docker-compose logs worker
docker-compose logs postgres
docker-compose logs redis
docker-compose logs qdrant

# Проверка подключения к базе данных
docker-compose exec postgres psql -U telegram_user -d telegram_parser_db -c "SELECT 1;"

# Проверка Redis
docker-compose exec redis redis-cli ping

# Проверка Qdrant
curl http://localhost:6333/health
```

### 6.2 Инициализация базы данных

```bash
# Выполнение миграций
docker-compose exec web python init_db.py

# Создание дефолтного администратора (если нужно)
docker-compose exec web python scripts/create_user.py admin admin@example.com admin_password admin

# Выполнение миграций Pro-режима (если нужно)
docker-compose exec web python migrations/001_pro_mode_tables.py
docker-compose exec web python migrations/002_onboarding_and_prefs.py
docker-compose exec web python migrations/003_seed_topics.py
docker-compose exec web python migrations/004_auth_users.py
docker-compose exec web python migrations/005_add_collection_name_to_embeddings.py
docker-compose exec web python migrations/006_replace_topics_with_universal.py
```

### 6.3 Доступ к приложению

- **HTTP:** http://your-server-ip:5000
- **HTTPS (с nginx):** https://your-domain.com

## 🔒 Шаг 7: Настройка безопасности (Production)

### 7.1 Firewall

```bash
# Разрешение только необходимых портов
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 80/tcp    # HTTP
sudo ufw allow 443/tcp   # HTTPS
sudo ufw enable
```

### 7.2 SSL сертификаты (Let's Encrypt)

```bash
# Установка certbot
sudo apt-get install certbot

# Получение сертификата
sudo certbot certonly --standalone -d your-domain.com

# Копирование сертификатов в nginx/ssl
sudo cp /etc/letsencrypt/live/your-domain.com/fullchain.pem nginx/ssl/cert.pem
sudo cp /etc/letsencrypt/live/your-domain.com/privkey.pem nginx/ssl/key.pem
sudo chmod 644 nginx/ssl/cert.pem
sudo chmod 600 nginx/ssl/key.pem
```

### 7.3 Обновление nginx.conf

Обновите `nginx/nginx.conf` с правильным доменным именем:

```nginx
server {
    listen 443 ssl http2;
    server_name your-domain.com;  # Замените на ваш домен
    # ...
}
```

## 📊 Шаг 8: Мониторинг и обслуживание

### 8.1 Просмотр логов

```bash
# Все логи
docker-compose logs -f

# Логи конкретного сервиса
docker-compose logs -f web
docker-compose logs -f worker

# Последние 100 строк
docker-compose logs --tail=100 web
```

### 8.2 Обновление приложения

```bash
# Остановка контейнеров
docker-compose down

# Обновление кода (если используется Git)
git pull

# Пересборка образов
docker-compose build

# Запуск с обновленными образами
docker-compose up -d
```

### 8.3 Резервное копирование

```bash
# Резервное копирование PostgreSQL
docker-compose exec postgres pg_dump -U telegram_user telegram_parser_db > backup_$(date +%Y%m%d).sql

# Резервное копирование Qdrant
docker-compose exec qdrant tar -czf /tmp/qdrant_backup.tar.gz /qdrant/storage
docker-compose cp qdrant:/tmp/qdrant_backup.tar.gz ./qdrant_backup_$(date +%Y%m%d).tar.gz

# Резервное копирование сессии Telegram
cp telegram_parser.session telegram_parser.session.backup
```

### 8.4 Восстановление из резервной копии

```bash
# Восстановление PostgreSQL
docker-compose exec -T postgres psql -U telegram_user telegram_parser_db < backup_20231202.sql

# Восстановление Qdrant
docker-compose cp qdrant_backup_20231202.tar.gz qdrant:/tmp/
docker-compose exec qdrant tar -xzf /tmp/qdrant_backup_20231202.tar.gz -C /
```

## 🛠️ Шаг 9: Устранение неполадок

### 9.1 Проблемы с подключением

```bash
# Проверка сетевых подключений
docker-compose exec web ping postgres
docker-compose exec web ping redis
docker-compose exec web ping qdrant

# Проверка переменных окружения
docker-compose exec web env | grep POSTGRES
docker-compose exec web env | grep REDIS
```

### 9.2 Проблемы с моделями

Модели Hugging Face скачиваются автоматически при первом использовании. Они сохраняются в volume `models_cache`.

```bash
# Проверка размера кеша моделей
docker volume inspect telegram_parser_models_cache

# Очистка кеша (если нужно)
docker volume rm telegram_parser_models_cache
```

### 9.3 Проблемы с памятью

Если не хватает памяти для моделей:

```bash
# Увеличение swap (временное решение)
sudo fallocate -l 4G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
```

### 9.4 Перезапуск сервисов

```bash
# Перезапуск конкретного сервиса
docker-compose restart web
docker-compose restart worker

# Перезапуск всех сервисов
docker-compose restart
```

## 📝 Шаг 10: Дополнительные настройки

### 10.1 Настройка автоматического перезапуска

Docker Compose уже настроен на автоматический перезапуск (`restart: unless-stopped`). Для дополнительной надежности можно использовать systemd:

```bash
# Создание systemd service
sudo nano /etc/systemd/system/telegram-parser.service
```

```ini
[Unit]
Description=Telegram Parser Docker Compose
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/path/to/telegram_parser
ExecStart=/usr/local/bin/docker-compose up -d
ExecStop=/usr/local/bin/docker-compose down
TimeoutStartSec=0

[Install]
WantedBy=multi-user.target
```

```bash
# Активация сервиса
sudo systemctl enable telegram-parser
sudo systemctl start telegram-parser
```

### 10.2 Настройка мониторинга

Рекомендуется использовать мониторинг для отслеживания состояния приложения:

- **Prometheus + Grafana** для метрик
- **Sentry** для отслеживания ошибок
- **ELK Stack** для логов

## ✅ Чеклист развертывания

- [ ] Docker и Docker Compose установлены
- [ ] Проект склонирован на сервер
- [ ] Файл `.env` создан и заполнен
- [ ] Telegram сессия создана и скопирована на сервер
- [ ] `config.ini` обновлен для Docker
- [ ] Все сервисы запущены и работают
- [ ] База данных инициализирована
- [ ] Приложение доступно через браузер
- [ ] SSL сертификаты настроены (для production)
- [ ] Firewall настроен
- [ ] Резервное копирование настроено
- [ ] Мониторинг настроен (опционально)

## 📞 Поддержка

При возникновении проблем:

1. Проверьте логи: `docker-compose logs -f`
2. Проверьте статус контейнеров: `docker-compose ps`
3. Проверьте переменные окружения: `docker-compose exec web env`
4. Проверьте подключение к сервисам: `docker-compose exec web ping <service>`

## 🔗 Полезные ссылки

- [Docker Documentation](https://docs.docker.com/)
- [Docker Compose Documentation](https://docs.docker.com/compose/)
- [Qdrant Documentation](https://qdrant.tech/documentation/)
- [PostgreSQL Documentation](https://www.postgresql.org/docs/)

