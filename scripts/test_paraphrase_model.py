#!/usr/bin/env python3
"""
Тест модели paraphrase-multilingual-MiniLM-L12-v2
"""
import asyncio
import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize
from config_utils import get_config
import asyncpg

async def test_paraphrase_model():
    """Тест модели paraphrase-multilingual-MiniLM-L12-v2"""
    print("🧪 ТЕСТ МОДЕЛИ paraphrase-multilingual-MiniLM-L12-v2")
    print("=" * 60)
    
    # Получаем тестовые сообщения
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        messages = await conn.fetch("""
            SELECT id, text_content, channel_id, published_at
            FROM messages 
            WHERE text_content IS NOT NULL 
            ORDER BY published_at DESC 
            LIMIT 30
        """)
        
        texts = [msg['text_content'] for msg in messages]
        print(f"📊 Тестируем на {len(texts)} сообщениях")
        
        # Загружаем модель
        print("🔄 Загружаем модель paraphrase-multilingual-MiniLM-L12-v2...")
        model = SentenceTransformer('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2')
        
        # Генерируем эмбеддинги
        print("🔄 Генерируем эмбеддинги...")
        embeddings = model.encode(texts)
        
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
        
        # Топ-10 самых похожих пар
        print(f"\n🔝 ТОП-10 САМЫХ ПОХОЖИХ ПАР:")
        top_pairs = []
        for i in range(len(similarity_matrix)):
            for j in range(i + 1, len(similarity_matrix)):
                top_pairs.append((i, j, similarity_matrix[i][j]))
        
        top_pairs.sort(key=lambda x: x[2], reverse=True)
        for k, (i, j, sim) in enumerate(top_pairs[:10], 1):
            print(f"  {k:2d}. Сходство: {sim:.3f}")
            print(f"      Текст 1: {texts[i][:100]}...")
            print(f"      Текст 2: {texts[j][:100]}...")
            print()
        
        # Анализ качества для кластеризации
        print(f"🎯 АНАЛИЗ ДЛЯ КЛАСТЕРИЗАЦИИ:")
        
        if similarities.mean() > 0.7:
            print(f"❌ ПЛОХО: слишком высокое среднее сходство ({similarities.mean():.3f})")
            print(f"   → Модель слишком 'липкая' - объединяет разные темы")
        elif similarities.mean() < 0.3:
            print(f"❌ ПЛОХО: слишком низкое среднее сходство ({similarities.mean():.3f})")
            print(f"   → Модель слишком 'строгая' - не находит похожие сообщения")
        else:
            print(f"✅ ХОРОШО: оптимальное среднее сходство ({similarities.mean():.3f})")
        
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
        
        # Сравнение с текущей моделью
        print(f"\n📊 СРАВНЕНИЕ С ТЕКУЩЕЙ МОДЕЛЬЮ:")
        print(f"  Текущая модель (sbert_large_nlu_ru):")
        print(f"    - Среднее сходство: ~0.85 (слишком высокое)")
        print(f"    - Проблема: объединяет разные темы")
        print(f"  Новая модель (paraphrase-multilingual):")
        print(f"    - Среднее сходство: {similarities.mean():.3f}")
        if similarities.mean() < 0.7:
            print(f"    - ✅ Лучше для кластеризации")
        else:
            print(f"    - ❌ Все еще слишком высокое")
        
        return {
            'mean_similarity': similarities.mean(),
            'high_sim_percentage': high_sim / total_pairs * 100,
            'medium_sim_percentage': medium_sim / total_pairs * 100,
            'low_sim_percentage': low_sim / total_pairs * 100,
            'optimal_threshold': optimal_threshold,
            'recommendation': 'good' if similarities.mean() < 0.7 and high_sim / total_pairs < 0.5 else 'needs_improvement'
        }
        
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
        return None
    finally:
        await conn.close()

if __name__ == "__main__":
    result = asyncio.run(test_paraphrase_model())
    if result:
        print(f"\n🎯 ИТОГОВАЯ ОЦЕНКА: {result['recommendation']}")
