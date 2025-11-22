#!/usr/bin/env python3
"""
Тестирование простой кластеризации без sklearn
"""
import asyncio
import numpy as np
from datetime import datetime, timedelta
from config_utils import get_config
from pro_mode.embedding_service import embedding_service
import asyncpg

async def simple_cosine_clustering(embeddings, threshold=0.85):
    """Простая кластеризация по косинусному сходству"""
    n = len(embeddings)
    cluster_labels = [-1] * n
    current_cluster = 0
    
    for i in range(n):
        if cluster_labels[i] == -1:
            cluster_labels[i] = current_cluster
            
            # Ищем похожие сообщения
            for j in range(i + 1, n):
                if cluster_labels[j] == -1:
                    # Вычисляем косинусное сходство
                    dot_product = np.dot(embeddings[i], embeddings[j])
                    norm_i = np.linalg.norm(embeddings[i])
                    norm_j = np.linalg.norm(embeddings[j])
                    
                    if norm_i > 0 and norm_j > 0:
                        similarity = dot_product / (norm_i * norm_j)
                        
                        if similarity > threshold:
                            cluster_labels[j] = current_cluster
            
            current_cluster += 1
    
    return cluster_labels

async def test_simple_clustering():
    """Тестирование простой кластеризации"""
    print("🧪 Тестирование простой кластеризации")
    print("=" * 50)
    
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
            LIMIT 30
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
        
        if len(embeddings_list) < 5:
            print("❌ Недостаточно эмбеддингов для анализа")
            return
        
        embeddings_array = np.array(embeddings_list)
        print(f"Размерность эмбеддингов: {embeddings_array.shape}")
        
        # Нормализуем эмбеддинги
        norms = np.linalg.norm(embeddings_array, axis=1, keepdims=True)
        embeddings_normalized = embeddings_array / (norms + 1e-8)
        
        # Тестируем разные пороги
        thresholds = [0.95, 0.9, 0.85, 0.8, 0.75]
        
        print(f"\n🎯 Тестирование порогов:")
        for threshold in thresholds:
            cluster_labels = await simple_cosine_clustering(embeddings_normalized, threshold)
            
            n_clusters = len(set(cluster_labels))
            cluster_sizes = {}
            for label in cluster_labels:
                cluster_sizes[label] = cluster_sizes.get(label, 0) + 1
            
            multi_clusters = sum(1 for size in cluster_sizes.values() if size > 1)
            single_clusters = sum(1 for size in cluster_sizes.values() if size == 1)
            avg_size = np.mean(list(cluster_sizes.values()))
            
            print(f"Порог {threshold:4.2f}: {n_clusters:2d} кластеров, {multi_clusters:2d} многоэлементных, {single_clusters:2d} одиночных, средний размер {avg_size:.1f}")
        
        # Анализ сходства
        print(f"\n📊 Анализ сходства:")
        similarities = []
        for i in range(len(embeddings_normalized)):
            for j in range(i + 1, len(embeddings_normalized)):
                similarity = np.dot(embeddings_normalized[i], embeddings_normalized[j])
                similarities.append(similarity)
        
        similarities = np.array(similarities)
        print(f"Среднее сходство: {similarities.mean():.4f}")
        print(f"Медианное сходство: {np.median(similarities):.4f}")
        print(f"Стандартное отклонение: {similarities.std():.4f}")
        print(f"Минимум: {similarities.min():.4f}")
        print(f"Максимум: {similarities.max():.4f}")
        
        high_sim = np.sum(similarities > 0.8)
        medium_sim = np.sum((similarities > 0.5) & (similarities <= 0.8))
        low_sim = np.sum(similarities <= 0.5)
        
        print(f"Высокое сходство (>0.8): {high_sim} пар ({high_sim/len(similarities)*100:.1f}%)")
        print(f"Среднее сходство (0.5-0.8): {medium_sim} пар ({medium_sim/len(similarities)*100:.1f}%)")
        print(f"Низкое сходство (<0.5): {low_sim} пар ({low_sim/len(similarities)*100:.1f}%)")
        
    except Exception as e:
        print(f"❌ Ошибка тестирования: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(test_simple_clustering())
