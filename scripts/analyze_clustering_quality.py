#!/usr/bin/env python3
"""
Анализ качества кластеризации
"""
import asyncio
import json
from datetime import datetime, timedelta
from config_utils import get_config
import asyncpg

async def analyze_clustering_quality():
    """Анализ качества кластеризации"""
    print("🔍 АНАЛИЗ КАЧЕСТВА КЛАСТЕРИЗАЦИИ")
    print("=" * 60)
    
    config = get_config()
    conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
    
    try:
        # Получаем все кластеры
        clusters = await conn.fetch("""
            SELECT 
                dc.cluster_id,
                dc.title,
                dc.summary,
                dc.created_at,
                dc.stats,
                COUNT(cm.message_id) as message_count
            FROM dedup_clusters dc
            LEFT JOIN cluster_messages cm ON dc.cluster_id = cm.cluster_id
            GROUP BY dc.cluster_id, dc.title, dc.summary, dc.created_at, dc.stats
            ORDER BY message_count DESC
        """)
        
        print(f"📊 Всего кластеров: {len(clusters)}")
        
        # Анализируем каждый кластер
        for i, cluster in enumerate(clusters, 1):
            print(f"\n🔍 КЛАСТЕР {i}: {cluster['cluster_id'][:8]}...")
            print(f"Заголовок: {cluster['title']}")
            print(f"Сообщений: {cluster['message_count']}")
            print(f"Создан: {cluster['created_at']}")
            
            # Получаем сообщения кластера
            messages = await conn.fetch("""
                SELECT 
                    m.id,
                    m.text_content,
                    m.channel_id,
                    m.published_at,
                    c.name as channel_name,
                    cm.similarity_score,
                    cm.is_primary
                FROM cluster_messages cm
                JOIN messages m ON cm.message_id = m.id
                LEFT JOIN channels c ON m.channel_id = c.id
                WHERE cm.cluster_id = $1
                ORDER BY cm.is_primary DESC, cm.similarity_score DESC
            """, cluster['cluster_id'])
            
            print(f"Сообщения в кластере:")
            for j, msg in enumerate(messages, 1):
                print(f"  {j}. [{msg['channel_name']}] {msg['text_content'][:100]}...")
                print(f"     Сходство: {msg['similarity_score']:.3f}, Основное: {msg['is_primary']}")
            
            # Анализ качества кластера
            if len(messages) > 1:
                # Проверяем разнообразие каналов
                channels = set(msg['channel_id'] for msg in messages)
                print(f"  📊 Каналов: {len(channels)}")
                
                # Проверяем временной разброс
                dates = [msg['published_at'] for msg in messages if msg['published_at']]
                if dates:
                    min_date = min(dates)
                    max_date = max(dates)
                    time_span = max_date - min_date
                    print(f"  ⏰ Временной разброс: {time_span}")
                
                # Анализ сходства
                similarities = [msg['similarity_score'] for msg in messages if msg['similarity_score']]
                if similarities:
                    avg_sim = sum(similarities) / len(similarities)
                    min_sim = min(similarities)
                    print(f"  📈 Среднее сходство: {avg_sim:.3f}, мин: {min_sim:.3f}")
                
                # Оценка качества
                quality_issues = []
                if len(channels) == 1:
                    quality_issues.append("Только один канал")
                if avg_sim < 0.7:
                    quality_issues.append("Низкое сходство")
                if time_span.total_seconds() > 86400 * 7:  # больше недели
                    quality_issues.append("Большой временной разброс")
                
                if quality_issues:
                    print(f"  ⚠️  Проблемы: {', '.join(quality_issues)}")
                else:
                    print(f"  ✅ Качество хорошее")
            else:
                print(f"  ⚠️  Одиночный кластер")
        
        # Общая статистика
        print(f"\n📈 ОБЩАЯ СТАТИСТИКА:")
        
        # Распределение по размерам
        size_distribution = {}
        for cluster in clusters:
            size = cluster['message_count']
            size_distribution[size] = size_distribution.get(size, 0) + 1
        
        print(f"Распределение по размерам:")
        for size in sorted(size_distribution.keys()):
            count = size_distribution[size]
            print(f"  {size} сообщений: {count} кластеров")
        
        # Качество заголовков
        bad_titles = 0
        for cluster in clusters:
            title = cluster['title']
            if len(title.split()) < 3 or any(word in title.lower() for word in ['этом', 'тасс', 'рублей', 'встанет', 'интервью']):
                bad_titles += 1
        
        print(f"\nКачество заголовков:")
        print(f"  Плохих заголовков: {bad_titles} из {len(clusters)} ({bad_titles/len(clusters)*100:.1f}%)")
        
        # Рекомендации
        print(f"\n💡 РЕКОМЕНДАЦИИ:")
        if bad_titles > len(clusters) * 0.5:
            print("1. Улучшить генерацию заголовков кластеров")
        if size_distribution.get(1, 0) > len(clusters) * 0.3:
            print("2. Слишком много одиночных кластеров - проверить параметры HDBSCAN")
        if any(size > 20 for size in size_distribution.keys()):
            print("3. Есть слишком крупные кластеры - нужен автосплит")
        
        print("4. Рассмотреть использование другой модели эмбеддингов")
        print("5. Настроить параметры HDBSCAN (min_cluster_size, min_samples)")
        
    except Exception as e:
        print(f"❌ Ошибка анализа: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(analyze_clustering_quality())
