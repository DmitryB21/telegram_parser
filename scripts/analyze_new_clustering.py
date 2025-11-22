"""
Анализ результатов новой кластеризации:
1. Оценка корректности объединения сообщений в кластерах
2. Анализ некластеризованных сообщений (шум)
"""

import asyncio
import json
import logging
from typing import Dict, List, Any
import numpy as np
from config_utils import get_config
from pro_mode.embedding_service import embedding_service

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def cosine_similarity(vec1, vec2):
    """Вычислить косинусную близость между двумя векторами"""
    vec1 = np.array(vec1)
    vec2 = np.array(vec2)
    dot_product = np.dot(vec1, vec2)
    norm1 = np.linalg.norm(vec1)
    norm2 = np.linalg.norm(vec2)
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return float(dot_product / (norm1 * norm2))


async def analyze_clustering_quality():
    """Анализ качества кластеризации"""
    try:
        # Инициализация embedding service
        await embedding_service.initialize()
        
        # Загружаем результаты кластеризации
        with open('artifacts/cluster/events.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        events = data.get('events', [])
        single_messages = data.get('single_messages', [])
        
        logger.info(f"📊 Всего кластеров: {len(events)}")
        logger.info(f"📊 Некластеризованных сообщений: {len(single_messages)}")
        
        # 1. Анализ кластеров (особенно размером 2)
        logger.info("\n" + "="*80)
        logger.info("1️⃣ АНАЛИЗ КОРРЕКТНОСТИ ОБЪЕДИНЕНИЯ В КЛАСТЕРАХ")
        logger.info("="*80)
        
        cluster_pairs_analysis = []  # Для кластеров размером 2
        all_cluster_similarities = []
        
        for event in events:
            messages = event.get('messages', [])
            cluster_size = len(messages)
            
            if not messages:
                continue
            
            # Получаем эмбеддинги для всех сообщений в кластере
            message_texts = [msg.get('text', '') for msg in messages]
            message_embeddings = []
            
            for text in message_texts:
                try:
                    emb = await embedding_service.provider.get_embedding(text)
                    message_embeddings.append(emb)
                except Exception as e:
                    logger.warning(f"Ошибка получения эмбеддинга: {e}")
                    continue
            
            if len(message_embeddings) < 2:
                continue
            
            # Вычисляем центроид кластера
            centroid = np.mean(message_embeddings, axis=0)
            
            # Вычисляем similarity для каждого сообщения к центроиду
            cluster_similarities = []
            for i, emb in enumerate(message_embeddings):
                sim = cosine_similarity(emb, centroid)
                cluster_similarities.append(sim)
                all_cluster_similarities.append(sim)
            
            # Анализ для кластеров размером 2
            if cluster_size == 2:
                # Вычисляем прямое similarity между двумя сообщениями
                if len(message_embeddings) == 2:
                    direct_sim = cosine_similarity(message_embeddings[0], message_embeddings[1])
                    avg_to_centroid = np.mean(cluster_similarities)
                    min_sim = min(cluster_similarities)
                    max_sim = max(cluster_similarities)
                    
                    cluster_pairs_analysis.append({
                        'cluster_id': event.get('cluster_id', '')[:8],
                        'title': event.get('title', '')[:50],
                        'direct_similarity': direct_sim,
                        'avg_to_centroid': avg_to_centroid,
                        'min_sim': min_sim,
                        'max_sim': max_sim,
                        'messages': [
                            {'text': msg.get('text', '')[:100], 'similarity_score': msg.get('similarity_score')}
                            for msg in messages[:2]
                        ]
                    })
        
        # Статистика по кластерам размером 2
        if cluster_pairs_analysis:
            logger.info(f"\n📋 Анализ кластеров размером 2 (всего {len(cluster_pairs_analysis)}):")
            logger.info("-" * 80)
            
            direct_sims = [p['direct_similarity'] for p in cluster_pairs_analysis]
            avg_to_centroids = [p['avg_to_centroid'] for p in cluster_pairs_analysis]
            
            logger.info(f"   Прямое similarity между сообщениями в паре:")
            logger.info(f"      - Минимум: {min(direct_sims):.3f}")
            logger.info(f"      - Максимум: {max(direct_sims):.3f}")
            logger.info(f"      - Среднее: {np.mean(direct_sims):.3f}")
            logger.info(f"      - Медиана: {np.median(direct_sims):.3f}")
            
            logger.info(f"\n   Среднее similarity к центроиду:")
            logger.info(f"      - Минимум: {min(avg_to_centroids):.3f}")
            logger.info(f"      - Максимум: {max(avg_to_centroids):.3f}")
            logger.info(f"      - Среднее: {np.mean(avg_to_centroids):.3f}")
            
            # Показываем примеры
            logger.info(f"\n   Примеры кластеров (топ-5 по similarity):")
            sorted_pairs = sorted(cluster_pairs_analysis, key=lambda x: x['direct_similarity'], reverse=True)
            for i, pair in enumerate(sorted_pairs[:5], 1):
                logger.info(f"\n   {i}. Кластер {pair['cluster_id']}... (direct_sim={pair['direct_similarity']:.3f})")
                logger.info(f"      Заголовок: {pair['title']}")
                logger.info(f"      Сообщение 1: {pair['messages'][0]['text']}")
                logger.info(f"      Сообщение 2: {pair['messages'][1]['text']}")
            
            # Показываем проблемные (низкое similarity)
            low_sim_pairs = [p for p in cluster_pairs_analysis if p['direct_similarity'] < 0.5]
            if low_sim_pairs:
                logger.info(f"\n   ⚠️ Проблемные кластеры (similarity < 0.5, всего {len(low_sim_pairs)}):")
                for pair in sorted(low_sim_pairs, key=lambda x: x['direct_similarity'])[:3]:
                    logger.info(f"\n   - Кластер {pair['cluster_id']}... (sim={pair['direct_similarity']:.3f})")
                    logger.info(f"     {pair['messages'][0]['text'][:80]}")
                    logger.info(f"     {pair['messages'][1]['text'][:80]}")
        
        # Общая статистика по всем кластерам
        if all_cluster_similarities:
            logger.info(f"\n📊 Общая статистика similarity в кластерах:")
            logger.info(f"   - Минимум: {min(all_cluster_similarities):.3f}")
            logger.info(f"   - Максимум: {max(all_cluster_similarities):.3f}")
            logger.info(f"   - Среднее: {np.mean(all_cluster_similarities):.3f}")
            logger.info(f"   - Медиана: {np.median(all_cluster_similarities):.3f}")
            logger.info(f"   - Стандартное отклонение: {np.std(all_cluster_similarities):.3f}")
        
        # 2. Анализ некластеризованных сообщений
        logger.info("\n" + "="*80)
        logger.info("2️⃣ АНАЛИЗ НЕКЛАСТЕРИЗОВАННЫХ СООБЩЕНИЙ (ШУМ)")
        logger.info("="*80)
        
        if not single_messages:
            logger.info("Нет некластеризованных сообщений")
            return
        
        logger.info(f"Всего некластеризованных сообщений: {len(single_messages)}")
        
        # Получаем эмбеддинги для некластеризованных сообщений
        noise_texts = [msg.get('text', '') for msg in single_messages]
        noise_embeddings = []
        
        logger.info("Получение эмбеддингов для некластеризованных сообщений...")
        for i, text in enumerate(noise_texts):
            try:
                emb = await embedding_service.provider.get_embedding(text)
                noise_embeddings.append(emb)
                if (i + 1) % 20 == 0:
                    logger.info(f"   Обработано {i + 1}/{len(noise_texts)}")
            except Exception as e:
                logger.warning(f"Ошибка получения эмбеддинга для сообщения {i}: {e}")
                continue
        
        if len(noise_embeddings) < 2:
            logger.warning("Недостаточно эмбеддингов для анализа")
            return
        
        noise_embeddings = np.array(noise_embeddings)
        
        # 2.1 Анализ similarity между некластеризованными сообщениями
        logger.info("\n📊 Анализ similarity между некластеризованными сообщениями:")
        
        # Вычисляем матрицу similarity для всех сообщений
        # Используем выборку для экономии времени, но сохраняем индексы
        sample_size = min(50, len(noise_embeddings))
        sample_indices = np.random.choice(len(noise_embeddings), sample_size, replace=False)
        sample_embeddings = noise_embeddings[sample_indices]
        
        pairwise_similarities = []
        pairwise_pairs = []  # Сохраняем пары с индексами и текстами
        
        for i in range(len(sample_embeddings)):
            for j in range(i + 1, len(sample_embeddings)):
                sim = cosine_similarity(sample_embeddings[i], sample_embeddings[j])
                pairwise_similarities.append(sim)
                pairwise_pairs.append({
                    'similarity': sim,
                    'idx1': sample_indices[i],
                    'idx2': sample_indices[j],
                    'text1': single_messages[sample_indices[i]].get('text', '')[:200],
                    'text2': single_messages[sample_indices[j]].get('text', '')[:200],
                    'msg_id1': single_messages[sample_indices[i]].get('message_id'),
                    'msg_id2': single_messages[sample_indices[j]].get('message_id')
                })
        
        if pairwise_similarities:
            logger.info(f"   Проанализировано {len(pairwise_similarities)} пар из выборки {sample_size} сообщений")
            logger.info(f"   - Минимум similarity: {min(pairwise_similarities):.3f}")
            logger.info(f"   - Максимум similarity: {max(pairwise_similarities):.3f}")
            logger.info(f"   - Среднее similarity: {np.mean(pairwise_similarities):.3f}")
            logger.info(f"   - Медиана similarity: {np.median(pairwise_similarities):.3f}")
            
            # Сколько пар могут быть объединены (similarity > 0.5, 0.6, 0.7, 0.8)
            thresholds = [0.5, 0.6, 0.7, 0.8]
            logger.info(f"\n   Потенциально объединяемые пары:")
            for threshold in thresholds:
                count = sum(1 for s in pairwise_similarities if s >= threshold)
                pct = (count / len(pairwise_similarities)) * 100
                logger.info(f"      - similarity >= {threshold}: {count} пар ({pct:.1f}%)")
            
            # Выводим конкретные пары с similarity >= 0.5
            logger.info(f"\n   📋 КОНКРЕТНЫЕ ПАРЫ С SIMILARITY >= 0.5:")
            logger.info("   " + "="*76)
            pairs_above_05 = sorted([p for p in pairwise_pairs if p['similarity'] >= 0.5], 
                                   key=lambda x: x['similarity'], reverse=True)
            for idx, pair in enumerate(pairs_above_05, 1):
                logger.info(f"\n   Пара #{idx} (similarity={pair['similarity']:.3f}):")
                logger.info(f"      Сообщение 1 (ID: {pair['msg_id1']}):")
                logger.info(f"      {pair['text1']}")
                logger.info(f"      Сообщение 2 (ID: {pair['msg_id2']}):")
                logger.info(f"      {pair['text2']}")
            
            # Выводим пары с similarity >= 0.6 отдельно
            pairs_above_06 = [p for p in pairs_above_05 if p['similarity'] >= 0.6]
            if pairs_above_06:
                logger.info(f"\n   📋 ПАРЫ С SIMILARITY >= 0.6 ({len(pairs_above_06)} пар):")
                logger.info("   " + "="*76)
                for idx, pair in enumerate(pairs_above_06, 1):
                    logger.info(f"\n   Пара #{idx} (similarity={pair['similarity']:.3f}):")
                    logger.info(f"      Сообщение 1 (ID: {pair['msg_id1']}):")
                    logger.info(f"      {pair['text1']}")
                    logger.info(f"      Сообщение 2 (ID: {pair['msg_id2']}):")
                    logger.info(f"      {pair['text2']}")
        
        # 2.2 Анализ similarity некластеризованных сообщений к центроидам кластеров
        logger.info("\n📊 Анализ similarity некластеризованных сообщений к кластерам:")
        
        # Получаем центроиды кластеров
        cluster_centroids = []
        cluster_sizes = []
        
        for event in events:
            messages = event.get('messages', [])
            if len(messages) < 2:
                continue
            
            message_texts = [msg.get('text', '') for msg in messages]
            message_embeddings = []
            
            for text in message_texts:
                try:
                    emb = await embedding_service.provider.get_embedding(text)
                    message_embeddings.append(emb)
                except Exception:
                    continue
            
            if len(message_embeddings) >= 2:
                centroid = np.mean(message_embeddings, axis=0)
                cluster_centroids.append(centroid)
                cluster_sizes.append(len(messages))
        
        if cluster_centroids:
            cluster_centroids = np.array(cluster_centroids)
            
            # Вычисляем similarity каждого некластеризованного сообщения к каждому центроиду
            noise_to_cluster_similarities = []
            noise_to_cluster_details = []  # Детали для каждого сообщения
            
            # Используем выборку для экономии времени
            sample_noise_size = min(30, len(noise_embeddings))
            sample_noise_indices = np.random.choice(len(noise_embeddings), sample_noise_size, replace=False)
            
            logger.info(f"   Анализ {sample_noise_size} некластеризованных сообщений к {len(cluster_centroids)} кластерам...")
            
            # Получаем информацию о кластерах для вывода
            cluster_info_map = {}
            for idx, event in enumerate(events):
                messages = event.get('messages', [])
                if len(messages) >= 2:
                    cluster_info_map[idx] = {
                        'cluster_id': event.get('cluster_id', '')[:8],
                        'title': event.get('title', '')[:100],
                        'size': len(messages)
                    }
            
            for noise_idx in sample_noise_indices:
                noise_emb = noise_embeddings[noise_idx]
                max_sim_to_any_cluster = 0.0
                best_cluster_idx = -1
                
                for cluster_idx, centroid in enumerate(cluster_centroids):
                    sim = cosine_similarity(noise_emb, centroid)
                    if sim > max_sim_to_any_cluster:
                        max_sim_to_any_cluster = sim
                        best_cluster_idx = cluster_idx
                
                noise_to_cluster_similarities.append(max_sim_to_any_cluster)
                
                # Сохраняем детали
                noise_to_cluster_details.append({
                    'noise_idx': noise_idx,
                    'similarity': max_sim_to_any_cluster,
                    'best_cluster_idx': best_cluster_idx,
                    'message_text': single_messages[noise_idx].get('text', '')[:300],
                    'message_id': single_messages[noise_idx].get('message_id'),
                    'cluster_info': cluster_info_map.get(best_cluster_idx, {}) if best_cluster_idx >= 0 else {}
                })
            
            if noise_to_cluster_similarities:
                logger.info(f"\n   Максимальное similarity некластеризованных сообщений к кластерам:")
                logger.info(f"      - Минимум: {min(noise_to_cluster_similarities):.3f}")
                logger.info(f"      - Максимум: {max(noise_to_cluster_similarities):.3f}")
                logger.info(f"      - Среднее: {np.mean(noise_to_cluster_similarities):.3f}")
                logger.info(f"      - Медиана: {np.median(noise_to_cluster_similarities):.3f}")
                
                # Сколько сообщений могут быть присоединены к кластерам
                thresholds = [0.5, 0.6, 0.7, 0.8]
                logger.info(f"\n   Потенциально присоединяемые к кластерам:")
                for threshold in thresholds:
                    count = sum(1 for s in noise_to_cluster_similarities if s >= threshold)
                    pct = (count / len(noise_to_cluster_similarities)) * 100
                    logger.info(f"      - similarity >= {threshold}: {count} сообщений ({pct:.1f}%)")
                
                # Выводим конкретные сообщения с similarity >= 0.5
                logger.info(f"\n   📋 КОНКРЕТНЫЕ СООБЩЕНИЯ С SIMILARITY К КЛАСТЕРАМ >= 0.5:")
                logger.info("   " + "="*76)
                messages_above_05 = sorted([d for d in noise_to_cluster_details if d['similarity'] >= 0.5],
                                          key=lambda x: x['similarity'], reverse=True)
                for idx, detail in enumerate(messages_above_05, 1):
                    logger.info(f"\n   Сообщение #{idx} (similarity={detail['similarity']:.3f}):")
                    logger.info(f"      ID: {detail['message_id']}")
                    logger.info(f"      Текст: {detail['message_text']}")
                    if detail['cluster_info']:
                        logger.info(f"      Ближайший кластер: {detail['cluster_info'].get('cluster_id', 'N/A')}...")
                        logger.info(f"      Название кластера: {detail['cluster_info'].get('title', 'N/A')}")
                        logger.info(f"      Размер кластера: {detail['cluster_info'].get('size', 'N/A')} сообщений")
                
                # Выводим сообщения с similarity >= 0.6
                messages_above_06 = [d for d in messages_above_05 if d['similarity'] >= 0.6]
                if messages_above_06:
                    logger.info(f"\n   📋 СООБЩЕНИЯ С SIMILARITY >= 0.6 ({len(messages_above_06)} сообщений):")
                    logger.info("   " + "="*76)
                    for idx, detail in enumerate(messages_above_06, 1):
                        logger.info(f"\n   Сообщение #{idx} (similarity={detail['similarity']:.3f}):")
                        logger.info(f"      ID: {detail['message_id']}")
                        logger.info(f"      Текст: {detail['message_text']}")
                        if detail['cluster_info']:
                            logger.info(f"      Ближайший кластер: {detail['cluster_info'].get('cluster_id', 'N/A')}...")
                            logger.info(f"      Название кластера: {detail['cluster_info'].get('title', 'N/A')}")
                            logger.info(f"      Размер кластера: {detail['cluster_info'].get('size', 'N/A')} сообщений")
                
                # Выводим сообщения с similarity >= 0.7
                messages_above_07 = [d for d in messages_above_06 if d['similarity'] >= 0.7]
                if messages_above_07:
                    logger.info(f"\n   📋 СООБЩЕНИЯ С SIMILARITY >= 0.7 ({len(messages_above_07)} сообщений):")
                    logger.info("   " + "="*76)
                    for idx, detail in enumerate(messages_above_07, 1):
                        logger.info(f"\n   Сообщение #{idx} (similarity={detail['similarity']:.3f}):")
                        logger.info(f"      ID: {detail['message_id']}")
                        logger.info(f"      Текст: {detail['message_text']}")
                        if detail['cluster_info']:
                            logger.info(f"      Ближайший кластер: {detail['cluster_info'].get('cluster_id', 'N/A')}...")
                            logger.info(f"      Название кластера: {detail['cluster_info'].get('title', 'N/A')}")
                            logger.info(f"      Размер кластера: {detail['cluster_info'].get('size', 'N/A')} сообщений")
                
                # Показываем примеры сообщений с низким similarity
                low_sim_noise = [(i, s) for i, s in enumerate(noise_to_cluster_similarities) if s < 0.4]
                if low_sim_noise:
                    logger.info(f"\n   ⚠️ Сообщения с низким similarity к кластерам (< 0.4, всего {len(low_sim_noise)}):")
                    sorted_low_sim = sorted(low_sim_noise, key=lambda x: x[1])[:5]
                    for orig_idx, sim in sorted_low_sim:
                        actual_idx = sample_noise_indices[orig_idx]
                        msg_text = single_messages[actual_idx].get('text', '')[:150]
                        logger.info(f"      - sim={sim:.3f}: {msg_text}")
        
        # Итоговые рекомендации
        logger.info("\n" + "="*80)
        logger.info("💡 РЕКОМЕНДАЦИИ")
        logger.info("="*80)
        
        if cluster_pairs_analysis:
            low_sim_pairs = [p for p in cluster_pairs_analysis if p['direct_similarity'] < 0.5]
            if low_sim_pairs:
                logger.info(f"1. ❌ Найдено {len(low_sim_pairs)} кластеров размером 2 с низким similarity (< 0.5)")
                logger.info("   Рекомендация: уменьшить epsilon или увеличить min_cluster_size")
        
        if noise_to_cluster_similarities:
            joinable_count = sum(1 for s in noise_to_cluster_similarities if s >= 0.6)
            if joinable_count > len(noise_to_cluster_similarities) * 0.3:
                logger.info(f"2. ⚠️ {joinable_count} некластеризованных сообщений имеют similarity >= 0.6 к кластерам")
                logger.info("   Рекомендация: уменьшить epsilon для более агрессивной кластеризации")
        
        if pairwise_similarities:
            clusterable_pairs = sum(1 for s in pairwise_similarities if s >= 0.6)
            if clusterable_pairs > len(pairwise_similarities) * 0.2:
                logger.info(f"3. ⚠️ {clusterable_pairs} пар некластеризованных сообщений имеют similarity >= 0.6")
                logger.info("   Рекомендация: уменьшить epsilon или min_cluster_size для объединения")
        
        logger.info("\n✅ Анализ завершён!")
        
    except Exception as e:
        logger.error(f"Ошибка анализа: {e}", exc_info=True)


if __name__ == "__main__":
    asyncio.run(analyze_clustering_quality())

