#!/usr/bin/env python3
"""
Анализ альтернативных моделей для эмбеддингов
"""
import asyncio
import numpy as np
from datetime import datetime, timedelta
from config_utils import get_config
import asyncpg

# Список альтернативных моделей для тестирования
ALTERNATIVE_MODELS = [
    {
        'name': 'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',
        'description': 'Многоязычная модель, оптимизированная для парафразирования',
        'pros': ['Быстрая', 'Хорошо работает с русским', 'Меньше памяти'],
        'cons': ['Меньше размерность (384)', 'Может быть менее точной'],
        'size': '118MB'
    },
    {
        'name': 'sentence-transformers/distiluse-base-multilingual-cased',
        'description': 'Многоязычная модель Universal Sentence Encoder',
        'pros': ['Хорошо работает с многоязычными данными', 'Оптимизирована для семантического поиска'],
        'cons': ['512 размерность', 'Может быть избыточной'],
        'size': '135MB'
    },
    {
        'name': 'sentence-transformers/paraphrase-multilingual-mpnet-base-v2',
        'description': 'Многоязычная модель на основе MPNet',
        'pros': ['Высокое качество', 'Хорошо работает с русским', '768 размерность'],
        'cons': ['Больше памяти', 'Медленнее'],
        'size': '1.1GB'
    },
    {
        'name': 'cointegrated/rubert-tiny2',
        'description': 'Компактная русская модель BERT',
        'pros': ['Специально для русского', 'Быстрая', 'Мало памяти'],
        'cons': ['Только русский', 'Меньше размерность (312)'],
        'size': '28MB'
    },
    {
        'name': 'DeepPavlov/rubert-base-cased',
        'description': 'Русская модель BERT от DeepPavlov',
        'pros': ['Специально для русского', 'Высокое качество', '768 размерность'],
        'cons': ['Больше памяти', 'Медленнее'],
        'size': '700MB'
    },
    {
        'name': 'sentence-transformers/all-MiniLM-L6-v2',
        'description': 'Универсальная модель для английского',
        'pros': ['Очень быстрая', 'Мало памяти', 'Хорошо работает с короткими текстами'],
        'cons': ['Только английский', '384 размерность'],
        'size': '80MB'
    }
]

async def analyze_current_model_performance():
    """Анализ производительности текущей модели"""
    print("🔍 АНАЛИЗ ТЕКУЩЕЙ МОДЕЛИ sbert_large_nlu_ru")
    print("=" * 60)
    
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # Получаем статистику сообщений
        total_messages = await conn.fetchval("SELECT COUNT(*) FROM messages")
        messages_with_embeddings = await conn.fetchval("""
            SELECT COUNT(*) FROM messages m 
            JOIN embeddings e ON m.id = e.message_id 
            WHERE m.text_content IS NOT NULL AND LENGTH(m.text_content) > 10
        """)
        
        print(f"📊 Статистика данных:")
        print(f"Всего сообщений: {total_messages}")
        print(f"С эмбеддингами: {messages_with_embeddings}")
        print(f"Покрытие: {messages_with_embeddings/total_messages*100:.1f}%")
        
        # Анализ качества кластеризации
        cluster_stats = await conn.fetch("""
            SELECT 
                COUNT(*) as total_clusters,
                COUNT(CASE WHEN message_count > 1 THEN 1 END) as multi_clusters,
                COUNT(CASE WHEN message_count = 1 THEN 1 END) as single_clusters,
                AVG(message_count) as avg_size
            FROM (
                SELECT cluster_id, COUNT(*) as message_count
                FROM cluster_messages
                GROUP BY cluster_id
            ) cluster_sizes
        """)
        
        if cluster_stats:
            stats = cluster_stats[0]
            print(f"\n📈 Качество кластеризации:")
            print(f"Всего кластеров: {stats['total_clusters']}")
            print(f"Многоэлементных: {stats['multi_clusters']}")
            print(f"Одиночных: {stats['single_clusters']}")
            print(f"Средний размер: {stats['avg_size']:.1f}")
            
            if stats['multi_clusters'] == 0:
                print("❌ ПРОБЛЕМА: Нет многоэлементных кластеров!")
            elif stats['multi_clusters'] < stats['total_clusters'] * 0.3:
                print("⚠️  ПРОБЛЕМА: Слишком мало многоэлементных кластеров!")
            else:
                print("✅ Качество кластеризации приемлемое")
        
    except Exception as e:
        print(f"❌ Ошибка анализа: {e}")
    finally:
        await conn.close()

def print_model_recommendations():
    """Рекомендации по выбору модели"""
    print("\n🎯 РЕКОМЕНДАЦИИ ПО ВЫБОРУ МОДЕЛИ")
    print("=" * 60)
    
    print("🥇 ТОП-3 РЕКОМЕНДАЦИИ:")
    print("\n1. sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    print("   ✅ Лучший баланс скорости и качества")
    print("   ✅ Хорошо работает с русским языком")
    print("   ✅ Мало памяти (118MB)")
    print("   ✅ Быстрая загрузка и инференс")
    
    print("\n2. cointegrated/rubert-tiny2")
    print("   ✅ Специально для русского языка")
    print("   ✅ Очень быстрая и компактная (28MB)")
    print("   ✅ Хорошо работает с новостными текстами")
    print("   ⚠️  Меньше размерность (312)")
    
    print("\n3. sentence-transformers/paraphrase-multilingual-mpnet-base-v2")
    print("   ✅ Высокое качество эмбеддингов")
    print("   ✅ Хорошо работает с русским")
    print("   ⚠️  Больше памяти (1.1GB)")
    print("   ⚠️  Медленнее загрузка")
    
    print("\n📋 ПЛАН МИГРАЦИИ:")
    print("1. Установить sentence-transformers: pip install sentence-transformers")
    print("2. Создать новый сервис эмбеддингов с поддержкой разных моделей")
    print("3. Протестировать новую модель на небольшой выборке")
    print("4. Сравнить качество кластеризации")
    print("5. Если результат лучше - мигрировать полностью")
    print("6. Очистить старые эмбеддинги и пересоздать")

def create_embedding_service_template():
    """Создание шаблона нового сервиса эмбеддингов"""
    template = '''
class MultiModelEmbeddingService:
    """Сервис эмбеддингов с поддержкой разных моделей"""
    
    def __init__(self, model_name="paraphrase-multilingual-MiniLM-L12-v2"):
        self.model_name = model_name
        self.model = None
        self._load_model()
    
    def _load_model(self):
        """Загрузка модели"""
        try:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(self.model_name)
            logger.info(f"Модель {self.model_name} загружена успешно")
        except Exception as e:
            logger.error(f"Ошибка загрузки модели {self.model_name}: {e}")
            raise
    
    async def get_embedding(self, text: str) -> List[float]:
        """Получение эмбеддинга для текста"""
        try:
            embedding = self.model.encode([text])[0]
            return embedding.tolist()
        except Exception as e:
            logger.error(f"Ошибка получения эмбеддинга: {e}")
            return None
    
    def get_model_info(self) -> Dict[str, Any]:
        """Информация о модели"""
        return {
            'name': self.model_name,
            'max_seq_length': self.model.max_seq_length,
            'dimension': self.model.get_sentence_embedding_dimension()
        }
'''
    
    print("\n📝 ШАБЛОН НОВОГО СЕРВИСА ЭМБЕДДИНГОВ:")
    print("=" * 60)
    print(template)

async def main():
    """Основная функция"""
    print("🔍 АНАЛИЗ АЛЬТЕРНАТИВНЫХ МОДЕЛЕЙ ДЛЯ ЭМБЕДДИНГОВ")
    print("=" * 80)
    
    await analyze_current_model_performance()
    print_model_recommendations()
    create_embedding_service_template()
    
    print("\n💡 СЛЕДУЮЩИЕ ШАГИ:")
    print("1. Выберите модель из рекомендаций")
    print("2. Создайте новый сервис эмбеддингов")
    print("3. Протестируйте на небольшой выборке")
    print("4. Сравните качество кластеризации")
    print("5. При положительном результате - мигрируйте")

if __name__ == "__main__":
    asyncio.run(main())
