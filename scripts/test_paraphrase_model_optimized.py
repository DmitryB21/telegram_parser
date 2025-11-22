#!/usr/bin/env python3
"""
Оптимизированный тест модели paraphrase-multilingual-MiniLM-L12-v2
"""
import asyncio
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize
from config_utils import get_config
import asyncpg
import gc
import torch

async def test_paraphrase_model_optimized():
    """Оптимизированный тест модели paraphrase-multilingual-MiniLM-L12-v2"""
    print("🧪 ОПТИМИЗИРОВАННЫЙ ТЕСТ МОДЕЛИ paraphrase-multilingual-MiniLM-L12-v2")
    print("=" * 70)
    
    # Получаем тестовые сообщения
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # Берем меньше сообщений для экономии памяти
        messages = await conn.fetch("""
            SELECT id, text_content, channel_id, published_at
            FROM messages 
            WHERE text_content IS NOT NULL 
            ORDER BY published_at DESC 
            LIMIT 20
        """)
        
        texts = [msg['text_content'] for msg in messages]
        print(f"📊 Тестируем на {len(texts)} сообщениях (оптимизировано для памяти)")
        
        # Очищаем память перед загрузкой модели
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        
        # Загружаем модель с оптимизацией памяти
        print("🔄 Загружаем модель paraphrase-multilingual-MiniLM-L12-v2...")
        try:
            from sentence_transformers import SentenceTransformer
            
            # Загружаем модель с оптимизацией
            model = SentenceTransformer(
                'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',
                device='cpu'  # Принудительно используем CPU
            )
            
            print("✅ Модель успешно загружена")
            
        except Exception as e:
            print(f"❌ Ошибка загрузки модели: {e}")
            return None
        
        # Генерируем эмбеддинги по частям для экономии памяти
        print("🔄 Генерируем эмбеддинги...")
        embeddings = []
        
        # Обрабатываем по 5 сообщений за раз
        batch_size = 5
        for i in range(0, len(texts), batch_size):
            batch_texts = texts[i:i+batch_size]
            batch_embeddings = model.encode(batch_texts, convert_to_tensor=False)
            embeddings.extend(batch_embeddings)
            
            # Очищаем память после каждого батча
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        
        embeddings = np.array(embeddings)
        print(f"✅ Получены эмбеддинги размером: {embeddings.shape}")
        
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
        print(f"  Стд: {similarities.std():.3f}")
        
        # Анализ распределения
        high_sim = np.sum(similarities > 0.8)
        medium_sim = np.sum((similarities > 0.5) & (similarities <= 0.8))
        low_sim = np.sum(similarities <= 0.5)
        total_pairs = len(similarities)
        
        print(f"\n📊 РАСПРЕДЕЛЕНИЕ СХОДСТВА:")
        print(f"  Высокое (>0.8): {high_sim} пар ({high_sim/total_pairs*100:.1f}%)")
        print(f"  Среднее (0.5-0.8): {medium_sim} пар ({medium_sim/total_pairs*100:.1f}%)")
        print(f"  Низкое (≤0.5): {low_sim} пар ({low_sim/total_pairs*100:.1f}%)")
        
        # Топ-5 самых похожих пар
        print(f"\n🔝 ТОП-5 САМЫХ ПОХОЖИХ ПАР:")
        top_pairs = []
        for i in range(len(similarity_matrix)):
            for j in range(i + 1, len(similarity_matrix)):
                top_pairs.append((i, j, similarity_matrix[i][j]))
        
        top_pairs.sort(key=lambda x: x[2], reverse=True)
        for k, (i, j, sim) in enumerate(top_pairs[:5], 1):
            print(f"  {k}. Сходство: {sim:.3f}")
            print(f"      Текст 1: {texts[i][:80]}...")
            print(f"      Текст 2: {texts[j][:80]}...")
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
        
        # Рекомендации по порогам
        print(f"\n💡 РЕКОМЕНДАЦИИ ПО ПОРОГАМ:")
        
        # Анализируем оптимальные пороги
        thresholds = [0.95, 0.9, 0.85, 0.8, 0.75, 0.7, 0.65, 0.6, 0.55, 0.5]
        print(f"  Порог | Пар выше порога | % от общего")
        print(f"  ------|----------------|------------")
        
        for threshold in thresholds:
            pairs_above = np.sum(similarities > threshold)
            percentage = pairs_above / total_pairs * 100
            print(f"  {threshold:.2f}  | {pairs_above:6d} пар     | {percentage:6.1f}%")
        
        # Рекомендуемый порог
        optimal_threshold = None
        for threshold in [0.8, 0.75, 0.7, 0.65, 0.6]:
            pairs_above = np.sum(similarities > threshold)
            percentage = pairs_above / total_pairs * 100
            if 20 <= percentage <= 40:  # Оптимальный диапазон
                optimal_threshold = threshold
                break
        
        if optimal_threshold:
            print(f"\n🎯 РЕКОМЕНДУЕМЫЙ ПОРОГ: {optimal_threshold}")
            print(f"   При этом пороге {np.sum(similarities > optimal_threshold)/total_pairs*100:.1f}% пар будут считаться похожими")
        else:
            print(f"\n⚠️  НЕТ ОПТИМАЛЬНОГО ПОРОГА")
            print(f"   Рекомендуется использовать адаптивный подход")
        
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
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        
        return {
            'mean_similarity': similarities.mean(),
            'high_sim_percentage': high_sim / total_pairs * 100,
            'medium_sim_percentage': medium_sim / total_pairs * 100,
            'low_sim_percentage': low_sim / total_pairs * 100,
            'optimal_threshold': optimal_threshold,
            'recommendation': recommendation
        }
        
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
        return None
    finally:
        await conn.close()

if __name__ == "__main__":
    result = asyncio.run(test_paraphrase_model_optimized())
    if result:
        print(f"\n🎯 ИТОГОВАЯ ОЦЕНКА: {result['recommendation']}")
        print(f"📊 Среднее сходство: {result['mean_similarity']:.3f}")
        print(f"🎯 Рекомендуемый порог: {result['optimal_threshold']}")
    else:
        print(f"\n❌ Тест не удался")
