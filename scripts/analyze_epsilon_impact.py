"""
Детальный анализ влияния epsilon на результаты кластеризации
"""

import json
import logging
from collections import Counter

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def analyze_epsilon_impact():
    """Анализ влияния epsilon на результаты"""
    
    # Загружаем текущие результаты
    with open('artifacts/cluster/events.json', 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    events = data.get('events', [])
    single_messages = data.get('single_messages', [])
    
    logger.info("="*80)
    logger.info("📊 АНАЛИЗ ВЛИЯНИЯ EPSILON=0.03 НА КЛАСТЕРИЗАЦИЮ")
    logger.info("="*80)
    
    logger.info(f"\n📈 КЛЮЧЕВЫЕ МЕТРИКИ:")
    logger.info(f"   Всего кластеров: {len(events)}")
    logger.info(f"   Некластеризованных сообщений: {len(single_messages)}")
    logger.info(f"   Всего обработано сообщений: {len(events) * 2 + len(single_messages)} (приблизительно)")
    
    # Анализ similarity scores
    all_similarities = []
    cluster_similarities = {}
    
    for event in events:
        messages = event.get('messages', [])
        cluster_id = event.get('cluster_id', '')[:8]
        
        cluster_sims = []
        for msg in messages:
            sim = msg.get('similarity_score')
            if sim is not None:
                cluster_sims.append(float(sim))
                all_similarities.append(float(sim))
        
        if cluster_sims:
            cluster_similarities[cluster_id] = {
                'avg': sum(cluster_sims) / len(cluster_sims),
                'min': min(cluster_sims),
                'max': max(cluster_sims),
                'size': len(messages)
            }
    
    logger.info(f"\n📊 СТАТИСТИКА SIMILARITY:")
    if all_similarities:
        logger.info(f"   Общая статистика:")
        logger.info(f"      - Минимум: {min(all_similarities):.3f}")
        logger.info(f"      - Максимум: {max(all_similarities):.3f}")
        logger.info(f"      - Среднее: {sum(all_similarities) / len(all_similarities):.3f}")
        logger.info(f"      - Медиана: {sorted(all_similarities)[len(all_similarities) // 2]:.3f}")
    
    # Анализ распределения similarity в разных типах кластеров
    logger.info(f"\n📋 АНАЛИЗ SIMILARITY ПО РАЗМЕРАМ КЛАСТЕРОВ:")
    
    size_groups = {}
    for cluster_id, stats in cluster_similarities.items():
        size = stats['size']
        if size not in size_groups:
            size_groups[size] = []
        size_groups[size].append(stats['avg'])
    
    for size in sorted(size_groups.keys()):
        avgs = size_groups[size]
        logger.info(f"   Размер {size}: среднее similarity = {sum(avgs) / len(avgs):.3f} "
                   f"(в {len(avgs)} кластерах)")
    
    # Поиск кластеров с низким similarity (потенциально проблемных)
    logger.info(f"\n⚠️ КЛАСТЕРЫ С НИЗКИМ SIMILARITY (< 0.8):")
    low_sim_clusters = []
    for cluster_id, stats in cluster_similarities.items():
        if stats['avg'] < 0.8:
            low_sim_clusters.append((cluster_id, stats))
    
    if low_sim_clusters:
        logger.info(f"   Найдено {len(low_sim_clusters)} кластеров:")
        for cluster_id, stats in sorted(low_sim_clusters, key=lambda x: x[1]['avg'])[:10]:
            logger.info(f"      {cluster_id}...: avg={stats['avg']:.3f}, size={stats['size']}")
    else:
        logger.info("   Не найдено кластеров с низким similarity")
    
    # Анализ почему epsilon=0.03 не изменил результат
    logger.info("\n" + "="*80)
    logger.info("🔍 АНАЛИЗ: ПОЧЕМУ EPSILON=0.03 НЕ ИЗМЕНИЛ РЕЗУЛЬТАТ?")
    logger.info("="*80)
    
    logger.info("\n📊 ВОЗМОЖНЫЕ ПРИЧИНЫ:")
    logger.info("\n1. MIN_CLUSTER_SIZE=3 ОГРАНИЧИВАЕТ ОБРАЗОВАНИЕ НОВЫХ КЛАСТЕРОВ:")
    
    # Подсчитываем, сколько сообщений в парах (которые могли бы стать кластерами размером 2)
    pairs_that_could_be_clusters = sum(1 for size, count in Counter([len(e.get('messages', [])) for e in events]).items() 
                                     if size == 2)
    logger.info(f"   - Текущих кластеров размером 2: {pairs_that_could_be_clusters}")
    logger.info(f"   - При min_cluster_size=3, пары размером 2 уже могут существовать")
    logger.info(f"   - Но для создания новых кластеров нужно минимум 3 сообщения")
    
    logger.info("\n2. АДАПТИВНЫЙ EPSILON МОЖЕТ ПЕРЕОПРЕДЕЛЯТЬ ЗНАЧЕНИЕ:")
    logger.info("   - В коде есть логика адаптивного epsilon на основе размера данных")
    logger.info("   - Если данных < 50, используется epsilon=0.2 (по умолчанию)")
    logger.info("   - Если данных 50-200, используется epsilon=0.3")
    logger.info("   - Если данных > 200, используется epsilon=0.4")
    logger.info("   - Пользовательский epsilon=0.03 может быть слишком мал и игнорируется")
    
    logger.info("\n3. СТРУКТУРА ДАННЫХ МОЖЕТ БЫТЬ СТАБИЛЬНОЙ:")
    logger.info("   - При текущей структуре данных (145 сообщений)")
    logger.info("   - PCA compression (384 -> 150 dim) может создавать более стабильные кластеры")
    logger.info("   - Изменение epsilon в небольшом диапазоне может не влиять")
    
    logger.info("\n4. HDBSCAN ПАРАМЕТРЫ МОГУТ БЫТЬ БОЛЕЕ ВЛИЯТЕЛЬНЫМИ:")
    logger.info("   - min_cluster_size=3 может быть главным ограничителем")
    logger.info("   - alpha параметр также влияет на кластеризацию")
    logger.info("   - cluster_selection_method='eom' может давать стабильные результаты")
    
    # Проверяем, есть ли различия в составе кластеров
    logger.info("\n" + "="*80)
    logger.info("💡 РЕКОМЕНДАЦИИ")
    logger.info("="*80)
    
    logger.info("\n1. ПРОВЕРИТЬ АДАПТИВНУЮ ЛОГИКУ EPSILON:")
    logger.info("   - Убедиться, что пользовательский epsilon=0.03 действительно используется")
    logger.info("   - Проверить логи HDBSCAN, какой epsilon фактически применялся")
    
    logger.info("\n2. ПОПРОБОВАТЬ БОЛЕЕ АГРЕССИВНЫЕ НАСТРОЙКИ:")
    logger.info("   - Уменьшить min_cluster_size до 2")
    logger.info("   - Попробовать epsilon=0.01")
    logger.info("   - Отключить PCA (disable_pca=true) для более точной кластеризации")
    
    logger.info("\n3. ПРОАНАЛИЗИРОВАТЬ ЛОГИ КЛАСТЕРИЗАЦИИ:")
    logger.info("   - Проверить, какой epsilon был залогирован в процессе кластеризации")
    logger.info("   - Убедиться, что adaptive epsilon не переопределил пользовательское значение")
    
    # Дополнительный анализ: проверяем распределение по каналам
    logger.info("\n" + "="*80)
    logger.info("📊 ДОПОЛНИТЕЛЬНАЯ ИНФОРМАЦИЯ")
    logger.info("="*80)
    
    # Распределение сообщений по каналам в кластерах
    channel_distribution = Counter()
    for event in events:
        stats = event.get('stats', {})
        channels = stats.get('channels', [])
        for channel in channels:
            channel_distribution[channel] += len(event.get('messages', []))
    
    logger.info(f"\n📺 ТОП-5 КАНАЛОВ ПО КОЛИЧЕСТВУ СООБЩЕНИЙ В КЛАСТЕРАХ:")
    for channel, count in channel_distribution.most_common(5):
        logger.info(f"   Канал {channel}: {count} сообщений")


if __name__ == "__main__":
    analyze_epsilon_impact()

