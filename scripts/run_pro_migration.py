#!/usr/bin/env python3
"""
Скрипт для запуска миграций Pro-режима
"""

import asyncio
import sys
import os

# Добавляем путь к проекту
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from migrations.001_pro_mode_tables import create_pro_mode_tables

async def main():
    """Запуск миграции"""
    print("🚀 Запуск миграции Pro-режима...")
    print("=" * 50)
    
    try:
        await create_pro_mode_tables()
        print("=" * 50)
        print("✅ Миграция Pro-режима завершена успешно!")
        print("\n📋 Созданные таблицы:")
        print("  • topics - темы и категории")
        print("  • embeddings - эмбеддинги сообщений")
        print("  • message_topics - связь сообщений с темами")
        print("  • dedup_clusters - кластеры дедупликации")
        print("  • cluster_messages - связь сообщений с кластерами")
        print("  • saved_searches - сохранённые поисковые запросы")
        print("  • trends - тренды и метрики")
        print("  • user_preferences - предпочтения пользователей")
        print("  • topic_connections - связи между темами")
        print("\n🎯 Pro-режим готов к использованию!")
        
    except Exception as e:
        print(f"❌ Ошибка миграции: {e}")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
