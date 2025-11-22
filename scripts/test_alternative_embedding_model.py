#!/usr/bin/env python3
"""
Тест альтернативной модели эмбеддингов
"""
import asyncio
import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
from config_utils import get_config
import asyncpg

async def test_alternative_models():
    """Тест разных моделей эмбеддингов"""
    print("🧪 ТЕСТ АЛЬТЕРНАТИВНЫХ МОДЕЛЕЙ ЭМБЕДДИНГОВ")
    print("=" * 60)
    
    # Получаем тестовые сообщения
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        messages = await conn.fetch("""
            SELECT id, text_content, channel_id
            FROM messages 
            WHERE text_content IS NOT NULL 
            ORDER BY published_at DESC 
            LIMIT 20
        """)
        
        texts = [msg['text_content'] for msg in messages]
        print(f"📊 Тестируем на {len(texts)} сообщениях")
        
        # Модели для тестирования
        models_to_test = [
            {
                'name': 'sbert_large_nlu_ru',
                'model': 'sberbank-ai/sbert_large_nlu_ru',
                'description': 'Текущая модель (русская)'
            },
            {
                'name': 'multilingual_e5',
                'model': 'intfloat/multilingual-e5-large',
                'description': 'Многоязычная E5 (лучше для смешанного контента)'
            },
            {
                'name': 'paraphrase_multilingual',
                'model': 'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',
                'description': 'Многоязычная парафраза (быстрая)'
            }
        ]
        
        for model_info in models_to_test:
            print(f"\n🔍 Тестируем: {model_info['description']}")
            print("-" * 40)
            
            try:
                # Загружаем модель
                model = SentenceTransformer(model_info['model'])
                
                # Генерируем эмбеддинги
                embeddings = model.encode(texts)
                
                # Вычисляем матрицу сходства
                similarity_matrix = cosine_similarity(embeddings)
                
                # Анализируем качество
                similarities = []
                for i in range(len(similarity_matrix)):
                    for j in range(i + 1, len(similarity_matrix)):
                        similarities.append(similarity_matrix[i][j])
                
                similarities = np.array(similarities)
                
                print(f"📈 Статистика сходства:")
                print(f"  Среднее: {similarities.mean():.3f}")
                print(f"  Медиана: {np.median(similarities):.3f}")
                print(f"  Мин: {similarities.min():.3f}")
                print(f"  Макс: {similarities.max():.3f}")
                print(f"  Стд: {similarities.std():.3f}")
                
                # Анализ распределения
                high_sim = np.sum(similarities > 0.8)
                medium_sim = np.sum((similarities > 0.5) & (similarities <= 0.8))
                low_sim = np.sum(similarities <= 0.5)
                
                print(f"📊 Распределение сходства:")
                print(f"  Высокое (>0.8): {high_sim} пар ({high_sim/len(similarities)*100:.1f}%)")
                print(f"  Среднее (0.5-0.8): {medium_sim} пар ({medium_sim/len(similarities)*100:.1f}%)")
                print(f"  Низкое (≤0.5): {low_sim} пар ({low_sim/len(similarities)*100:.1f}%)")
                
                # Топ-5 самых похожих пар
                print(f"🔝 Топ-5 самых похожих пар:")
                top_pairs = []
                for i in range(len(similarity_matrix)):
                    for j in range(i + 1, len(similarity_matrix)):
                        top_pairs.append((i, j, similarity_matrix[i][j]))
                
                top_pairs.sort(key=lambda x: x[2], reverse=True)
                for k, (i, j, sim) in enumerate(top_pairs[:5], 1):
                    print(f"  {k}. Сходство: {sim:.3f}")
                    print(f"     Текст 1: {texts[i][:80]}...")
                    print(f"     Текст 2: {texts[j][:80]}...")
                
                # Оценка качества для кластеризации
                if similarities.mean() > 0.7:
                    print(f"❌ ПЛОХО для кластеризации: слишком высокое среднее сходство")
                elif similarities.mean() < 0.3:
                    print(f"❌ ПЛОХО для кластеризации: слишком низкое среднее сходство")
                else:
                    print(f"✅ ХОРОШО для кластеризации: оптимальное среднее сходство")
                
                # Рекомендация
                if high_sim / len(similarities) > 0.5:
                    print(f"💡 РЕКОМЕНДАЦИЯ: Модель слишком 'липкая' - объединяет разные темы")
                elif low_sim / len(similarities) > 0.7:
                    print(f"💡 РЕКОМЕНДАЦИЯ: Модель слишком 'строгая' - не находит похожие сообщения")
                else:
                    print(f"💡 РЕКОМЕНДАЦИЯ: Модель подходит для кластеризации")
                
            except Exception as e:
                print(f"❌ Ошибка загрузки модели {model_info['name']}: {e}")
                continue
        
        print(f"\n🎯 ВЫВОДЫ:")
        print(f"1. Если модель показывает >50% высокого сходства - она слишком 'липкая'")
        print(f"2. Если модель показывает >70% низкого сходства - она слишком 'строгая'")
        print(f"3. Оптимально: 30-50% среднего сходства, 20-40% высокого, 20-40% низкого")
        
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(test_alternative_models())
