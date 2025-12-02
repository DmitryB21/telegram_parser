# 🐳 Быстрый старт с Docker

Краткая инструкция по запуску приложения с Docker.

## Быстрая установка

1. **Клонируйте проект:**
```bash
git clone https://github.com/your-username/telegram_parser.git
cd telegram_parser
```

2. **Создайте `.env` файл:**
```bash
cp .env.example .env
nano .env  # Заполните все необходимые переменные
```

3. **Создайте Telegram сессию локально:**
```bash
python setup_main_session.py
# Скопируйте telegram_parser.session на сервер
```

4. **Запустите приложение:**
```bash
docker-compose up -d
```

5. **Инициализируйте базу данных:**
```bash
docker-compose exec web python init_db.py
```

6. **Откройте в браузере:**
```
http://your-server-ip:5000
```

## Основные команды

```bash
# Запуск
docker-compose up -d

# Остановка
docker-compose down

# Просмотр логов
docker-compose logs -f

# Перезапуск сервиса
docker-compose restart web

# Выполнение команды в контейнере
docker-compose exec web python <script.py>
```

## Структура сервисов

- **web** - Flask веб-приложение (порт 5000)
- **worker** - Huey worker для фоновых задач
- **postgres** - PostgreSQL база данных (порт 5432)
- **redis** - Redis для очередей (порт 6379)
- **qdrant** - Qdrant векторная БД (порт 6333)

## Подробная документация

См. [DEPLOYMENT.md](DEPLOYMENT.md) для полной инструкции по развертыванию.

