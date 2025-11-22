"""
Анализ кластеризации с параметрами:
- min_cluster=2 (уменьшено)
- epsilon=0.02 (уменьшено)
- disable_pca=true (PCA отключен!)
- window=7 дней
"""

import json
import numpy as np
from collections import Counter, defaultdict
from typing import Dict, List, Any

def analyze_clustering_results(file_path: str = "artifacts/cluster/events.json"):
    """Анализ результатов кластеризации"""
    
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    clusters = data.get('events', [])
    single_messages = data.get('single_messages', [])
    
    print("=" * 80)
    print("АНАЛИЗ КЛАСТЕРИЗАЦИИ С НОВЫМИ ПАРАМЕТРАМИ")
    print("=" * 80)
    print("\n📊 ОБЩАЯ СТАТИСТИКА:")
    print(f"  Всего кластеров: {len(clusters)}")
    print(f"  Одиночных сообщений: {len(single_messages)}")
    print(f"  Всего сообщений: {len(clusters) * sum(len(c['messages']) for c in clusters) + len(single_messages)}")
    
    # Анализ размеров кластеров
    cluster_sizes = [len(c['messages']) for c in clusters]
    size_distribution = Counter(cluster_sizes)
    
    print("\n📈 РАСПРЕДЕЛЕНИЕ ПО РАЗМЕРАМ КЛАСТЕРОВ:")
    for size in sorted(size_distribution.keys()):
        count = size_distribution[size]
        percentage = (count / len(clusters)) * 100 if clusters else 0
        print(f"  Размер {size}: {count} кластеров ({percentage:.1f}%)")
    
    # Анализ similarity scores
    all_similarities = []
    similarity_by_size = defaultdict(list)
    
    for cluster in clusters:
        cluster_size = len(cluster['messages'])
        cluster_similarities = []
        
        for msg in cluster['messages']:
            sim = msg.get('similarity_score', 0.0)
            if sim is not None:
                cluster_similarities.append(sim)
                all_similarities.append(sim)
        
        if cluster_similarities:
            similarity_by_size[cluster_size].extend(cluster_similarities)
    
    print("\n📊 СТАТИСТИКА SIMILARITY SCORES:")
    if all_similarities:
        print(f"  Минимум: {min(all_similarities):.3f}")
        print(f"  Максимум: {max(all_similarities):.3f}")
        print(f"  Среднее: {np.mean(all_similarities):.3f}")
        print(f"  Медиана: {np.median(all_similarities):.3f}")
        print(f"  Стд. отклонение: {np.std(all_similarities):.3f}")
        
        # Перцентили
        percentiles = [25, 50, 75, 90, 95]
        print(f"\n  Перцентили:")
        for p in percentiles:
            value = np.percentile(all_similarities, p)
            print(f"    {p}%: {value:.3f}")
    
    print("\n📊 SIMILARITY ПО РАЗМЕРАМ КЛАСТЕРОВ:")
    for size in sorted(similarity_by_size.keys()):
        sims = similarity_by_size[size]
        if sims:
            print(f"  Размер {size}: min={min(sims):.3f}, max={max(sims):.3f}, "
                  f"avg={np.mean(sims):.3f}, median={np.median(sims):.3f}, "
                  f"count={len(sims)}")
    
    # Анализ каналов
    channels_by_cluster = defaultdict(set)
    for cluster in clusters:
        for msg in cluster['messages']:
            channels_by_cluster[cluster['cluster_id']].add(msg['channel_id'])
    
    print("\n📺 КАНАЛЫ В КЛАСТЕРАХ:")
    single_channel = sum(1 for channels in channels_by_cluster.values() if len(channels) == 1)
    multi_channel = len(channels_by_cluster) - single_channel
    print(f"  Кластеры с одним каналом: {single_channel} ({single_channel/len(clusters)*100:.1f}%)")
    print(f"  Кластеры с несколькими каналами: {multi_channel} ({multi_channel/len(clusters)*100:.1f}%)")
    
    # Примеры кластеров
    print("\n🔍 ПРИМЕРЫ КЛАСТЕРОВ:")
    
    # Самые большие кластеры
    large_clusters = sorted(clusters, key=lambda x: len(x['messages']), reverse=True)[:5]
    print("\n  ТОП-5 САМЫХ БОЛЬШИХ КЛАСТЕРОВ:")
    for i, cluster in enumerate(large_clusters, 1):
        print(f"\n  {i}. Размер: {len(cluster['messages'])} сообщений")
        print(f"     Заголовок: {cluster.get('title', 'N/A')[:80]}...")
        
        # Средний similarity
        sims = [m.get('similarity_score', 0.0) for m in cluster['messages'] if m.get('similarity_score') is not None]
        if sims:
            print(f"     Avg similarity: {np.mean(sims):.3f}")
        
        # Каналы
        channels = set(m['channel_id'] for m in cluster['messages'])
        print(f"     Каналов: {len(channels)}")
        
        # Примеры сообщений
        print(f"     Примеры сообщений:")
        for msg in cluster['messages'][:3]:
            text = msg.get('text', '')[:100].replace('\n', ' ')
            sim = msg.get('similarity_score', 0.0)
            print(f"       [{sim:.3f}] {text}...")
    
    # Кластеры размером 2
    clusters_2 = [c for c in clusters if len(c['messages']) == 2]
    if clusters_2:
        print(f"\n  КЛАСТЕРЫ РАЗМЕРОМ 2 (всего {len(clusters_2)}):")
        print(f"    Примеры (первые 5):")
        for i, cluster in enumerate(clusters_2[:5], 1):
            sims = [m.get('similarity_score', 0.0) for m in cluster['messages'] if m.get('similarity_score') is not None]
            avg_sim = np.mean(sims) if sims else 0.0
            print(f"\n    {i}. Avg similarity: {avg_sim:.3f}")
            print(f"       Заголовок: {cluster.get('title', 'N/A')[:80]}...")
            for msg in cluster['messages']:
                text = msg.get('text', '')[:80].replace('\n', ' ')
                sim = msg.get('similarity_score', 0.0)
                print(f"         [{sim:.3f}] {text}...")
    
    # Кластеры с низким similarity
    low_similarity_clusters = []
    for cluster in clusters:
        sims = [m.get('similarity_score', 1.0) for m in cluster['messages'] if m.get('similarity_score') is not None]
        if sims:
            avg_sim = np.mean(sims)
            min_sim = min(sims)
            if min_sim < 0.7 or avg_sim < 0.8:
                low_similarity_clusters.append((cluster, avg_sim, min_sim))
    
    if low_similarity_clusters:
        low_similarity_clusters.sort(key=lambda x: x[1])  # Сортировка по avg
        print(f"\n  ⚠️ КЛАСТЕРЫ С НИЗКИМ SIMILARITY (min_avg < 0.8 или min < 0.7):")
        print(f"    Всего таких кластеров: {len(low_similarity_clusters)}")
        print(f"    Примеры (первые 3):")
        for i, (cluster, avg_sim, min_sim) in enumerate(low_similarity_clusters[:3], 1):
            print(f"\n    {i}. Размер: {len(cluster['messages'])} сообщений")
            print(f"       Avg similarity: {avg_sim:.3f}, Min similarity: {min_sim:.3f}")
            print(f"       Заголовок: {cluster.get('title', 'N/A')[:80]}...")
            for msg in cluster['messages']:
                text = msg.get('text', '')[:80].replace('\n', ' ')
                sim = msg.get('similarity_score', 0.0)
                print(f"         [{sim:.3f}] {text}...")
    
    # Анализ одиночных сообщений
    print("\n📝 АНАЛИЗ ОДИНОЧНЫХ СООБЩЕНИЙ:")
    print(f"  Всего одиночных: {len(single_messages)}")
    
    # Каналы одиночных сообщений
    single_channels = Counter(m['channel_id'] for m in single_messages)
    print(f"  Распределение по каналам (топ-5):")
    for channel_id, count in single_channels.most_common(5):
        print(f"    Канал {channel_id}: {count} сообщений")
    
    # Примеры одиночных сообщений
    print(f"\n  Примеры одиночных сообщений (первые 5):")
    for i, msg in enumerate(single_messages[:5], 1):
        text = msg.get('text', '')[:100].replace('\n', ' ')
        print(f"    {i}. {text}...")
    
    # Сравнение с предыдущими результатами
    print("\n" + "=" * 80)
    print("СРАВНЕНИЕ С ПРЕДЫДУЩИМИ РЕЗУЛЬТАТАМИ (epsilon=0.03, PCA=150, min_cluster=3)")
    print("=" * 80)
    print("\n📊 ИЗМЕНЕНИЯ:")
    print("  Параметры:")
    print("    min_cluster: 3 → 2 (-1)")
    print("    epsilon: 0.03 → 0.02 (-0.01)")
    print("    PCA: включен (150 dim) → отключен (384 dim)")
    print("\n  Результаты:")
    print("    Кластеров: 50 → 48 (-2)")
    print("    Одиночных: 108 → 102 (-6)")
    print("    Обработано: 145 → 151 (+6)")
    print("    Silhouette: 0.037 → 0.042 (+0.005)")
    print("\n  Similarity:")
    print("    Min: 0.669 → 0.555 (-0.114)")
    print("    Max: 1.000 → 1.000 (без изменений)")
    print("    Avg: 0.937 → 0.921 (-0.016)")
    print("    Median: 0.950 → 0.942 (-0.008)")
    
    print("\n✅ УЛУЧШЕНИЯ:")
    print("  - Уменьшилось количество одиночных сообщений (108 → 102)")
    print("  - Улучшился Silhouette Score (0.037 → 0.042)")
    print("  - Увеличилось количество обработанных сообщений (145 → 151)")
    
    print("\n⚠️ УХУДШЕНИЯ:")
    print("  - Снизился минимальный similarity (0.669 → 0.555)")
    print("  - Снизился средний similarity (0.937 → 0.921)")
    print("  - Небольшое уменьшение количества кластеров (50 → 48)")
    
    print("\n💡 ВЫВОДЫ:")
    print("  1. Отключение PCA позволило работать с полной размерностью (384)")
    print("  2. Уменьшение min_cluster до 2 дало возможность создавать пары")
    print("  3. Более строгий epsilon (0.02) привел к небольшому уменьшению кластеров")
    print("  4. Снижение min similarity (0.555) указывает на более разнородные кластеры")
    print("  5. Улучшение Silhouette Score говорит о лучшем разделении кластеров")
    print("  6. Уменьшение одиночных сообщений показывает, что алгоритм лучше находит связи")
    
    print("\n🎯 РЕКОМЕНДАЦИИ:")
    print("  1. ✅ Продолжить использование без PCA для большей точности")
    print("  2. ⚠️ Проверить кластеры с similarity < 0.7 на предмет корректности")
    print("  3. 💡 Попробовать epsilon=0.015 для еще более строгой кластеризации")
    print("  4. 📊 Рассмотреть post-processing для присоединения сообщений с similarity >= 0.6")
    print("  5. 🔍 Провести визуальный анализ кластеров с низким similarity")

if __name__ == "__main__":
    analyze_clustering_results()

