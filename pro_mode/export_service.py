"""
Сервис для экспорта результатов кластеризации
"""
import asyncio
import asyncpg
import json
import pandas as pd
import os
from typing import Dict, List, Any
from datetime import datetime
from config_utils import get_config
import logging

logger = logging.getLogger(__name__)


class ExportService:
    """Сервис для экспорта результатов кластеризации"""
    
    async def export_clustering_results(self, include_singles: bool = True) -> Dict[str, Any]:
        """
        Экспортировать результаты кластеризации в файлы
        
        Args:
            include_singles: Включить одиночные кластеры, которые были удалены
            
        Returns:
            Dict с путями к файлам и статистикой
        """
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            # Получаем все активные кластеры
            active_clusters = await conn.fetch("""
                SELECT dc.cluster_id, dc.title, dc.summary, dc.primary_topic_id,
                       dc.sentiment_score, dc.created_at, dc.updated_at,
                       dc.stats
                FROM dedup_clusters dc
                ORDER BY dc.created_at DESC
            """)
            
            logger.info(f"Найдено {len(active_clusters)} активных кластеров")
            
            # Получаем сообщения для каждого кластера
            clusters_data = []
            for cluster in active_clusters:
                cluster_id = cluster['cluster_id']
                
                # Получаем сообщения кластера
                messages = await conn.fetch("""
                    SELECT m.id as message_id, m.text_content, m.channel_id,
                           c.name as channel_name, m.published_at,
                           cm.similarity_score, cm.is_primary
                    FROM cluster_messages cm
                    JOIN messages m ON cm.message_id = m.id
                    JOIN channels c ON m.channel_id = c.id
                    WHERE cm.cluster_id = $1
                    ORDER BY cm.is_primary DESC, m.published_at ASC
                """, cluster_id)
                
                clusters_data.append({
                    'cluster_id': cluster_id,
                    'title': cluster['title'],
                    'summary': cluster['summary'],
                    'primary_topic_id': cluster['primary_topic_id'],
                    'sentiment_score': float(cluster['sentiment_score']) if cluster['sentiment_score'] else None,
                    'created_at': cluster['created_at'].isoformat() if cluster['created_at'] else None,
                    'updated_at': cluster['updated_at'].isoformat() if cluster['updated_at'] else None,
                    'stats': json.loads(cluster['stats']) if isinstance(cluster['stats'], str) else cluster['stats'],
                    'messages': [
                        {
                            'message_id': msg['message_id'],
                            'text': msg['text_content'][:500] if msg['text_content'] else '',
                            'channel_id': msg['channel_id'],
                            'channel_name': msg['channel_name'],
                            'published_at': msg['published_at'].isoformat() if msg['published_at'] else None,
                            'similarity_score': float(msg['similarity_score']) if msg['similarity_score'] else 0.0,
                            'is_primary': msg['is_primary']
                        }
                        for msg in messages
                    ],
                    'message_count': len(messages)
                })
            
            # Если нужно, получаем одиночные кластеры, которые были удалены
            deleted_singles = []
            if include_singles:
                # Получаем сообщения без кластеров (одиночные)
                single_messages = await conn.fetch("""
                    SELECT m.id as message_id, m.text_content, m.channel_id,
                           c.name as channel_name, m.published_at, e.id as embedding_id
                    FROM messages m
                    JOIN channels c ON m.channel_id = c.id
                    LEFT JOIN embeddings e ON m.id = e.message_id
                    LEFT JOIN cluster_messages cm ON m.id = cm.message_id
                    WHERE cm.message_id IS NULL AND e.message_id IS NOT NULL
                    ORDER BY m.published_at DESC
                """)
                
                for msg in single_messages:
                    deleted_singles.append({
                        'message_id': msg['message_id'],
                        'text': msg['text_content'][:500] if msg['text_content'] else '',
                        'channel_id': msg['channel_id'],
                        'channel_name': msg['channel_name'],
                        'published_at': msg['published_at'].isoformat() if msg['published_at'] else None,
                        'title': 'Одиночное сообщение',
                        'message_count': 1
                    })
                
                logger.info(f"Найдено {len(deleted_singles)} одиночных сообщений без кластеров")
            
            await conn.close()
            
            # Создаем директорию для экспорта
            export_dir = 'artifacts/cluster'
            os.makedirs(export_dir, exist_ok=True)
            
            # 1. Экспорт в Parquet (только статистика кластеров)
            cluster_df = pd.DataFrame([{
                'cluster_id': c['cluster_id'],
                'title': c['title'],
                'summary': c['summary'],
                'primary_topic_id': c['primary_topic_id'],
                'sentiment_score': c['sentiment_score'],
                'message_count': c['message_count'],
                'created_at': c['created_at'],
                'updated_at': c['updated_at']
            } for c in clusters_data])
            
            parquet_path = os.path.join(export_dir, 'clusters.parquet')
            cluster_df.to_parquet(parquet_path, index=False, engine='pyarrow')
            logger.info(f"Экспорт в {parquet_path} завершен")
            
            # 2. Экспорт в JSON (полные данные с сообщениями)
            events_json = {
                'exported_at': datetime.now().isoformat(),
                'metadata': {
                    'total_active_clusters': len(clusters_data),
                    'total_single_messages': len(deleted_singles),
                    'include_singles': include_singles
                },
                'events': clusters_data,
                'single_messages': deleted_singles if include_singles else []
            }
            
            json_path = os.path.join(export_dir, 'events.json')
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(events_json, f, ensure_ascii=False, indent=2)
            logger.info(f"Экспорт в {json_path} завершен")
            
            return {
                'status': 'ok',
                'files': {
                    'parquet': parquet_path,
                    'json': json_path
                },
                'stats': {
                    'active_clusters': len(clusters_data),
                    'single_messages': len(deleted_singles),
                    'total_clusters': len(clusters_data)
                }
            }
            
        except Exception as e:
            logger.error(f"Ошибка экспорта результатов кластеризации: {e}")
            raise
    
    async def export_classification_results(self, topic_ids: List[int] = None, 
                                           threshold: float = 0.8) -> Dict[str, Any]:
        """
        Экспортировать результаты классификации в файлы
        
        Args:
            topic_ids: Список ID тем для экспорта (None = все темы)
            threshold: Порог уверенности для фильтрации
            
        Returns:
            Dict с путями к файлам и статистикой
        """
        try:
            config = get_config()
            conn = await asyncpg.connect(dsn=config['postgresql']['dsn'])
            
            # Получаем темы с сообщениями
            if topic_ids:
                topics = await conn.fetch("""
                    SELECT id, name, description, created_at
                    FROM topics
                    WHERE id = ANY($1)
                    ORDER BY name
                """, topic_ids)
            else:
                topics = await conn.fetch("""
                    SELECT id, name, description, created_at
                    FROM topics
                    ORDER BY name
                """)
            
            # Получаем сообщения по темам
            topics_with_messages = []
            for topic in topics:
                topic_id = topic['id']
                
                # Получаем сообщения данной темы
                messages = await conn.fetch("""
                    SELECT m.id as message_id, m.text_content, m.channel_id,
                           c.name as channel_name, m.published_at,
                           mt.score, mt.method
                    FROM message_topics mt
                    JOIN messages m ON mt.message_id = m.id
                    JOIN channels c ON m.channel_id = c.id
                    WHERE mt.topic_id = $1 AND mt.score >= $2
                    ORDER BY mt.score DESC, m.published_at DESC
                """, topic_id, threshold)
                
                topics_with_messages.append({
                    'topic_id': topic_id,
                    'topic_name': topic['name'],
                    'description': topic['description'],
                    'created_at': topic['created_at'].isoformat() if topic['created_at'] else None,
                    'messages': [
                        {
                            'message_id': msg['message_id'],
                            'text': msg['text_content'][:1000] if msg['text_content'] else '',
                            'channel_id': msg['channel_id'],
                            'channel_name': msg['channel_name'],
                            'published_at': msg['published_at'].isoformat() if msg['published_at'] else None,
                            'score': float(msg['score']) if msg['score'] else 0.0,
                            'method': msg['method']
                        }
                        for msg in messages
                    ],
                    'message_count': len(messages)
                })
            
            # Получаем сообщения без тем
            unclassified_messages = await conn.fetch("""
                SELECT m.id as message_id, m.text_content, m.channel_id,
                       c.name as channel_name, m.published_at
                FROM messages m
                JOIN channels c ON m.channel_id = c.id
                LEFT JOIN message_topics mt ON m.id = mt.message_id
                WHERE mt.message_id IS NULL AND m.text_content IS NOT NULL 
                      AND length(m.text_content) > 0
                ORDER BY m.published_at DESC
                LIMIT 1000
            """)
            
            await conn.close()
            
            # Создаем директорию для экспорта
            export_dir = 'artifacts/classification'
            os.makedirs(export_dir, exist_ok=True)
            
            # 1. Экспорт в Parquet (статистика по темам)
            classification_df = pd.DataFrame([{
                'topic_id': t['topic_id'],
                'topic_name': t['topic_name'],
                'description': t['description'],
                'message_count': t['message_count'],
                'created_at': t['created_at']
            } for t in topics_with_messages])
            
            parquet_path = os.path.join(export_dir, 'classification.parquet')
            classification_df.to_parquet(parquet_path, index=False, engine='pyarrow')
            logger.info(f"Экспорт в {parquet_path} завершен")
            
            # 2. Экспорт в JSON (полные данные с сообщениями и настройками)
            classification_json = {
                'exported_at': datetime.now().isoformat(),
                'settings': {
                    'threshold': threshold,
                    'topics_count': len(topics_with_messages),
                    'unclassified_messages_count': len(unclassified_messages),
                    'topic_ids': topic_ids if topic_ids else None
                },
                'topics': topics_with_messages,
                'unclassified_messages': [
                    {
                        'message_id': msg['message_id'],
                        'text': msg['text_content'][:500] if msg['text_content'] else '',
                        'channel_id': msg['channel_id'],
                        'channel_name': msg['channel_name'],
                        'published_at': msg['published_at'].isoformat() if msg['published_at'] else None
                    }
                    for msg in unclassified_messages
                ]
            }
            
            json_path = os.path.join(export_dir, 'classification.json')
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(classification_json, f, ensure_ascii=False, indent=2)
            logger.info(f"Экспорт в {json_path} завершен")
            
            return {
                'status': 'ok',
                'files': {
                    'parquet': parquet_path,
                    'json': json_path
                },
                'stats': {
                    'topics_count': len(topics_with_messages),
                    'unclassified_messages': len(unclassified_messages),
                    'total_messages': sum(t['message_count'] for t in topics_with_messages) + len(unclassified_messages)
                }
            }
            
        except Exception as e:
            logger.error(f"Ошибка экспорта результатов классификации: {e}")
            raise


# Создаем глобальный экземпляр сервиса
export_service = ExportService()

