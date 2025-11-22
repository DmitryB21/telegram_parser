#!/usr/bin/env python3
"""
Улучшенный алгоритм кластеризации с множественными стратегиями
"""

import asyncio
import logging
import numpy as np
from typing import Dict, List, Any, Tuple
from sklearn.cluster import KMeans, DBSCAN, AgglomerativeClustering
from sklearn.metrics import silhouette_score
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
import hdbscan

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class ImprovedClusteringAlgorithm:
    """Улучшенный алгоритм кластеризации с множественными стратегиями"""
    
    def __init__(self):
        self.embedding_dim = 384  # Размерность новой модели
        
    async def cluster_messages(self, embeddings: List[List[float]], texts: List[str], 
                             min_cluster_size: int = 3, max_clusters: int = 50) -> Dict[str, Any]:
        """Улучшенная кластеризация с множественными стратегиями"""
        
        try:
            logger.info("🚀 Запуск улучшенной кластеризации")
            logger.info(f"📊 Обрабатываем {len(embeddings)} сообщений")
            
            # Подготовка данных
            embeddings_array = np.array(embeddings)
            n_samples, n_features = embeddings_array.shape
            
            logger.info(f"📊 Размерность данных: {n_samples} x {n_features}")
            
            # 1. Предобработка данных
            logger.info("🔧 Предобработка данных...")
            
            # Стандартизация
            scaler = StandardScaler()
            embeddings_scaled = scaler.fit_transform(embeddings_array)
            
            # PCA сжатие (адаптивное)
            pca_components = min(50, n_features - 1, n_samples - 1)
            if pca_components < n_features:
                pca = PCA(n_components=pca_components, random_state=42)
                embeddings_reduced = pca.fit_transform(embeddings_scaled)
                explained_variance = np.sum(pca.explained_variance_ratio_)
                logger.info(f"📉 PCA: {n_features} -> {pca_components} (объясняет {explained_variance:.2%} дисперсии)")
            else:
                embeddings_reduced = embeddings_scaled
                explained_variance = 1.0
            
            # 2. Множественные стратегии кластеризации
            strategies = [
                ("HDBSCAN_aggressive", self._hdbscan_aggressive),
                ("HDBSCAN_conservative", self._hdbscan_conservative),
                ("DBSCAN", self._dbscan_clustering),
                ("KMeans_adaptive", self._kmeans_adaptive),
                ("Agglomerative", self._agglomerative_clustering)
            ]
            
            best_result = None
            best_score = -1
            best_strategy = None
            
            logger.info("🎯 Тестируем различные стратегии кластеризации...")
            
            for strategy_name, strategy_func in strategies:
                try:
                    logger.info(f"  🔍 Тестируем {strategy_name}...")
                    
                    result = await strategy_func(
                        embeddings_reduced, 
                        min_cluster_size, 
                        max_clusters
                    )
                    
                    if result and result['n_clusters'] > 0:
                        # Оцениваем качество
                        score = self._evaluate_clustering_quality(
                            embeddings_reduced, 
                            result['labels'], 
                            result['n_clusters']
                        )
                        
                        logger.info(f"    ✅ {strategy_name}: {result['n_clusters']} кластеров, score: {score:.3f}")
                        
                        if score > best_score:
                            best_score = score
                            best_result = result
                            best_strategy = strategy_name
                    else:
                        logger.warning(f"    ❌ {strategy_name}: не создал кластеров")
                        
                except Exception as e:
                    logger.warning(f"    ❌ {strategy_name}: ошибка - {e}")
                    continue
            
            if not best_result:
                logger.error("❌ Все стратегии кластеризации не сработали")
                return self._create_single_clusters(len(embeddings))
            
            logger.info(f"🏆 Лучшая стратегия: {best_strategy} (score: {best_score:.3f})")
            
            # 3. Постобработка результатов
            final_result = self._postprocess_clusters(
                best_result, 
                texts, 
                embeddings_reduced,
                explained_variance
            )
            
            logger.info(f"✅ Кластеризация завершена: {final_result['n_clusters']} кластеров")
            
            return final_result
            
        except Exception as e:
            logger.error(f"❌ Ошибка кластеризации: {e}")
            import traceback
            traceback.print_exc()
            return self._create_single_clusters(len(embeddings))
    
    def _hdbscan_aggressive(self, embeddings: np.ndarray, min_cluster_size: int, max_clusters: int) -> Dict:
        """Агрессивная HDBSCAN кластеризация"""
        try:
            clusterer = hdbscan.HDBSCAN(
                min_cluster_size=max(2, min_cluster_size // 2),
                min_samples=max(2, min_cluster_size // 3),
                metric='euclidean',
                cluster_selection_epsilon=0.05,  # Более агрессивное разделение
                cluster_selection_method='eom',
                alpha=0.5,  # Менее консервативное объединение
                leaf_size=5
            )
            
            labels = clusterer.fit_predict(embeddings)
            n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
            n_noise = list(labels).count(-1)
            
            return {
                'labels': labels,
                'n_clusters': n_clusters,
                'n_noise': n_noise,
                'method': 'HDBSCAN_aggressive'
            }
        except Exception as e:
            logger.warning(f"HDBSCAN aggressive failed: {e}")
            return None
    
    def _hdbscan_conservative(self, embeddings: np.ndarray, min_cluster_size: int, max_clusters: int) -> Dict:
        """Консервативная HDBSCAN кластеризация"""
        try:
            clusterer = hdbscan.HDBSCAN(
                min_cluster_size=max(3, min_cluster_size),
                min_samples=max(3, min_cluster_size),
                metric='euclidean',
                cluster_selection_epsilon=0.2,  # Более консервативное разделение
                cluster_selection_method='eom',
                alpha=1.5,  # Более консервативное объединение
                leaf_size=20
            )
            
            labels = clusterer.fit_predict(embeddings)
            n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
            n_noise = list(labels).count(-1)
            
            return {
                'labels': labels,
                'n_clusters': n_clusters,
                'n_noise': n_noise,
                'method': 'HDBSCAN_conservative'
            }
        except Exception as e:
            logger.warning(f"HDBSCAN conservative failed: {e}")
            return None
    
    def _dbscan_clustering(self, embeddings: np.ndarray, min_cluster_size: int, max_clusters: int) -> Dict:
        """DBSCAN кластеризация"""
        try:
            # Адаптивный выбор eps
            from sklearn.neighbors import NearestNeighbors
            nbrs = NearestNeighbors(n_neighbors=min_cluster_size).fit(embeddings)
            distances, indices = nbrs.kneighbors(embeddings)
            distances = np.sort(distances[:, min_cluster_size-1], axis=0)
            
            # Используем "локоть" для выбора eps
            eps = distances[int(len(distances) * 0.1)]  # 10-й процентиль
            
            clusterer = DBSCAN(eps=eps, min_samples=min_cluster_size)
            labels = clusterer.fit_predict(embeddings)
            
            n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
            n_noise = list(labels).count(-1)
            
            return {
                'labels': labels,
                'n_clusters': n_clusters,
                'n_noise': n_noise,
                'method': 'DBSCAN'
            }
        except Exception as e:
            logger.warning(f"DBSCAN failed: {e}")
            return None
    
    def _kmeans_adaptive(self, embeddings: np.ndarray, min_cluster_size: int, max_clusters: int) -> Dict:
        """Адаптивная K-means кластеризация"""
        try:
            # Определяем оптимальное количество кластеров
            n_samples = len(embeddings)
            max_k = min(max_clusters, n_samples // min_cluster_size)
            
            if max_k < 2:
                return None
            
            # Тестируем разное количество кластеров
            best_k = 2
            best_score = -1
            
            for k in range(2, max_k + 1):
                try:
                    kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
                    labels = kmeans.fit_predict(embeddings)
                    
                    if len(set(labels)) > 1:
                        score = silhouette_score(embeddings, labels)
                        if score > best_score:
                            best_score = score
                            best_k = k
                except:
                    continue
            
            # Финальная кластеризация
            kmeans = KMeans(n_clusters=best_k, random_state=42, n_init=10)
            labels = kmeans.fit_predict(embeddings)
            
            return {
                'labels': labels,
                'n_clusters': best_k,
                'n_noise': 0,
                'method': 'KMeans_adaptive'
            }
        except Exception as e:
            logger.warning(f"KMeans adaptive failed: {e}")
            return None
    
    def _agglomerative_clustering(self, embeddings: np.ndarray, min_cluster_size: int, max_clusters: int) -> Dict:
        """Иерархическая кластеризация"""
        try:
            n_samples = len(embeddings)
            max_k = min(max_clusters, n_samples // min_cluster_size)
            
            if max_k < 2:
                return None
            
            # Тестируем разное количество кластеров
            best_k = 2
            best_score = -1
            
            for k in range(2, max_k + 1):
                try:
                    clusterer = AgglomerativeClustering(n_clusters=k)
                    labels = clusterer.fit_predict(embeddings)
                    
                    if len(set(labels)) > 1:
                        score = silhouette_score(embeddings, labels)
                        if score > best_score:
                            best_score = score
                            best_k = k
                except:
                    continue
            
            # Финальная кластеризация
            clusterer = AgglomerativeClustering(n_clusters=best_k)
            labels = clusterer.fit_predict(embeddings)
            
            return {
                'labels': labels,
                'n_clusters': best_k,
                'n_noise': 0,
                'method': 'Agglomerative'
            }
        except Exception as e:
            logger.warning(f"Agglomerative clustering failed: {e}")
            return None
    
    def _evaluate_clustering_quality(self, embeddings: np.ndarray, labels: np.ndarray, n_clusters: int) -> float:
        """Оценка качества кластеризации"""
        try:
            if n_clusters < 2:
                return 0.0
            
            # Silhouette score
            silhouette = silhouette_score(embeddings, labels)
            
            # Размеры кластеров
            cluster_sizes = [list(labels).count(i) for i in range(n_clusters)]
            size_variance = np.var(cluster_sizes)
            size_penalty = 1.0 / (1.0 + size_variance / 100.0)  # Штраф за неравномерность
            
            # Количество кластеров (предпочитаем больше кластеров)
            cluster_bonus = min(1.0, n_clusters / 20.0)  # Бонус до 20 кластеров
            
            # Итоговый score
            final_score = silhouette * size_penalty * cluster_bonus
            
            return final_score
            
        except Exception as e:
            logger.warning(f"Quality evaluation failed: {e}")
            return 0.0
    
    def _postprocess_clusters(self, result: Dict, texts: List[str], embeddings: np.ndarray, 
                            explained_variance: float) -> Dict[str, Any]:
        """Постобработка результатов кластеризации"""
        
        labels = result['labels']
        n_clusters = result['n_clusters']
        n_noise = result['n_noise']
        method = result['method']
        
        # Группируем сообщения по кластерам
        clusters = {}
        for i, (text, label) in enumerate(zip(texts, labels)):
            if label not in clusters:
                clusters[label] = []
            clusters[label].append({
                'text': text,
                'index': i,
                'embedding': embeddings[i].tolist()
            })
        
        # Создаем финальный результат
        final_result = {
            'n_clusters': n_clusters,
            'n_noise': n_noise,
            'method': method,
            'explained_variance': explained_variance,
            'clusters': clusters,
            'metrics': {
                'silhouette_score': self._evaluate_clustering_quality(embeddings, labels, n_clusters),
                'cluster_size_distribution': {str(len(cluster)): 1 for cluster in clusters.values()},
                'avg_cluster_size': len(texts) / n_clusters if n_clusters > 0 else 0
            }
        }
        
        return final_result
    
    def _create_single_clusters(self, n_messages: int) -> Dict[str, Any]:
        """Создание одиночных кластеров как fallback"""
        logger.warning("Создаем одиночные кластеры как fallback")
        
        return {
            'n_clusters': n_messages,
            'n_noise': 0,
            'method': 'single_clusters',
            'explained_variance': 1.0,
            'clusters': {i: [{'text': f'Message {i}', 'index': i}] for i in range(n_messages)},
            'metrics': {
                'silhouette_score': 0.0,
                'cluster_size_distribution': {'1': n_messages},
                'avg_cluster_size': 1.0
            }
        }

# Тестирование
async def test_improved_clustering():
    """Тест улучшенного алгоритма кластеризации"""
    try:
        logger.info("🧪 Тестирование улучшенного алгоритма кластеризации")
        
        # Создаем тестовые данные
        np.random.seed(42)
        n_samples = 100
        n_features = 384
        
        # Создаем 5 различных групп данных
        embeddings = []
        texts = []
        
        for group in range(5):
            # Центр группы
            center = np.random.randn(n_features)
            
            # Создаем 20 точек вокруг центра
            for _ in range(20):
                point = center + np.random.randn(n_features) * 0.5
                embeddings.append(point.tolist())
                texts.append(f"Group {group} message {_}")
        
        # Тестируем алгоритм
        algorithm = ImprovedClusteringAlgorithm()
        result = await algorithm.cluster_messages(
            embeddings=embeddings,
            texts=texts,
            min_cluster_size=3,
            max_clusters=20
        )
        
        logger.info(f"✅ Результат тестирования:")
        logger.info(f"  - Кластеров: {result['n_clusters']}")
        logger.info(f"  - Метод: {result['method']}")
        logger.info(f"  - Silhouette score: {result['metrics']['silhouette_score']:.3f}")
        logger.info(f"  - Средний размер кластера: {result['metrics']['avg_cluster_size']:.1f}")
        
        return result
        
    except Exception as e:
        logger.error(f"❌ Ошибка тестирования: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_improved_clustering())