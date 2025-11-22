#!/usr/bin/env python3
"""
Анализ результатов классификации
"""
import json
from collections import Counter, defaultdict
from typing import Dict, List, Any

def analyze_classification(file_path: str = "artifacts/classification/classification.json"):
    """Анализ результатов классификации"""
    
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    settings = data.get('settings', {})
    topics = data.get('topics', [])
    unclassified = data.get('unclassified_messages', [])
    
    print("=" * 80)
    print("📊 АНАЛИЗ РЕЗУЛЬТАТОВ КЛАССИФИКАЦИИ")
    print("=" * 80)
    
    # Общая статистика
    print("\n📈 ОБЩАЯ СТАТИСТИКА:")
    print(f"  Порог уверенности: {settings.get('threshold', 'N/A')}")
    print(f"  Количество тем: {settings.get('topics_count', 'N/A')}")
    print(f"  Неклассифицированных сообщений: {settings.get('unclassified_messages_count', 'N/A')}")
    
    # Подсчет классифицированных
    total_classified = sum(len(topic.get('messages', [])) for topic in topics)
    total_unclassified = len(unclassified)
    total_messages = total_classified + total_unclassified
    
    print(f"  Классифицированных сообщений: {total_classified}")
    print(f"  Всего обработано: {total_messages}")
    print(f"  Покрытие (coverage): {total_classified / total_messages * 100:.1f}%")
    
    # Распределение по темам
    print("\n📋 РАСПРЕДЕЛЕНИЕ ПО ТЕМАМ:")
    print(f"{'Тема':<40} {'Сообщений':<12} {'Средний score':<15}")
    print("-" * 80)
    
    topic_scores = []
    for topic in sorted(topics, key=lambda x: len(x.get('messages', [])), reverse=True):
        messages = topic.get('messages', [])
        topic_name = topic.get('topic_name', 'Unknown')
        count = len(messages)
        
        if count > 0:
            scores = [msg.get('score', 0) for msg in messages]
            avg_score = sum(scores) / len(scores)
            min_score = min(scores)
            max_score = max(scores)
            topic_scores.extend(scores)
            print(f"{topic_name:<40} {count:<12} {avg_score:.3f} (min: {min_score:.3f}, max: {max_score:.3f})")
        else:
            print(f"{topic_name:<40} {count:<12} {'Нет сообщений'}")
    
    # Статистика по scores
    if topic_scores:
        print("\n📊 СТАТИСТИКА ПО SCORES:")
        print(f"  Минимальный score: {min(topic_scores):.3f}")
        print(f"  Максимальный score: {max(topic_scores):.3f}")
        print(f"  Средний score: {sum(topic_scores) / len(topic_scores):.3f}")
        print(f"  Медианный score: {sorted(topic_scores)[len(topic_scores) // 2]:.3f}")
        
        # Распределение по диапазонам
        print("\n📈 РАСПРЕДЕЛЕНИЕ ПО ДИАПАЗОНАМ SCORES:")
        ranges = [
            (0.5, 0.55, "0.50-0.55 (низкая уверенность)"),
            (0.55, 0.6, "0.55-0.60 (средняя уверенность)"),
            (0.6, 0.65, "0.60-0.65 (хорошая уверенность)"),
            (0.65, 0.7, "0.65-0.70 (высокая уверенность)"),
            (0.7, 1.0, "0.70+ (очень высокая уверенность)"),
        ]
        for min_r, max_r, label in ranges:
            count = sum(1 for s in topic_scores if min_r <= s < max_r)
            pct = count / len(topic_scores) * 100
            print(f"  {label:<40} {count:>4} ({pct:>5.1f}%)")
    
    # Топ-10 тем по количеству сообщений
    print("\n🏆 ТОП-10 ТЕМ ПО КОЛИЧЕСТВУ СООБЩЕНИЙ:")
    top_topics = sorted(topics, key=lambda x: len(x.get('messages', [])), reverse=True)[:10]
    for idx, topic in enumerate(top_topics, 1):
        count = len(topic.get('messages', []))
        if count > 0:
            topic_name = topic.get('topic_name', 'Unknown')
            print(f"  {idx:>2}. {topic_name:<40} {count:>3} сообщений")
    
    # Пустые темы
    empty_topics = [t for t in topics if len(t.get('messages', [])) == 0]
    if empty_topics:
        print(f"\n⚠️  ПУСТЫЕ ТЕМЫ (без сообщений): {len(empty_topics)}")
        for topic in empty_topics:
            print(f"  - {topic.get('topic_name', 'Unknown')}")
    
    # Анализ примеров классификации
    print("\n🔍 АНАЛИЗ ПРИМЕРОВ КЛАССИФИКАЦИИ:")
    
    # Примеры с высокими scores
    high_scores = []
    for topic in topics:
        for msg in topic.get('messages', []):
            score = msg.get('score', 0)
            if score >= 0.65:
                high_scores.append({
                    'topic': topic.get('topic_name'),
                    'score': score,
                    'text': msg.get('text', '')[:100]
                })
    
    if high_scores:
        print("\n  ✅ Примеры с высокими scores (≥0.65):")
        for item in sorted(high_scores, key=lambda x: x['score'], reverse=True)[:5]:
            print(f"    Score: {item['score']:.3f} | Тема: {item['topic']}")
            print(f"    Текст: {item['text']}...")
            print()
    
    # Примеры с низкими scores
    low_scores = []
    for topic in topics:
        for msg in topic.get('messages', []):
            score = msg.get('score', 0)
            if score < 0.55:
                low_scores.append({
                    'topic': topic.get('topic_name'),
                    'score': score,
                    'text': msg.get('text', '')[:100]
                })
    
    if low_scores:
        print("\n  ⚠️  Примеры с низкими scores (<0.55):")
        for item in sorted(low_scores, key=lambda x: x['score'])[:5]:
            print(f"    Score: {item['score']:.3f} | Тема: {item['topic']}")
            print(f"    Текст: {item['text']}...")
            print()
    
    # Анализ неклассифицированных сообщений
    if unclassified:
        print(f"\n❌ НЕКЛАССИФИЦИРОВАННЫЕ СООБЩЕНИЯ ({len(unclassified)}):")
        print("  Примеры первых 5 сообщений:")
        for idx, msg in enumerate(unclassified[:5], 1):
            text = msg.get('text', '')
            print(f"    {idx}. {text[:150]}...")
    
    # Рекомендации
    print("\n💡 РЕКОМЕНДАЦИИ:")
    
    coverage = total_classified / total_messages * 100 if total_messages > 0 else 0
    if coverage < 50:
        print("  ⚠️  Низкое покрытие (<50%). Рассмотрите снижение порога уверенности.")
    elif coverage < 70:
        print("  ⚠️  Среднее покрытие (50-70%). Можно улучшить, снизив порог до 0.50-0.52.")
    else:
        print("  ✅ Хорошее покрытие (≥70%).")
    
    if topic_scores:
        avg_score = sum(topic_scores) / len(topic_scores)
        if avg_score < 0.55:
            print("  ⚠️  Средний score низкий (<0.55). Возможно, порог слишком низкий.")
        elif avg_score < 0.60:
            print("  ⚠️  Средний score средний (0.55-0.60). Рассмотрите повышение порога для качества.")
        else:
            print("  ✅ Средний score хороший (≥0.60).")
    
    if len(empty_topics) > 5:
        print(f"  ⚠️  Много пустых тем ({len(empty_topics)}). Возможно, описания тем недостаточно точные.")
    
    if topic_scores:
        low_conf_count = sum(1 for s in topic_scores if s < 0.55)
        if low_conf_count > len(topic_scores) * 0.3:
            print(f"  ⚠️  Много низкоуверенных классификаций ({low_conf_count}/{len(topic_scores)}). Рассмотрите повышение порога.")
    
    print("\n" + "=" * 80)

if __name__ == "__main__":
    analyze_classification()

