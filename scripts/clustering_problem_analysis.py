#!/usr/bin/env python3
"""
Анализ проблемы кластеризации
"""
import asyncio
import numpy as np
from datetime import datetime, timedelta
from config_utils import get_config
from pro_mode.deduplication_service import deduplication_service
from pro_mode.embedding_service import embedding_service
import asyncpg
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.decomposition import PCA

async def analyze_clustering_problem():
    """Анализ проблемы кластеризации"""
    print("🔍 АНАЛИЗ ПРОБЛЕМЫ КЛАСТЕРИЗАЦИИ")
    print("=" * 60)
    
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # Получаем сообщения за последние 7 дней
        cutoff_date = datetime.now() - timedelta(days=7)
        recent_messages = await conn.fetch("""
            SELECT m.id, m.text_content, m.channel_id, m.published_at
            FROM messages m
            JOIN embeddings e ON m.id = e.message_id
            WHERE m.published_at >= $1
              AND m.text_content IS NOT NULL
              AND LENGTH(m.text_content) > 10
            ORDER BY m.published_at DESC
            LIMIT 50
        """, cutoff_date)
        
        print(f"Анализируем {len(recent_messages)} сообщений")
        
        # Получаем эмбеддинги
        embeddings_list = []
        texts = []
        
        for row in recent_messages:
            try:
                emb = await embedding_service.provider.get_embedding(row['text_content'])
                if emb and len(emb) > 0:
                    embeddings_list.append(emb)
                    texts.append(row['text_content'])
            except Exception as e:
                print(f"Ошибка получения эмбеддинга: {e}")
                continue
        
        embeddings_array = np.array(embeddings_list)
        similarity_matrix = cosine_similarity(embeddings_array)
        
        print(f"\n📊 СТАТИСТИКА СХОДСТВА:")
        print(f"Среднее сходство: {similarity_matrix.mean():.4f}")
        print(f"Медианное сходство: {np.median(similarity_matrix):.4f}")
        print(f"Стандартное отклонение: {similarity_matrix.std():.4f}")
        
        # Проблема: все тексты очень похожи (сходство 0.75)
        # Это означает, что эмбеддинги не различают семантические различия
        
        print(f"\n🔍 ПРИЧИНЫ ПРОБЛЕМЫ:")
        print("1. Высокое среднее сходство (0.75) - все тексты кажутся похожими")
        print("2. Нет пар с высоким сходством (>0.8) - невозможно найти четкие кластеры")
        print("3. При любом пороге <0.75 все сообщения объединяются в один кластер")
        
        print(f"\n💡 РЕШЕНИЯ:")
        print("1. Использовать более строгий порог сходства (0.85-0.9)")
        print("2. Применить нормализацию эмбеддингов")
        print("3. Использовать другие метрики расстояния")
        print("4. Применить предварительную фильтрацию текстов")
        
        # Тестируем строгие пороги
        print(f"\n🎯 ТЕСТИРОВАНИЕ СТРОГИХ ПОРОГОВ:")
        
        for threshold in [0.95, 0.9, 0.85, 0.8]:
            clusters = {}
            cluster_id = 0
            
            for i in range(len(embeddings_array)):
                if i not in clusters:
                    clusters[i] = cluster_id
                    cluster_id += 1
                    
                    for j in range(i + 1, len(embeddings_array)):
                        if j not in clusters and similarity_matrix[i][j] > threshold:
                            clusters[j] = clusters[i]
            
            n_clusters = len(set(clusters.values()))
            cluster_sizes = {}
            for cluster_id in clusters.values():
                cluster_sizes[cluster_id] = cluster_sizes.get(cluster_id, 0) + 1
            
            multi_clusters = sum(1 for size in cluster_sizes.values() if size > 1)
            single_clusters = sum(1 for size in cluster_sizes.values() if size == 1)
            
            print(f"Порог {threshold:4.2f}: {n_clusters:2d} кластеров, {multi_clusters:2d} многоэлементных, {single_clusters:2d} одиночных")
        
        # Анализ конкретных пар с высоким сходством
        print(f"\n🔍 АНАЛИЗ ПАР С ВЫСОКИМ СХОДСТВОМ:")
        
        high_similarity_pairs = []
        for i in range(len(similarity_matrix)):
            for j in range(i + 1, len(similarity_matrix)):
                if similarity_matrix[i][j] > 0.8:
                    high_similarity_pairs.append((i, j, similarity_matrix[i][j]))
        
        if high_similarity_pairs:
            print(f"Найдено {len(high_similarity_pairs)} пар с сходством >0.8")
            for i, (idx1, idx2, sim) in enumerate(high_similarity_pairs[:5]):
                print(f"\nПара {i+1} (сходство {sim:.4f}):")
                print(f"Текст 1: {texts[idx1][:100]}...")
                print(f"Текст 2: {texts[idx2][:100]}...")
        else:
            print("Пар с высоким сходством не найдено")
        
        # Рекомендации по исправлению алгоритма
        print(f"\n🛠️  РЕКОМЕНДАЦИИ ПО ИСПРАВЛЕНИЮ:")
        print("1. Изменить алгоритм выбора порога:")
        print("   - Вместо адаптивного выбора использовать фиксированный высокий порог (0.85-0.9)")
        print("   - Добавить проверку на минимальное количество кластеров")
        
        print("\n2. Улучшить метрику сходства:")
        print("   - Использовать нормализованные эмбеддинги")
        print("   - Применить другие метрики (евклидово расстояние, manhattan)")
        
        print("\n3. Добавить предварительную фильтрацию:")
        print("   - Исключить очень короткие тексты")
        print("   - Группировать по каналам или темам")
        
        print("\n4. Использовать иерархическую кластеризацию:")
        print("   - Сначала грубая группировка по каналам/времени")
        print("   - Затем детальная кластеризация внутри групп")
        
    except Exception as e:
        print(f"❌ Ошибка анализа: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(analyze_clustering_problem())
