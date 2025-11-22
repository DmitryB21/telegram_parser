#!/usr/bin/env python3
"""
Диагностика расхождений между тестовыми и реальными результатами кластеризации
"""

import asyncio
import logging
import numpy as np
from typing import List, Dict, Any
from pro_mode.embedding_service import embedding_service
from pro_mode.deduplication_service import clustering_service
from config_utils import get_config
import asyncpg
import json

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def diagnose_clustering_discrepancy():
    """Диагностика расхождений в результатах кластеризации"""
    
    try:
        logger.info("🔍 ДИАГНОСТИКА РАСХОЖДЕНИЙ В КЛАСТЕРИЗАЦИИ")
        logger.info("=" * 60)
        
        # 1. Анализ тестовых данных vs реальных данных
        logger.info("📊 1. Сравнение тестовых и реальных данных")
        
        # Тестовые данные (из test_new_model_clustering.py)
        test_embeddings = await generate_test_embeddings()
        test_similarities = calculate_similarities(test_embeddings)
        
        logger.info(f"Тестовые данные:")
        logger.info(f"  - Количество: {len(test_embeddings)}")
        logger.info(f"  - Размерность: {len(test_embeddings[0])}")
        logger.info(f"  - Средний similarity: {np.mean(test_similarities):.3f}")
        logger.info(f"  - Мин similarity: {np.min(test_similarities):.3f}")
        logger.info(f"  - Макс similarity: {np.max(test_similarities):.3f}")
        
        # Реальные данные из базы
        real_embeddings = await get_real_embeddings()
        if real_embeddings:
            real_similarities = calculate_similarities(real_embeddings)
            
            logger.info(f"Реальные данные:")
            logger.info(f"  - Количество: {len(real_embeddings)}")
            logger.info(f"  - Размерность: {len(real_embeddings[0])}")
            logger.info(f"  - Средний similarity: {np.mean(real_similarities):.3f}")
            logger.info(f"  - Мин similarity: {np.min(real_similarities):.3f}")
            logger.info(f"  - Макс similarity: {np.max(real_similarities):.3f}")
        
        # 2. Анализ параметров кластеризации
        logger.info("\n🔧 2. Анализ параметров кластеризации")
        
        # Проверяем текущие параметры
        config = get_config()
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        # Получаем статистику по кластерам
        cluster_stats = await conn.fetch("""
            SELECT 
                COUNT(*) as total_clusters,
                AVG(cluster_size) as avg_size,
                MIN(cluster_size) as min_size,
                MAX(cluster_size) as max_size
            FROM (
                SELECT dc.cluster_id, COUNT(cm.message_id) as cluster_size
                FROM dedup_clusters dc
                LEFT JOIN cluster_messages cm ON dc.cluster_id = cm.cluster_id
                GROUP BY dc.cluster_id
            ) cluster_sizes
        """)
        
        if cluster_stats:
            stats = cluster_stats[0]
            logger.info(f"Текущие кластеры в БД:")
            logger.info(f"  - Всего кластеров: {stats['total_clusters']}")
            logger.info(f"  - Средний размер: {stats['avg_size']:.1f}")
            logger.info(f"  - Мин размер: {stats['min_size']}")
            logger.info(f"  - Макс размер: {stats['max_size']}")
        
        await conn.close()
        
        # 3. Анализ качества эмбеддингов
        logger.info("\n🎯 3. Анализ качества эмбеддингов")
        
        if real_embeddings:
            # Проверяем распределение эмбеддингов
            embeddings_array = np.array(real_embeddings)
            
            # Нормализация
            norms = np.linalg.norm(embeddings_array, axis=1)
            logger.info(f"Нормализация эмбеддингов:")
            logger.info(f"  - Средняя норма: {np.mean(norms):.3f}")
            logger.info(f"  - Мин норма: {np.min(norms):.3f}")
            logger.info(f"  - Макс норма: {np.max(norms):.3f}")
            logger.info(f"  - Стандартное отклонение: {np.std(norms):.3f}")
            
            # Проверяем на вырожденность
            cov_matrix = np.cov(embeddings_array.T)
            eigenvals = np.linalg.eigvals(cov_matrix)
            eigenvals = np.real(eigenvals)
            eigenvals = np.sort(eigenvals)[::-1]
            
            # Количество значимых компонент (объясняющих 95% дисперсии)
            cumsum = np.cumsum(eigenvals) / np.sum(eigenvals)
            n_significant = np.argmax(cumsum >= 0.95) + 1
            
            logger.info(f"Анализ вырожденности:")
            logger.info(f"  - Размерность: {len(eigenvals)}")
            logger.info(f"  - Значимых компонент (95%): {n_significant}")
            logger.info(f"  - Соотношение: {n_significant/len(eigenvals):.2%}")
            
            if n_significant < len(eigenvals) * 0.5:
                logger.warning("⚠️ Эмбеддинги могут быть вырожденными!")
        
        # 4. Анализ алгоритма кластеризации
        logger.info("\n🔬 4. Анализ алгоритма кластеризации")
        
        # Проверяем параметры HDBSCAN
        logger.info("Параметры HDBSCAN в реальном алгоритме:")
        logger.info("  - min_cluster_size: 3 (по умолчанию)")
        logger.info("  - min_samples: 3")
        logger.info("  - cluster_selection_epsilon: 0.1")
        logger.info("  - alpha: 1.0")
        logger.info("  - leaf_size: 10")
        
        # 5. Возможные причины расхождений
        logger.info("\n❓ 5. Возможные причины расхождений:")
        
        logger.info("a) Размер данных:")
        logger.info("  - Тест: 50 сообщений")
        logger.info("  - Реальность: 215+ сообщений")
        logger.info("  - Влияние: HDBSCAN чувствителен к размеру данных")
        
        logger.info("b) Качество данных:")
        logger.info("  - Тест: синтетические данные с четкими группами")
        logger.info("  - Реальность: реальные новости с перекрывающимися темами")
        logger.info("  - Влияние: сложнее найти четкие границы кластеров")
        
        logger.info("c) Параметры PCA:")
        logger.info("  - Тест: без PCA или с оптимальными параметрами")
        logger.info("  - Реальность: PCA с 50 компонентами")
        logger.info("  - Влияние: потеря информации при сжатии")
        
        logger.info("d) Временное окно:")
        logger.info("  - Тест: все данные")
        logger.info("  - Реальность: фильтрация по времени")
        logger.info("  - Влияние: может исключать релевантные сообщения")
        
        # 6. Рекомендации
        logger.info("\n💡 6. Рекомендации для улучшения:")
        
        logger.info("1. Адаптивные параметры:")
        logger.info("  - Уменьшить min_cluster_size до 2")
        logger.info("  - Увеличить cluster_selection_epsilon до 0.2-0.3")
        logger.info("  - Уменьшить alpha до 0.5-0.7")
        
        logger.info("2. Улучшение PCA:")
        logger.info("  - Увеличить количество компонент до 100-150")
        logger.info("  - Использовать адаптивный выбор компонент")
        
        logger.info("3. Предобработка данных:")
        logger.info("  - Стандартизация эмбеддингов")
        logger.info("  - Фильтрация выбросов")
        
        logger.info("4. Альтернативные алгоритмы:")
        logger.info("  - DBSCAN с адаптивным eps")
        logger.info("  - K-means с оптимальным k")
        logger.info("  - Иерархическая кластеризация")
        
        logger.info("5. Валидация результатов:")
        logger.info("  - Метрики качества кластеризации")
        logger.info("  - Анализ размеров кластеров")
        logger.info("  - Проверка семантической связности")
        
        logger.info("\n✅ Диагностика завершена!")
        
    except Exception as e:
        logger.error(f"❌ Ошибка диагностики: {e}")
        import traceback
        traceback.print_exc()

async def generate_test_embeddings() -> List[List[float]]:
    """Генерируем тестовые эмбеддинги как в тесте"""
    try:
        # Создаем тестовые тексты
        test_texts = [
            "Россия и США обсуждают санкции",
            "США вводят новые санкции против России", 
            "Санкции США против России ужесточаются",
            "Путин встретился с Трампом",
            "Встреча Путина и Трампа в Хельсинки",
            "Переговоры Путина с Трампом прошли успешно",
            "Криптовалюта Bitcoin растет",
            "Bitcoin достиг новых максимумов",
            "Курс Bitcoin превысил $50,000",
            "Технологии искусственного интеллекта развиваются",
            "ИИ помогает в медицине",
            "Машинное обучение в здравоохранении"
        ]
        
        # Генерируем эмбеддинги
        embeddings = []
        for text in test_texts:
            embedding = await embedding_service.get_embedding(text)
            embeddings.append(embedding)
        
        return embeddings
        
    except Exception as e:
        logger.error(f"Ошибка генерации тестовых эмбеддингов: {e}")
        return []

async def get_real_embeddings() -> List[List[float]]:
    """Получаем реальные эмбеддинги из базы"""
    try:
        config = get_config()
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        # Получаем эмбеддинги
        rows = await conn.fetch("""
            SELECT embedding_vector 
            FROM embeddings 
            ORDER BY created_at DESC 
            LIMIT 100
        """)
        
        embeddings = []
        for row in rows:
            if row['embedding_vector']:
                embeddings.append(row['embedding_vector'])
        
        await conn.close()
        return embeddings
        
    except Exception as e:
        logger.error(f"Ошибка получения реальных эмбеддингов: {e}")
        return []

def calculate_similarities(embeddings: List[List[float]]) -> List[float]:
    """Вычисляем similarities между эмбеддингами"""
    if len(embeddings) < 2:
        return []
    
    similarities = []
    embeddings_array = np.array(embeddings)
    
    for i in range(len(embeddings)):
        for j in range(i + 1, len(embeddings)):
            # Косинусное сходство
            dot_product = np.dot(embeddings_array[i], embeddings_array[j])
            norm_i = np.linalg.norm(embeddings_array[i])
            norm_j = np.linalg.norm(embeddings_array[j])
            
            if norm_i > 0 and norm_j > 0:
                similarity = dot_product / (norm_i * norm_j)
                similarities.append(similarity)
    
    return similarities

if __name__ == "__main__":
    asyncio.run(diagnose_clustering_discrepancy())
