#!/usr/bin/env python3
"""
Улучшенный гибридный алгоритм кластеризации
"""
import asyncio
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize
from sklearn.cluster import KMeans
from config_utils import get_config
import asyncpg
import uuid
import json
from datetime import datetime

class ImprovedHybridClustering:
    """Улучшенный гибридный алгоритм кластеризации"""
    
    def __init__(self):
        self.embedding_service = None
        
    async def initialize(self):
        """Инициализация сервисов"""
        from pro_mode.embedding_service import embedding_service
        self.embedding_service = embedding_service
        await self.embedding_service.initialize()
    
    async def run_improved_clustering(self, limit: int = 50, time_window_days: int = 7):
        """Запуск улучшенной кластеризации"""
        print("🚀 ЗАПУСК УЛУЧШЕННОЙ ГИБРИДНОЙ КЛАСТЕРИЗАЦИИ")
        print("=" * 60)
        
        if not self.embedding_service:
            await self.initialize()
        
        config = get_config()
        conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
        
        try:
            # Получаем сообщения
            messages = await conn.fetch("""
                SELECT m.id, m.text_content, m.channel_id, m.published_at, c.name as channel_name
                FROM messages m
                LEFT JOIN channels c ON m.channel_id = c.id
                WHERE m.text_content IS NOT NULL 
                AND m.published_at >= NOW() - INTERVAL '7 days'
                ORDER BY m.published_at DESC
                LIMIT 50
            """)
            
            print(f"📊 Обрабатываем {len(messages)} сообщений")
            
            if len(messages) < 2:
                return {'status': 'error', 'message': 'Недостаточно сообщений для кластеризации'}
            
            # Получаем эмбеддинги
            embeddings = []
            messages_data = []
            
            for msg in messages:
                try:
                    embedding = await self.embedding_service.provider.get_embedding(msg['text_content'])
                    embeddings.append(embedding)
                    messages_data.append({
                        'id': msg['id'],
                        'text': msg['text_content'],
                        'channel_id': msg['channel_id'],
                        'channel_name': msg['channel_name'],
                        'published_at': msg['published_at']
                    })
                except Exception as e:
                    print(f"⚠️ Ошибка получения эмбеддинга для сообщения {msg['id']}: {e}")
                    continue
            
            if len(embeddings) < 2:
                return {'status': 'error', 'message': 'Не удалось получить эмбеддинги'}
            
            embeddings_array = np.array(embeddings)
            print(f"📈 Размер эмбеддингов: {embeddings_array.shape}")
            
            # Нормализуем эмбеддинги
            embeddings_normalized = normalize(embeddings_array, norm='l2')
            
            # Вычисляем матрицу сходства
            similarity_matrix = cosine_similarity(embeddings_normalized)
            
            # Анализируем распределение сходства
            similarities = []
            for i in range(len(similarity_matrix)):
                for j in range(i + 1, len(similarity_matrix)):
                    similarities.append(similarity_matrix[i][j])
            
            similarities = np.array(similarities)
            print(f"📊 Статистика сходства:")
            print(f"  Среднее: {similarities.mean():.3f}")
            print(f"  Медиана: {np.median(similarities):.3f}")
            print(f"  Мин: {similarities.min():.3f}")
            print(f"  Макс: {similarities.max():.3f}")
            
            # Адаптивный выбор алгоритма кластеризации
            if similarities.mean() > 0.7:
                print("🔧 Используем строгую кластеризацию (высокое сходство)")
                cluster_labels = await self._strict_clustering(similarity_matrix, messages_data)
            elif similarities.mean() < 0.3:
                print("🔧 Используем мягкую кластеризацию (низкое сходство)")
                cluster_labels = await self._soft_clustering(embeddings_normalized, messages_data)
            else:
                print("🔧 Используем адаптивную кластеризацию (среднее сходство)")
                cluster_labels = await self._adaptive_clustering(similarity_matrix, embeddings_normalized, messages_data)
            
            # Создаем кластеры в БД
            clusters_created = await self._create_clusters_in_db(cluster_labels, messages_data, conn)
            
            return {
                'status': 'ok',
                'clusters_created': clusters_created,
                'messages_processed': len(messages_data),
                'algorithm_used': 'hybrid_improved'
            }
            
        except Exception as e:
            print(f"❌ Ошибка кластеризации: {e}")
            import traceback
            traceback.print_exc()
            return {'status': 'error', 'message': str(e)}
        finally:
            await conn.close()
    
    async def _strict_clustering(self, similarity_matrix, messages_data):
        """Строгая кластеризация для высокого сходства"""
        print("🔧 Строгая кластеризация: используем высокие пороги")
        
        # Используем очень высокие пороги
        thresholds = [0.95, 0.9, 0.85]
        best_clusters = 0
        best_labels = None
        
        for threshold in thresholds:
            labels = [-1] * len(similarity_matrix)
            current_cluster = 0
            
            for i in range(len(similarity_matrix)):
                if labels[i] == -1:
                    labels[i] = current_cluster
                    
                    # Ищем похожие сообщения с высоким порогом
                    for j in range(i + 1, len(similarity_matrix)):
                        if labels[j] == -1 and similarity_matrix[i][j] > threshold:
                            labels[j] = current_cluster
                    
                    current_cluster += 1
            
            n_clusters = len(set(labels))
            if n_clusters > best_clusters:
                best_clusters = n_clusters
                best_labels = labels
        
        print(f"📊 Строгая кластеризация: {best_clusters} кластеров")
        return best_labels
    
    async def _soft_clustering(self, embeddings, messages_data):
        """Мягкая кластеризация для низкого сходства"""
        print("🔧 Мягкая кластеризация: используем K-means")
        
        # Пробуем разное количество кластеров
        n_samples = len(embeddings)
        n_clusters_options = [2, 3, 5, min(10, n_samples // 2)]
        
        best_labels = None
        best_score = -1
        
        for n_clusters in n_clusters_options:
            if n_clusters >= n_samples:
                continue
                
            kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
            labels = kmeans.fit_predict(embeddings)
            
            # Оцениваем качество кластеризации
            score = self._evaluate_clustering_quality(embeddings, labels)
            
            if score > best_score:
                best_score = score
                best_labels = labels
        
        print(f"📊 Мягкая кластеризация: {len(set(best_labels))} кластеров")
        return best_labels
    
    async def _adaptive_clustering(self, similarity_matrix, embeddings, messages_data):
        """Адаптивная кластеризация для среднего сходства"""
        print("🔧 Адаптивная кластеризация: комбинированный подход")
        
        # Сначала пробуем пороговую кластеризацию
        thresholds = [0.8, 0.75, 0.7, 0.65]
        best_threshold = 0.75
        best_clusters = 0
        best_labels = None
        
        for threshold in thresholds:
            labels = [-1] * len(similarity_matrix)
            current_cluster = 0
            
            for i in range(len(similarity_matrix)):
                if labels[i] == -1:
                    labels[i] = current_cluster
                    
                    for j in range(i + 1, len(similarity_matrix)):
                        if labels[j] == -1 and similarity_matrix[i][j] > threshold:
                            labels[j] = current_cluster
                    
                    current_cluster += 1
            
            n_clusters = len(set(labels))
            if n_clusters > best_clusters and n_clusters < len(similarity_matrix) * 0.8:
                best_clusters = n_clusters
                best_labels = labels
                best_threshold = threshold
        
        # Если пороговая кластеризация не дала хороших результатов, используем K-means
        if best_clusters < 2:
            print("🔧 Переключаемся на K-means")
            kmeans = KMeans(n_clusters=min(5, len(embeddings) // 2), random_state=42)
            best_labels = kmeans.fit_predict(embeddings)
        
        print(f"📊 Адаптивная кластеризация: {len(set(best_labels))} кластеров (порог: {best_threshold})")
        return best_labels
    
    def _evaluate_clustering_quality(self, embeddings, labels):
        """Оценка качества кластеризации"""
        try:
            from sklearn.metrics import silhouette_score
            if len(set(labels)) > 1:
                return silhouette_score(embeddings, labels)
            return 0
        except:
            return 0
    
    async def _create_clusters_in_db(self, cluster_labels, messages_data, conn):
        """Создание кластеров в БД"""
        print("💾 Создание кластеров в БД")
        
        # Группируем сообщения по кластерам
        clusters = {}
        for i, label in enumerate(cluster_labels):
            if label not in clusters:
                clusters[label] = []
            clusters[label].append(messages_data[i])
        
        clusters_created = 0
        
        for label, messages in clusters.items():
            if len(messages) < 2:  # Пропускаем одиночные сообщения
                continue
                
            cluster_id = str(uuid.uuid4())
            
            # Создаем кластер
            first_msg = messages[0]
            title = await self._generate_improved_title(messages)
            
            await conn.execute("""
                INSERT INTO dedup_clusters (cluster_id, title, summary, created_at, stats)
                VALUES ($1, $2, $3, $4, $5::jsonb)
            """, cluster_id, title, first_msg['text'][:500], first_msg['published_at'], json.dumps({
                'message_count': len(messages),
                'channel_count': len(set(msg['channel_id'] for msg in messages)),
                'channels': list(set(msg['channel_id'] for msg in messages))
            }))
            
            # Добавляем сообщения в кластер
            for i, msg in enumerate(messages):
                await conn.execute("""
                    INSERT INTO cluster_messages (cluster_id, message_id, similarity_score, is_primary)
                    VALUES ($1, $2, $3, $4)
                    ON CONFLICT (cluster_id, message_id) DO NOTHING
                """, cluster_id, msg['id'], 1.0 if i == 0 else 0.85, i == 0)
            
            clusters_created += 1
        
        print(f"✅ Создано {clusters_created} кластеров")
        return clusters_created
    
    async def _generate_improved_title(self, messages):
        """Улучшенная генерация заголовка"""
        import re
        from collections import Counter
        
        # Извлекаем ключевые фразы
        all_phrases = []
        for msg in messages:
            text = msg['text']
            # Ищем имена собственные
            proper_nouns = re.findall(r'\b[А-ЯЁ][а-яё]+\b', text)
            # Ищем термины в кавычках
            quoted_terms = re.findall(r'«([^»]+)»', text)
            # Ищем аббревиатуры
            abbreviations = re.findall(r'\b[А-ЯЁ]{2,}\b', text)
            
            all_phrases.extend(proper_nouns + quoted_terms + abbreviations)
        
        if not all_phrases:
            return messages[0]['text'][:50] + "..."
        
        # Подсчитываем частоту
        phrase_freq = Counter(all_phrases)
        
        # Берем топ-3 фразы
        top_phrases = [phrase for phrase, freq in phrase_freq.most_common(3) 
                      if len(phrase) > 2]
        
        if top_phrases:
            return ' • '.join(top_phrases)
        
        return messages[0]['text'][:50] + "..."

async def main():
    """Основная функция"""
    clustering = ImprovedHybridClustering()
    result = await clustering.run_improved_clustering(limit=50, time_window_days=7)
    print(f"\n🎯 РЕЗУЛЬТАТ: {result}")

if __name__ == "__main__":
    asyncio.run(main())