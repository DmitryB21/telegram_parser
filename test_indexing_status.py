#!/usr/bin/env python3
"""
Тест исправления статуса индексации
"""
import requests
import time
import json

def test_indexing_status():
    print("🧪 Тестируем исправленную индексацию...")
    
    # Запускаем индексацию
    settings = {
        "batch_size": 5,
        "limit": 3,
        "threads": 1,
        "model": "sberbank-ai/sbert_large_nlu_ru",
        "min_text_length": 10,
        "days_back": 0,
        "skip_existing": True
    }
    
    print(f"📊 Настройки: {settings}")
    
    # Запускаем задачу
    response = requests.post('http://127.0.0.1:5000/pro/api/index/run', json=settings)
    
    if response.status_code == 200:
        data = response.json()
        task_id = data.get('task_id')
        print(f"✅ Задача запущена: {task_id}")
        
        # Мониторим статус
        for i in range(20):  # Максимум 20 секунд
            time.sleep(1)
            
            status_response = requests.get(f'http://127.0.0.1:5000/pro/api/index/status?task_id={task_id}')
            
            if status_response.status_code == 200:
                status_data = status_response.json()
                print(f"📊 Статус ({i+1}s): {status_data.get('status', 'unknown')}")
                
                if status_data.get('completed'):
                    print("🎉 Индексация завершена!")
                    print(f"📊 Результат: {status_data.get('result', {})}")
                    return True
            else:
                print(f"❌ Ошибка получения статуса: {status_response.status_code}")
        
        print("⏰ Таймаут ожидания")
        return False
    else:
        print(f"❌ Ошибка запуска: {response.status_code} - {response.text}")
        return False

if __name__ == "__main__":
    test_indexing_status()
