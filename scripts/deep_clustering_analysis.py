#!/usr/bin/env python3
"""
Глубокий анализ алгоритма кластеризации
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
from sklearn.metrics import silhouette_score
# import matplotlib.pyplot as plt
# import seaborn as sns

async def deep_clustering_analysis():
    """Глубокий анализ алгоритма кластеризации"""
    print("🔍 Глубокий анализ алгоритма кластеризации")
    print("=" * 80)
    
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # 1. Анализ данных
        print("\n📊 1. АНАЛИЗ ДАННЫХ")
        print("-" * 40)
        
        # Получаем статистику сообщений
        total_messages = await conn.fetchval("SELECT COUNT(*) FROM messages")
        messages_with_embeddings = await conn.fetchval("""
            SELECT COUNT(*) FROM messages m 
            JOIN embeddings e ON m.id = e.message_id 
            WHERE m.text_content IS NOT NULL AND LENGTH(m.text_content) > 10
        """)
        
        print(f"Всего сообщений в БД: {total_messages}")
        print(f"Сообщений с эмбеддингами: {messages_with_embeddings}")
        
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
            LIMIT 100
        """, cutoff_date)
        
        print(f"Сообщений за последние 7 дней: {len(recent_messages)}")
        
        if len(recent_messages) < 10:
            print("❌ Недостаточно данных для анализа")
            return
        
        # 2. Анализ эмбеддингов
        print("\n🧠 2. АНАЛИЗ ЭМБЕДДИНГОВ")
        print("-" * 40)
        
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
        print(f"Среднее значение: {embeddings_array.mean():.4f}")
        print(f"Стандартное отклонение: {embeddings_array.std():.4f}")
        print(f"Минимум: {embeddings_array.min():.4f}")
        print(f"Максимум: {embeddings_array.max():.4f}")
        
        # 3. Анализ сходства
        print("\n📈 3. АНАЛИЗ СХОДСТВА")
        print("-" * 40)
        
        similarity_matrix = cosine_similarity(embeddings_array)
        
        # Убираем диагональ (сравнение с самим собой)
        mask = np.ones(similarity_matrix.shape, dtype=bool)
        np.fill_diagonal(mask, False)
        similarities = similarity_matrix[mask]
        
        print(f"Среднее сходство: {similarities.mean():.4f}")
        print(f"Медианное сходство: {np.median(similarities):.4f}")
        print(f"Стандартное отклонение: {similarities.std():.4f}")
        print(f"Минимум: {similarities.min():.4f}")
        print(f"Максимум: {similarities.max():.4f}")
        
        # Анализ распределения сходства
        high_sim = np.sum(similarities > 0.8)
        medium_sim = np.sum((similarities > 0.5) & (similarities <= 0.8))
        low_sim = np.sum(similarities <= 0.5)
        
        print(f"Высокое сходство (>0.8): {high_sim} пар ({high_sim/len(similarities)*100:.1f}%)")
        print(f"Среднее сходство (0.5-0.8): {medium_sim} пар ({medium_sim/len(similarities)*100:.1f}%)")
        print(f"Низкое сходство (<0.5): {low_sim} пар ({low_sim/len(similarities)*100:.1f}%)")
        
        # 4. Тестирование разных порогов
        print("\n🎯 4. ТЕСТИРОВАНИЕ ПОРОГОВ")
        print("-" * 40)
        
        thresholds = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2]
        
        for threshold in thresholds:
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
            avg_cluster_size = np.mean(list(cluster_sizes.values()))
            
            print(f"Порог {threshold:3.1f}: {n_clusters:2d} кластеров, {multi_clusters:2d} многоэлементных, {single_clusters:2d} одиночных, средний размер {avg_cluster_size:.1f}")
        
        # 5. Анализ PCA
        print("\n🔬 5. АНАЛИЗ PCA")
        print("-" * 40)
        
        n_samples, n_features = embeddings_array.shape
        max_components = min(n_samples - 1, n_features - 1)
        
        print(f"Исходная размерность: {n_features}")
        print(f"Максимум компонент PCA: {max_components}")
        
        for n_components in [10, 20, 30, 50, min(100, max_components)]:
            if n_components <= max_components:
                pca = PCA(n_components=n_components, svd_solver='auto', random_state=42)
                embeddings_reduced = pca.fit_transform(embeddings_array)
                explained_variance = np.sum(pca.explained_variance_ratio_)
                print(f"PCA {n_components:2d} компонент: объясняет {explained_variance:.1%} дисперсии")
        
        # 6. Тестирование HDBSCAN
        print("\n🌳 6. ТЕСТИРОВАНИЕ HDBSCAN")
        print("-" * 40)
        
        try:
            import hdbscan
            
            # Применяем PCA для HDBSCAN
            pca = PCA(n_components=min(50, max_components), svd_solver='auto', random_state=42)
            embeddings_reduced = pca.fit_transform(embeddings_array)
            
            min_cluster_sizes = [2, 3, 5, 10]
            min_samples_list = [1, 2, 3, 5]
            
            for min_cluster_size in min_cluster_sizes:
                for min_samples in min_samples_list:
                    if min_samples >= min_cluster_size:
                        continue
                        
                    clusterer = hdbscan.HDBSCAN(
                        min_cluster_size=min_cluster_size,
                        min_samples=min_samples,
                        metric='euclidean'
                    )
                    cluster_labels = clusterer.fit_predict(embeddings_reduced)
                    
                    n_clusters = len(set(cluster_labels)) - (1 if -1 in cluster_labels else 0)
                    n_noise = list(cluster_labels).count(-1)
                    
                    if n_clusters > 0:
                        cluster_sizes = {}
                        for label in cluster_labels:
                            if label != -1:
                                cluster_sizes[label] = cluster_sizes.get(label, 0) + 1
                        
                        multi_clusters = sum(1 for size in cluster_sizes.values() if size > 1)
                        avg_size = np.mean(list(cluster_sizes.values())) if cluster_sizes else 0
                        
                        print(f"HDBSCAN (min_cluster={min_cluster_size}, min_samples={min_samples}): {n_clusters} кластеров, {n_noise} шум, {multi_clusters} многоэлементных, средний размер {avg_size:.1f}")
        except ImportError:
            print("HDBSCAN не установлен")
        
        # 7. Анализ качества текстов
        print("\n📝 7. АНАЛИЗ КАЧЕСТВА ТЕКСТОВ")
        print("-" * 40)
        
        text_lengths = [len(text) for text in texts]
        print(f"Средняя длина текста: {np.mean(text_lengths):.1f} символов")
        print(f"Медианная длина текста: {np.median(text_lengths):.1f} символов")
        print(f"Минимальная длина: {min(text_lengths)} символов")
        print(f"Максимальная длина: {max(text_lengths)} символов")
        
        # Анализ уникальности текстов
        unique_texts = len(set(texts))
        print(f"Уникальных текстов: {unique_texts} из {len(texts)} ({unique_texts/len(texts)*100:.1f}%)")
        
        # 8. Рекомендации
        print("\n💡 8. РЕКОМЕНДАЦИИ")
        print("-" * 40)
        
        if similarities.mean() < 0.3:
            print("⚠️  Низкое среднее сходство - возможно, тексты слишком разнообразны")
        elif similarities.mean() > 0.7:
            print("⚠️  Высокое среднее сходство - возможно, тексты слишком похожи")
        else:
            print("✅ Среднее сходство в нормальном диапазоне")
        
        if high_sim < len(similarities) * 0.05:
            print("⚠️  Мало пар с высоким сходством - сложно найти кластеры")
        else:
            print("✅ Достаточно пар с высоким сходством")
        
        if unique_texts / len(texts) < 0.8:
            print("⚠️  Много дублирующихся текстов - может влиять на кластеризацию")
        else:
            print("✅ Тексты достаточно уникальны")
        
        # Рекомендуемый порог
        best_threshold = 0.5
        if similarities.mean() > 0.6:
            best_threshold = 0.7
        elif similarities.mean() < 0.4:
            best_threshold = 0.3
        
        print(f"🎯 Рекомендуемый порог сходства: {best_threshold}")
        
    except Exception as e:
        print(f"❌ Ошибка анализа: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(deep_clustering_analysis())
