#!/usr/bin/env python3
"""
Ультра-строгий алгоритм кластеризации для решения проблем с sbert_large_nlu_ru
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
import re
from collections import Counter

class UltraStrictClustering:
    """Ультра-строгий алгоритм кластеризации"""
    
    def __init__(self):
        self.embedding_service = None
        
    async def initialize(self):
        """Инициализация сервисов"""
        from pro_mode.embedding_service import embedding_service
        self.embedding_service = embedding_service
        await self.embedding_service.initialize()
    
    async def run_ultra_strict_clustering(self, limit: int = 100):
        """Запуск ультра-строгой кластеризации"""
        print("🚀 ЗАПУСК УЛЬТРА-СТРОГОЙ КЛАСТЕРИЗАЦИИ")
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
                LIMIT $1
            """, limit)
            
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
            
            # Ультра-строгая кластеризация
            cluster_labels = await self._ultra_strict_clustering(similarity_matrix, messages_data)
            
            # Создаем кластеры в БД
            clusters_created = await self._create_clusters_in_db(cluster_labels, messages_data, conn)
            
            return {
                'status': 'ok',
                'clusters_created': clusters_created,
                'messages_processed': len(messages_data),
                'algorithm_used': 'ultra_strict'
            }
            
        except Exception as e:
            print(f"❌ Ошибка кластеризации: {e}")
            import traceback
            traceback.print_exc()
            return {'status': 'error', 'message': str(e)}
        finally:
            await conn.close()
    
    async def _ultra_strict_clustering(self, similarity_matrix, messages_data):
        """Ультра-строгая кластеризация с дополнительными фильтрами"""
        print("🔧 Ультра-строгая кластеризация с дополнительными фильтрами")
        
        # Используем очень высокие пороги
        thresholds = [0.98, 0.95, 0.92, 0.9, 0.88, 0.85]
        best_clusters = 0
        best_labels = None
        best_threshold = 0.95
        
        for threshold in thresholds:
            labels = [-1] * len(similarity_matrix)
            current_cluster = 0
            
            for i in range(len(similarity_matrix)):
                if labels[i] == -1:
                    labels[i] = current_cluster
                    
                    # Ищем похожие сообщения с очень высоким порогом
                    for j in range(i + 1, len(similarity_matrix)):
                        if labels[j] == -1 and similarity_matrix[i][j] > threshold:
                            # Дополнительная проверка: сообщения должны быть из похожих каналов
                            if self._are_channels_similar(messages_data[i]['channel_name'], messages_data[j]['channel_name']):
                                labels[j] = current_cluster
                    
                    current_cluster += 1
            
            n_clusters = len(set(labels))
            multi_clusters = sum(1 for label in set(labels) if list(labels).count(label) > 1)
            
            print(f"  Порог {threshold}: {n_clusters} кластеров, {multi_clusters} многоэлементных")
            
            # Выбираем порог с лучшим балансом
            if multi_clusters > best_clusters:
                best_clusters = multi_clusters
                best_labels = labels
                best_threshold = threshold
        
        print(f"📊 Ультра-строгая кластеризация: {len(set(best_labels))} кластеров (порог: {best_threshold})")
        return best_labels
    
    def _are_channels_similar(self, channel1, channel2):
        """Проверка схожести каналов"""
        if not channel1 or not channel2:
            return True
        
        # Группируем каналы по типам
        news_channels = ['ТАСС', 'RT на русском', 'Meduza', 'Baza']
        tech_channels = ['Яндекс', 'SouthFront']
        
        channel1_type = None
        channel2_type = None
        
        for channel in news_channels:
            if channel in channel1:
                channel1_type = 'news'
            if channel in channel2:
                channel2_type = 'news'
        
        for channel in tech_channels:
            if channel in channel1:
                channel1_type = 'tech'
            if channel in channel2:
                channel2_type = 'tech'
        
        # Если тип не определен, считаем совместимыми
        if not channel1_type or not channel2_type:
            return True
        
        # Каналы одного типа считаем совместимыми
        return channel1_type == channel2_type
    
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
            title = await self._generate_ultra_improved_title(messages)
            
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
                """, cluster_id, msg['id'], 1.0 if i == 0 else 0.95, i == 0)
            
            clusters_created += 1
        
        print(f"✅ Создано {clusters_created} кластеров")
        return clusters_created
    
    async def _generate_ultra_improved_title(self, messages):
        """Ультра-улучшенная генерация заголовка"""
        import re
        from collections import Counter
        
        # Извлекаем ключевые фразы
        all_phrases = []
        for msg in messages:
            text = msg['text']
            
            # Ищем имена собственные (с заглавной буквы)
            proper_nouns = re.findall(r'\b[А-ЯЁ][а-яё]+\b', text)
            
            # Ищем важные термины в кавычках
            quoted_terms = re.findall(r'«([^»]+)»', text)
            
            # Ищем технические термины и аббревиатуры
            tech_terms = re.findall(r'\b[А-ЯЁ]{2,}\b', text)
            
            # Ищем географические названия
            geo_terms = re.findall(r'\b(?:Россия|Украина|США|ЕС|НАТО|Москва|Киев|Вашингтон|Брюссель|Париж|Берлин|Лондон|Токио|Пекин|Донбасс|Крым|Севастополь)\b', text)
            
            # Ищем важные события
            event_terms = re.findall(r'\b(?:взрыв|атака|удар|встреча|переговоры|саммит|конференция|выборы|референдум)\b', text)
            
            all_phrases.extend(proper_nouns + quoted_terms + tech_terms + geo_terms + event_terms)
        
        if not all_phrases:
            return messages[0]['text'][:50] + "..."
        
        # Подсчитываем частоту
        phrase_freq = Counter(all_phrases)
        
        # Исключаем слишком общие слова
        common_words = {'это', 'что', 'как', 'для', 'был', 'была', 'было', 'были', 'или', 'вот', 'все', 'быть', 'год', 'день', 'время', 'место', 'случай', 'ситуация'}
        
        # Берем топ-3 фразы, исключая общие слова
        top_phrases = [phrase for phrase, freq in phrase_freq.most_common(10) 
                      if len(phrase) > 2 and phrase.lower() not in common_words]
        
        if top_phrases:
            return ' • '.join(top_phrases[:3])
        
        # Fallback: первые значимые слова
        words = re.findall(r'\b[а-яёА-ЯЁa-zA-Z]{4,}\b', messages[0]['text'])
        return ' '.join(words[:3]) if words else messages[0]['text'][:50] + "..."

async def main():
    """Основная функция"""
    clustering = UltraStrictClustering()
    result = await clustering.run_ultra_strict_clustering(limit=100)
    print(f"\n🎯 РЕЗУЛЬТАТ: {result}")

if __name__ == "__main__":
    asyncio.run(main())
