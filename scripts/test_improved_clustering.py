#!/usr/bin/env python3
"""
Тестирование улучшенной кластеризации
"""

import asyncio
import logging
from pro_mode.deduplication_service import clustering_service

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def test_improved_clustering():
    """Тестирование улучшенной кластеризации"""
    
    try:
        logger.info("🧪 ТЕСТИРОВАНИЕ УЛУЧШЕННОЙ КЛАСТЕРИЗАЦИИ")
        logger.info("=" * 50)
        
        # Параметры для тестирования
        test_params = [
            {
                "name": "Консервативные параметры",
                "limit": 100,
                "min_cluster_size": 3,
                "pca_dimensions": 50,
                "time_window_days": 7
            },
            {
                "name": "Оптимизированные параметры",
                "limit": 200,
                "min_cluster_size": 2,
                "pca_dimensions": 100,
                "time_window_days": 14
            },
            {
                "name": "Агрессивные параметры",
                "limit": 300,
                "min_cluster_size": 2,
                "pca_dimensions": 150,
                "time_window_days": 30
            }
        ]
        
        results = []
        
        for i, params in enumerate(test_params, 1):
            logger.info(f"\n🔬 Тест {i}: {params['name']}")
            logger.info("-" * 40)
            
            try:
                # Запускаем кластеризацию
                result = await clustering_service.run_clustering(
                    limit=params['limit'],
                    min_cluster_size=params['min_cluster_size'],
                    pca_dimensions=params['pca_dimensions'],
                    time_window_days=params['time_window_days']
                )
                
                if result.get('status') == 'ok':
                    clusters_created = result.get('clusters_created', 0)
                    messages_processed = result.get('messages_processed', 0)
                    noise_messages = result.get('noise_messages', 0)
                    
                    # Вычисляем метрики
                    avg_cluster_size = messages_processed / clusters_created if clusters_created > 0 else 0
                    clustering_ratio = (messages_processed - noise_messages) / messages_processed if messages_processed > 0 else 0
                    
                    logger.info(f"✅ Результаты:")
                    logger.info(f"  - Создано кластеров: {clusters_created}")
                    logger.info(f"  - Обработано сообщений: {messages_processed}")
                    logger.info(f"  - Шумовых сообщений: {noise_messages}")
                    logger.info(f"  - Средний размер кластера: {avg_cluster_size:.1f}")
                    logger.info(f"  - Коэффициент кластеризации: {clustering_ratio:.2%}")
                    
                    # Метрики качества
                    metrics = result.get('metrics', {})
                    if metrics:
                        silhouette = metrics.get('silhouette_score', 0)
                        pca_variance = metrics.get('pca_variance_explained', 0)
                        logger.info(f"  - Silhouette score: {silhouette:.3f}")
                        logger.info(f"  - PCA variance: {pca_variance:.2%}")
                    
                    # Оценка качества
                    quality_score = 0
                    if clusters_created >= 5:
                        quality_score += 2
                    if clusters_created >= 10:
                        quality_score += 2
                    if avg_cluster_size >= 3 and avg_cluster_size <= 15:
                        quality_score += 2
                    if clustering_ratio >= 0.8:
                        quality_score += 2
                    if silhouette >= 0.3:
                        quality_score += 2
                    
                    quality_level = "Отличное" if quality_score >= 8 else "Хорошее" if quality_score >= 6 else "Удовлетворительное" if quality_score >= 4 else "Плохое"
                    logger.info(f"  - Качество кластеризации: {quality_level} ({quality_score}/10)")
                    
                    results.append({
                        'name': params['name'],
                        'clusters_created': clusters_created,
                        'messages_processed': messages_processed,
                        'avg_cluster_size': avg_cluster_size,
                        'clustering_ratio': clustering_ratio,
                        'silhouette_score': silhouette,
                        'quality_score': quality_score,
                        'quality_level': quality_level
                    })
                    
                else:
                    logger.error(f"❌ Ошибка кластеризации: {result.get('message', 'Unknown error')}")
                    results.append({
                        'name': params['name'],
                        'error': result.get('message', 'Unknown error')
                    })
                    
            except Exception as e:
                logger.error(f"❌ Ошибка теста: {e}")
                results.append({
                    'name': params['name'],
                    'error': str(e)
                })
        
        # Итоговый анализ
        logger.info(f"\n📊 ИТОГОВЫЙ АНАЛИЗ")
        logger.info("=" * 50)
        
        successful_tests = [r for r in results if 'error' not in r]
        
        if successful_tests:
            logger.info("✅ Успешные тесты:")
            for result in successful_tests:
                logger.info(f"  {result['name']}:")
                logger.info(f"    - Кластеров: {result['clusters_created']}")
                logger.info(f"    - Средний размер: {result['avg_cluster_size']:.1f}")
                logger.info(f"    - Качество: {result['quality_level']} ({result['quality_score']}/10)")
            
            # Находим лучший результат
            best_result = max(successful_tests, key=lambda x: x['quality_score'])
            logger.info(f"\n🏆 Лучший результат: {best_result['name']}")
            logger.info(f"  - Качество: {best_result['quality_level']} ({best_result['quality_score']}/10)")
            logger.info(f"  - Кластеров: {best_result['clusters_created']}")
            logger.info(f"  - Средний размер: {best_result['avg_cluster_size']:.1f}")
            
            # Рекомендации
            logger.info(f"\n💡 РЕКОМЕНДАЦИИ:")
            if best_result['quality_score'] >= 8:
                logger.info("✅ Отличное качество! Рекомендуется использовать эти параметры")
            elif best_result['quality_score'] >= 6:
                logger.info("✅ Хорошее качество! Можно использовать с небольшими доработками")
            elif best_result['quality_score'] >= 4:
                logger.info("⚠️ Удовлетворительное качество. Рекомендуется дополнительная настройка")
            else:
                logger.info("❌ Плохое качество. Требуется серьезная доработка алгоритма")
        
        failed_tests = [r for r in results if 'error' in r]
        if failed_tests:
            logger.warning(f"\n❌ Неудачные тесты:")
            for result in failed_tests:
                logger.warning(f"  {result['name']}: {result['error']}")
        
        logger.info(f"\n✅ Тестирование завершено!")
        logger.info(f"Успешных тестов: {len(successful_tests)}/{len(results)}")
        
    except Exception as e:
        logger.error(f"❌ Ошибка тестирования: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_improved_clustering())