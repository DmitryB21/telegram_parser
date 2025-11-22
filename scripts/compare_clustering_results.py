"""
Сравнение результатов кластеризации с epsilon=0.05 и epsilon=0.03
"""

import json
import logging
from collections import Counter

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def analyze_clustering_results(filepath: str):
    """Анализ результатов кластеризации"""
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    events = data.get('events', [])
    single_messages = data.get('single_messages', [])
    
    # Статистика по размерам кластеров
    cluster_sizes = [len(event.get('messages', [])) for event in events]
    cluster_size_distribution = Counter(cluster_sizes)
    
    # Анализ similarity scores в кластерах
    all_similarities = []
    for event in events:
        messages = event.get('messages', [])
        for msg in messages:
            sim_score = msg.get('similarity_score')
            if sim_score is not None:
                all_similarities.append(float(sim_score))
    
    # Группировка по размерам кластеров
    clusters_by_size = {}
    for event in events:
        size = len(event.get('messages', []))
        if size not in clusters_by_size:
            clusters_by_size[size] = []
        clusters_by_size[size].append(event)
    
    return {
        'total_clusters': len(events),
        'total_single_messages': len(single_messages),
        'cluster_size_distribution': dict(cluster_size_distribution),
        'clusters_by_size': clusters_by_size,
        'similarity_stats': {
            'min': min(all_similarities) if all_similarities else None,
            'max': max(all_similarities) if all_similarities else None,
            'avg': sum(all_similarities) / len(all_similarities) if all_similarities else None,
            'median': sorted(all_similarities)[len(all_similarities) // 2] if all_similarities else None
        },
        'clusters': events,
        'single_messages': single_messages
    }


def compare_results(result_new, result_old=None):
    """Сравнение результатов"""
    logger.info("="*80)
    logger.info("📊 АНАЛИЗ РЕЗУЛЬТАТОВ КЛАСТЕРИЗАЦИИ С EPSILON=0.03")
    logger.info("="*80)
    
    logger.info(f"\n📈 ОБЩАЯ СТАТИСТИКА:")
    logger.info(f"   Всего кластеров: {result_new['total_clusters']}")
    logger.info(f"   Некластеризованных сообщений: {result_new['total_single_messages']}")
    
    logger.info(f"\n📊 РАСПРЕДЕЛЕНИЕ ПО РАЗМЕРАМ КЛАСТЕРОВ:")
    for size in sorted(result_new['cluster_size_distribution'].keys()):
        count = result_new['cluster_size_distribution'][size]
        pct = (count / result_new['total_clusters']) * 100
        logger.info(f"   Размер {size}: {count} кластеров ({pct:.1f}%)")
    
    logger.info(f"\n📉 СТАТИСТИКА SIMILARITY В КЛАСТЕРАХ:")
    sim_stats = result_new['similarity_stats']
    logger.info(f"   Минимум: {sim_stats['min']:.3f}" if sim_stats['min'] else "   Минимум: N/A")
    logger.info(f"   Максимум: {sim_stats['max']:.3f}" if sim_stats['max'] else "   Максимум: N/A")
    logger.info(f"   Среднее: {sim_stats['avg']:.3f}" if sim_stats['avg'] else "   Среднее: N/A")
    logger.info(f"   Медиана: {sim_stats['median']:.3f}" if sim_stats['median'] else "   Медиана: N/A")
    
    # Детальный анализ кластеров размером 2
    clusters_size_2 = result_new['clusters_by_size'].get(2, [])
    logger.info(f"\n📋 КЛАСТЕРЫ РАЗМЕРОМ 2 (всего {len(clusters_size_2)}):")
    logger.info("-" * 80)
    
    size_2_similarities = []
    for cluster in clusters_size_2[:10]:  # Показываем первые 10
        messages = cluster.get('messages', [])
        if len(messages) >= 2:
            sim1 = messages[0].get('similarity_score', 0)
            sim2 = messages[1].get('similarity_score', 0)
            avg_sim = (sim1 + sim2) / 2
            size_2_similarities.append(avg_sim)
            
            logger.info(f"\n   Кластер: {cluster.get('title', 'N/A')[:50]}")
            logger.info(f"      ID: {cluster.get('cluster_id', 'N/A')[:8]}...")
            logger.info(f"      Similarity: {sim1:.3f} / {sim2:.3f} (avg: {avg_sim:.3f})")
            logger.info(f"      Сообщение 1: {messages[0].get('text', '')[:100]}...")
            logger.info(f"      Сообщение 2: {messages[1].get('text', '')[:100]}...")
    
    if size_2_similarities:
        logger.info(f"\n   Среднее similarity в кластерах размером 2: {sum(size_2_similarities) / len(size_2_similarities):.3f}")
    
    # Анализ больших кластеров
    large_clusters = []
    for size, clusters in result_new['clusters_by_size'].items():
        if size > 5:
            large_clusters.extend(clusters)
    
    if large_clusters:
        logger.info(f"\n📋 БОЛЬШИЕ КЛАСТЕРЫ (размер > 5, всего {len(large_clusters)}):")
        logger.info("-" * 80)
        for cluster in sorted(large_clusters, key=lambda x: len(x.get('messages', [])), reverse=True)[:5]:
            logger.info(f"\n   Кластер: {cluster.get('title', 'N/A')[:60]}")
            logger.info(f"      Размер: {len(cluster.get('messages', []))} сообщений")
            logger.info(f"      ID: {cluster.get('cluster_id', 'N/A')[:8]}...")
            
            # Средний similarity в кластере
            messages = cluster.get('messages', [])
            sims = [msg.get('similarity_score', 0) for msg in messages if msg.get('similarity_score')]
            if sims:
                avg_sim = sum(sims) / len(sims)
                logger.info(f"      Средний similarity: {avg_sim:.3f}")
    
    # Сравнение со старыми результатами
    if result_old:
        logger.info("\n" + "="*80)
        logger.info("🔄 СРАВНЕНИЕ С РЕЗУЛЬТАТАМИ EPSILON=0.05")
        logger.info("="*80)
        
        logger.info(f"\n📊 ИЗМЕНЕНИЯ:")
        logger.info(f"   Кластеров: {result_old['total_clusters']} → {result_new['total_clusters']} "
                   f"({result_new['total_clusters'] - result_old['total_clusters']:+d})")
        logger.info(f"   Некластеризованных: {result_old['total_single_messages']} → {result_new['total_single_messages']} "
                   f"({result_new['total_single_messages'] - result_old['total_single_messages']:+d})")
        
        # Сравнение распределения по размерам
        logger.info(f"\n📊 ИЗМЕНЕНИЕ РАСПРЕДЕЛЕНИЯ ПО РАЗМЕРАМ:")
        all_sizes = set(list(result_old['cluster_size_distribution'].keys()) + 
                       list(result_new['cluster_size_distribution'].keys()))
        for size in sorted(all_sizes):
            old_count = result_old['cluster_size_distribution'].get(size, 0)
            new_count = result_new['cluster_size_distribution'].get(size, 0)
            if old_count != new_count:
                logger.info(f"   Размер {size}: {old_count} → {new_count} ({new_count - old_count:+d})")
        
        # Сравнение similarity
        old_sim = result_old['similarity_stats']
        new_sim = result_new['similarity_stats']
        logger.info(f"\n📉 ИЗМЕНЕНИЕ SIMILARITY:")
        logger.info(f"   Среднее: {old_sim['avg']:.3f} → {new_sim['avg']:.3f} "
                   f"({new_sim['avg'] - old_sim['avg']:+.3f})")
        logger.info(f"   Медиана: {old_sim['median']:.3f} → {new_sim['median']:.3f} "
                   f"({new_sim['median'] - old_sim['median']:+.3f})")
    
    # Выводы
    logger.info("\n" + "="*80)
    logger.info("💡 ВЫВОДЫ")
    logger.info("="*80)
    
    if result_new['total_clusters'] == 50 and result_new['total_single_messages'] == 108:
        logger.info("⚠️ Количество кластеров и некластеризованных сообщений НЕ ИЗМЕНИЛОСЬ")
        logger.info("   Это может означать:")
        logger.info("   1. Параметр epsilon не оказал влияния на результат")
        logger.info("   2. Другие параметры (min_cluster_size=3, PCA) ограничивают кластеризацию")
        logger.info("   3. Структура данных такова, что при текущих настройках результат стабилен")
    else:
        logger.info("✅ Наблюдаются изменения в результатах")
        if result_new['total_single_messages'] < 108:
            logger.info(f"   ✓ Количество шума уменьшилось на {108 - result_new['total_single_messages']} сообщений")
        if result_new['total_clusters'] > 50:
            logger.info(f"   ✓ Количество кластеров увеличилось на {result_new['total_clusters'] - 50}")


if __name__ == "__main__":
    # Анализируем текущие результаты
    result_new = analyze_clustering_results('artifacts/cluster/events.json')
    
    # Для сравнения нужны старые результаты - если есть сохранённые
    # Пока анализируем только новые
    compare_results(result_new)

