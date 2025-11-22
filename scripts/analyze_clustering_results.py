#!/usr/bin/env python3
"""
Анализ результатов кластеризации
"""

import json
import logging
from collections import Counter
from datetime import datetime

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def analyze_clustering_results():
    """Анализ результатов кластеризации"""
    try:
        logger.info("🔍 АНАЛИЗ РЕЗУЛЬТАТОВ КЛАСТЕРИЗАЦИИ")
        logger.info("=" * 60)
        
        # Загружаем результаты
        with open('artifacts/cluster/events.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        events = data['events']
        metadata = data['metadata']
        
        logger.info(f"📊 Общая статистика:")
        logger.info(f"  - Всего кластеров: {metadata['total_active_clusters']}")
        logger.info(f"  - Одиночных сообщений: {metadata['total_single_messages']}")
        logger.info(f"  - Включены одиночные: {metadata['include_singles']}")
        
        # Анализ кластеров
        cluster_sizes = []
        channel_distribution = Counter()
        similarity_scores = []
        
        logger.info(f"\n📋 Детальный анализ кластеров:")
        logger.info("-" * 60)
        
        for i, event in enumerate(events, 1):
            cluster_id = event['cluster_id']
            title = event['title']
            message_count = event['stats']['message_count']
            channel_count = event['stats']['channel_count']
            
            cluster_sizes.append(message_count)
            
            # Анализ каналов
            for channel_id in event['stats']['channels']:
                channel_distribution[channel_id] += 1
            
            # Анализ similarity scores
            for message in event['messages']:
                if 'similarity_score' in message:
                    similarity_scores.append(message['similarity_score'])
            
            logger.info(f"Кластер {i}:")
            logger.info(f"  📝 Заголовок: {title}")
            logger.info(f"  📊 Размер: {message_count} сообщений")
            logger.info(f"  📺 Каналов: {channel_count}")
            logger.info(f"  🆔 ID: {cluster_id[:8]}...")
            
            # Показываем первые несколько сообщений
            logger.info(f"  💬 Примеры сообщений:")
            for j, msg in enumerate(event['messages'][:3]):
                text_preview = msg['text'][:100] + "..." if len(msg['text']) > 100 else msg['text']
                logger.info(f"    {j+1}. {text_preview}")
            
            logger.info("")
        
        # Статистика размеров кластеров
        logger.info("📈 Статистика размеров кластеров:")
        size_distribution = Counter(cluster_sizes)
        for size, count in sorted(size_distribution.items()):
            logger.info(f"  - Размер {size}: {count} кластеров")
        
        # Средние показатели
        avg_size = sum(cluster_sizes) / len(cluster_sizes) if cluster_sizes else 0
        max_size = max(cluster_sizes) if cluster_sizes else 0
        min_size = min(cluster_sizes) if cluster_sizes else 0
        
        logger.info(f"\n📊 Средние показатели:")
        logger.info(f"  - Средний размер кластера: {avg_size:.1f}")
        logger.info(f"  - Максимальный размер: {max_size}")
        logger.info(f"  - Минимальный размер: {min_size}")
        
        # Анализ similarity scores
        if similarity_scores:
            avg_similarity = sum(similarity_scores) / len(similarity_scores)
            min_similarity = min(similarity_scores)
            max_similarity = max(similarity_scores)
            
            logger.info(f"\n🎯 Анализ similarity scores:")
            logger.info(f"  - Средний similarity: {avg_similarity:.3f}")
            logger.info(f"  - Минимальный: {min_similarity:.3f}")
            logger.info(f"  - Максимальный: {max_similarity:.3f}")
        
        # Анализ каналов
        logger.info(f"\n📺 Распределение по каналам:")
        for channel_id, count in channel_distribution.most_common(10):
            logger.info(f"  - Канал {channel_id}: {count} сообщений")
        
        # Проблемы кластеризации
        logger.info(f"\n⚠️ ПРОБЛЕМЫ КЛАСТЕРИЗАЦИИ:")
        
        if len(events) < 10:
            logger.warning(f"❌ Слишком мало кластеров: {len(events)} (ожидалось больше)")
        
        if max_size > 100:
            logger.warning(f"❌ Слишком большой кластер: {max_size} сообщений")
        
        if min_size < 3:
            logger.warning(f"❌ Слишком маленькие кластеры: {min_size} сообщений")
        
        # Рекомендации
        logger.info(f"\n💡 РЕКОМЕНДАЦИИ:")
        
        if len(events) < 10:
            logger.info("1. Уменьшите min_cluster_size (например, до 2)")
            logger.info("2. Увеличьте limit сообщений для кластеризации")
            logger.info("3. Попробуйте другую модель эмбеддингов")
        
        if max_size > 100:
            logger.info("4. Увеличьте min_cluster_size для разделения крупных кластеров")
            logger.info("5. Настройте параметры HDBSCAN (cluster_selection_epsilon)")
        
        logger.info("6. Проверьте качество эмбеддингов")
        logger.info("7. Рассмотрите использование других алгоритмов кластеризации")
        
        logger.info(f"\n✅ Анализ завершен!")
        
    except Exception as e:
        logger.error(f"❌ Ошибка анализа: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    analyze_clustering_results()