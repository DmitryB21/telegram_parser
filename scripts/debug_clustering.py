import asyncio
import asyncpg
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.decomposition import PCA
from config_utils import get_config
from pro_mode.embedding_service import embedding_service

async def debug_clustering():
    """Отладка процесса кластеризации"""
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    # Получаем сообщения
    rows = await conn.fetch("""
        SELECT m.id, m.text_content, m.channel_id, m.published_at
        FROM messages m
        JOIN embeddings e ON m.id = e.message_id
        WHERE m.text_content IS NOT NULL
          AND LENGTH(m.text_content) > 10
        ORDER BY m.published_at DESC
        LIMIT 20
    """)
    
    print(f"Анализируем {len(rows)} сообщений...")
    
    # Получаем эмбеддинги
    embeddings = []
    texts = []
    
    for row in rows:
        try:
            emb = await embedding_service.provider.get_embedding(row['text_content'])
            if emb and len(emb) > 0:
                embeddings.append(emb)
                texts.append(row['text_content'][:100] + "...")
        except Exception as e:
            print(f"Ошибка получения эмбеддинга для сообщения {row['id']}: {e}")
    
    if len(embeddings) < 2:
        print("Недостаточно эмбеддингов для анализа")
        await conn.close()
        return
    
    embeddings_array = np.array(embeddings)
    print(f"Размер эмбеддингов: {embeddings_array.shape}")
    
    # PCA сжатие
    pca_dimensions = 50
    if embeddings_array.shape[1] > pca_dimensions:
        n_components = min(len(embeddings_array) - 1, embeddings_array.shape[1] - 1, pca_dimensions)
        pca = PCA(n_components=n_components)
        embeddings_reduced = pca.fit_transform(embeddings_array)
        print(f"PCA: {embeddings_array.shape[1]} -> {embeddings_reduced.shape[1]} измерений")
    else:
        embeddings_reduced = embeddings_array
        print("PCA не применен")
    
    # Анализ сходства
    similarity_matrix = cosine_similarity(embeddings_reduced)
    
    # Убираем диагональ
    np.fill_diagonal(similarity_matrix, 0)
    
    print(f"\nСтатистика сходства:")
    print(f"  Максимальное: {similarity_matrix.max():.4f}")
    print(f"  Минимальное: {similarity_matrix.min():.4f}")
    print(f"  Среднее: {similarity_matrix.mean():.4f}")
    
    # Тестируем разные пороги
    thresholds = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1]
    
    print(f"\nТестирование кластеризации:")
    for threshold in thresholds:
        clusters = {}
        cluster_id = 0
        
        for i in range(len(embeddings_reduced)):
            if i not in clusters:
                clusters[i] = cluster_id
                cluster_id += 1
                
                for j in range(i + 1, len(embeddings_reduced)):
                    if j not in clusters and similarity_matrix[i][j] > threshold:
                        clusters[j] = clusters[i]
        
        n_clusters = len(set(clusters.values()))
        cluster_sizes = {}
        for cluster_id in clusters.values():
            cluster_sizes[cluster_id] = cluster_sizes.get(cluster_id, 0) + 1
        
        multi_clusters = sum(1 for size in cluster_sizes.values() if size > 1)
        single_clusters = sum(1 for size in cluster_sizes.values() if size == 1)
        
        print(f"  Порог {threshold}: {n_clusters} кластеров, {multi_clusters} с >1 сообщением, {single_clusters} одиночных")
        
        # Показываем примеры кластеров
        if multi_clusters > 0:
            print(f"    Примеры кластеров:")
            for cluster_id, size in cluster_sizes.items():
                if size > 1:
                    cluster_messages = [i for i, cid in clusters.items() if cid == cluster_id]
                    print(f"      Кластер {cluster_id} ({size} сообщений):")
                    for msg_idx in cluster_messages[:3]:  # Показываем первые 3
                        print(f"        - {texts[msg_idx]}")
                    if len(cluster_messages) > 3:
                        print(f"        ... и еще {len(cluster_messages) - 3}")
                    break  # Показываем только первый кластер
    
    # Анализ самых похожих пар
    print(f"\nСамые похожие пары:")
    indices = np.unravel_index(np.argsort(similarity_matrix.ravel())[-3:], similarity_matrix.shape)
    for i, (idx1, idx2) in enumerate(zip(indices[0], indices[1])):
        sim = similarity_matrix[idx1, idx2]
        print(f"  {i+1}. Сходство: {sim:.4f}")
        print(f"     Текст 1: {texts[idx1]}")
        print(f"     Текст 2: {texts[idx2]}")
        print()
    
    await conn.close()

if __name__ == "__main__":
    asyncio.run(debug_clustering())
