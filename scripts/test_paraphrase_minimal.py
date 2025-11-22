#!/usr/bin/env python3
"""
Минимальный тест модели paraphrase-multilingual-MiniLM-L12-v2
"""
import asyncio
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize
from config_utils import get_config
import asyncpg
import gc
import os

async def test_paraphrase_minimal():
    """Минимальный тест модели paraphrase-multilingual-MiniLM-L12-v2"""
    print("🧪 МИНИМАЛЬНЫЙ ТЕСТ МОДЕЛИ paraphrase-multilingual-MiniLM-L12-v2")
    print("=" * 60)
    
    # Получаем минимальное количество сообщений
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # Берем только 5 сообщений для минимального теста
        messages = await conn.fetch("""
            SELECT id, text_content, channel_id, published_at
            FROM messages 
            WHERE text_content IS NOT NULL 
            ORDER BY published_at DESC 
            LIMIT 5
        """)
        
        texts = [msg['text_content'] for msg in messages]
        print(f"📊 Тестируем на {len(texts)} сообщениях (минимальный тест)")
        
        # Очищаем память
        gc.collect()
        
        # Пробуем загрузить модель с минимальными настройками
        print("🔄 Пробуем загрузить модель с минимальными настройками...")
        try:
            # Устанавливаем переменные окружения для экономии памяти
            os.environ['TOKENIZERS_PARALLELISM'] = 'false'
            os.environ['TRANSFORMERS_CACHE'] = '/tmp/transformers_cache'
            
            from sentence_transformers import SentenceTransformer
            
            # Загружаем модель с минимальными настройками
            model = SentenceTransformer(
                'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',
                device='cpu',
                cache_folder='/tmp/sentence_transformers'
            )
            
            print("✅ Модель успешно загружена")
            
        except Exception as e:
            print(f"❌ Ошибка загрузки модели: {e}")
            print(f"💡 Рекомендация: оставить текущее решение")
            return {
                'status': 'failed',
                'reason': 'memory_error',
                'recommendation': 'keep_current'
            }
        
        # Генерируем эмбеддинги
        print("🔄 Генерируем эмбеддинги...")
        try:
            embeddings = model.encode(texts, convert_to_tensor=False)
            print(f"✅ Получены эмбеддинги размером: {embeddings.shape}")
            
        except Exception as e:
            print(f"❌ Ошибка генерации эмбеддингов: {e}")
            return {
                'status': 'failed',
                'reason': 'embedding_error',
                'recommendation': 'keep_current'
            }
        
        # Нормализуем эмбеддинги
        embeddings_normalized = normalize(embeddings, norm='l2')
        
        # Вычисляем матрицу сходства
        similarity_matrix = cosine_similarity(embeddings_normalized)
        
        # Анализируем качество
        similarities = []
        for i in range(len(similarity_matrix)):
            for j in range(i + 1, len(similarity_matrix)):
                similarities.append(similarity_matrix[i][j])
        
        similarities = np.array(similarities)
        
        print(f"\n📈 СТАТИСТИКА СХОДСТВА:")
        print(f"  Среднее: {similarities.mean():.3f}")
        print(f"  Медиана: {np.median(similarities):.3f}")
        print(f"  Мин: {similarities.min():.3f}")
        print(f"  Макс: {similarities.max():.3f}")
        
        # Анализ распределения
        high_sim = np.sum(similarities > 0.8)
        medium_sim = np.sum((similarities > 0.5) & (similarities <= 0.8))
        low_sim = np.sum(similarities <= 0.5)
        total_pairs = len(similarities)
        
        print(f"\n📊 РАСПРЕДЕЛЕНИЕ СХОДСТВА:")
        print(f"  Высокое (>0.8): {high_sim} пар ({high_sim/total_pairs*100:.1f}%)")
        print(f"  Среднее (0.5-0.8): {medium_sim} пар ({medium_sim/total_pairs*100:.1f}%)")
        print(f"  Низкое (≤0.5): {low_sim} пар ({low_sim/total_pairs*100:.1f}%)")
        
        # Показываем все пары (их немного)
        print(f"\n🔍 ВСЕ ПАРЫ СООБЩЕНИЙ:")
        pair_idx = 0
        for i in range(len(similarity_matrix)):
            for j in range(i + 1, len(similarity_matrix)):
                pair_idx += 1
                print(f"  {pair_idx}. Сходство: {similarity_matrix[i][j]:.3f}")
                print(f"      Текст 1: {texts[i][:60]}...")
                print(f"      Текст 2: {texts[j][:60]}...")
                print()
        
        # Анализ качества для кластеризации
        print(f"🎯 АНАЛИЗ ДЛЯ КЛАСТЕРИЗАЦИИ:")
        
        # Сравнение с текущей моделью
        print(f"\n📊 СРАВНЕНИЕ С ТЕКУЩЕЙ МОДЕЛЬЮ:")
        print(f"  Текущая модель (sbert_large_nlu_ru):")
        print(f"    - Среднее сходство: ~0.77 (слишком высокое)")
        print(f"    - Проблема: объединяет разные темы")
        print(f"  Новая модель (paraphrase-multilingual):")
        print(f"    - Среднее сходство: {similarities.mean():.3f}")
        
        # Оценка качества
        if similarities.mean() > 0.7:
            print(f"❌ ПЛОХО для кластеризации: слишком высокое среднее сходство")
            recommendation = "keep_current"
        elif similarities.mean() < 0.3:
            print(f"❌ ПЛОХО для кластеризации: слишком низкое среднее сходство")
            recommendation = "keep_current"
        else:
            print(f"✅ ХОРОШО для кластеризации: оптимальное среднее сходство")
            recommendation = "try_new_model"
        
        # Дополнительный анализ
        if high_sim / total_pairs > 0.5:
            print(f"⚠️  ПРОБЛЕМА: {high_sim/total_pairs*100:.1f}% пар имеют высокое сходство")
            print(f"   → Модель может объединять семантически разные сообщения")
        elif low_sim / total_pairs > 0.7:
            print(f"⚠️  ПРОБЛЕМА: {low_sim/total_pairs*100:.1f}% пар имеют низкое сходство")
            print(f"   → Модель может не находить похожие сообщения")
        else:
            print(f"✅ БАЛАНС: хорошее распределение сходства")
        
        # Финальная рекомендация
        print(f"\n🎯 ФИНАЛЬНАЯ РЕКОМЕНДАЦИЯ:")
        if recommendation == "try_new_model":
            print(f"✅ СТОИТ ПОПРОБОВАТЬ НОВУЮ МОДЕЛЬ")
            print(f"   - Среднее сходство {similarities.mean():.3f} лучше чем 0.77")
            print(f"   - Может дать лучшие результаты кластеризации")
        else:
            print(f"❌ ОСТАВИТЬ ТЕКУЩЕЕ РЕШЕНИЕ")
            print(f"   - Новая модель не лучше текущей")
            print(f"   - Простая кластеризация работает хорошо")
        
        # Очищаем память
        del model
        del embeddings
        del similarity_matrix
        gc.collect()
        
        return {
            'status': 'success',
            'mean_similarity': similarities.mean(),
            'high_sim_percentage': high_sim / total_pairs * 100,
            'medium_sim_percentage': medium_sim / total_pairs * 100,
            'low_sim_percentage': low_sim / total_pairs * 100,
            'recommendation': recommendation
        }
        
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
        return {
            'status': 'failed',
            'reason': str(e),
            'recommendation': 'keep_current'
        }
    finally:
        await conn.close()

if __name__ == "__main__":
    result = asyncio.run(test_paraphrase_minimal())
    if result:
        print(f"\n🎯 ИТОГОВАЯ ОЦЕНКА: {result['recommendation']}")
        if result['status'] == 'success':
            print(f"📊 Среднее сходство: {result['mean_similarity']:.3f}")
        else:
            print(f"❌ Тест не удался: {result['reason']}")
    else:
        print(f"\n❌ Тест не удался")
