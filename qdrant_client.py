# qdrant_client.py - ПОЛНОСТЬЮ ПЕРЕПИСАННЫЙ С ОБУЧЕНИЕМ
import requests
import json
import uuid
from typing import List, Dict, Optional
from datetime import datetime
import hashlib

class QdrantClient:
    def __init__(self, api_url: str = "http://localhost:6333"):
        self.api_url = api_url
        self.collection_name = "service_desk_tickets"
        self.learning_collection = "ai_learning_data"
        print(f"   🔧 QdrantClient инициализирован. Коллекции: {self.collection_name}, {self.learning_collection}")
        self._init_learning_collection()

    def _init_learning_collection(self):
        """Инициализирует коллекцию для данных обучения"""
        try:
            # Проверяем существование коллекции обучения
            response = requests.get(f"{self.api_url}/collections/{self.learning_collection}")
            if response.status_code != 200:
                # Создаем коллекцию для обучения
                response = requests.put(
                    f"{self.api_url}/collections/{self.learning_collection}",
                    json={
                        "vectors": {
                            "size": 384,
                            "distance": "Cosine"
                        }
                    }
                )
                if response.status_code == 200:
                    print(f"   ✅ Создана коллекция обучения: {self.learning_collection}")
                else:
                    print(f"   ⚠️ Не удалось создать коллекцию обучения: {response.status_code}")
        except Exception as e:
            print(f"   ⚠️ Ошибка инициализации коллекции обучения: {e}")

    def search_similar_requests(self, subject: str, description: str, limit: int = 20) -> List[Dict]:
        """Поиск похожих исторических заявок в Qdrant"""
        try:
            search_text = f"{subject} {description}".lower()
            
            response = requests.post(
                f"{self.api_url}/collections/{self.collection_name}/points/scroll",
                json={
                    "limit": 100,
                    "with_payload": True,
                    "with_vector": False
                },
                timeout=30
            )

            if response.status_code == 200:
                result = response.json().get('result', {})
                points = result.get('points', [])
                
                similar_requests = []
                for point in points:
                    payload = point.get('payload', {})
                    topic = payload.get('topic', '')
                    desc = payload.get('description', '')
                    point_text = f"{topic} {desc}".lower()

                    # Простой расчет релевантности
                    relevance_score = self._calculate_text_similarity(search_text, point_text)
                    
                    if relevance_score > 0.1:  # Низкий порог для большего охвата
                        similar_requests.append({
                            'subject': topic,
                            'description': desc,
                            'technician': payload.get('specialist', ''),
                            'group': payload.get('group', ''),
                            'solution': payload.get('solution', ''),
                            'score': relevance_score
                        })

                # Сортируем по релевантности
                similar_requests.sort(key=lambda x: x['score'], reverse=True)
                similar_requests = similar_requests[:limit]

                print(f"   🔍 Qdrant: найдено {len(similar_requests)} похожих заявок")
                return similar_requests
            else:
                print(f"   ❌ Ошибка Qdrant: {response.status_code}")
                return []

        except Exception as e:
            print(f"   ❌ Ошибка подключения к Qdrant: {e}")
            return []

    def _calculate_text_similarity(self, text1: str, text2: str) -> float:
        """Рассчитывает схожесть текстов (упрощенная версия)"""
        if not text1 or not text2:
            return 0.0
            
        words1 = set(text1.split())
        words2 = set(text2.split())
        
        if not words1 or not words2:
            return 0.0
            
        common_words = words1.intersection(words2)
        return len(common_words) / max(len(words1), len(words2))

    def store_learning_example(self, request_data: Dict, assignment_result: Dict):
        """Сохраняет пример обучения в Qdrant"""
        try:
            text = f"{request_data.get('subject', '')} {request_data.get('description', '')}"
            vector = self._generate_text_vector(text)
            
            learning_point = {
                "id": str(uuid.uuid4()),
                "vector": vector,
                "payload": {
                    "request_id": request_data.get('id'),
                    "subject": request_data.get('subject', ''),
                    "description": request_data.get('description', ''),
                    "assigned_technician": assignment_result.get('technician'),
                    "selected_group": assignment_result.get('group_analysis', {}).get('selected_group'),
                    "was_correct": assignment_result.get('was_correct', False),
                    "success_rate": assignment_result.get('success_rate', 0),
                    "timestamp": datetime.now().isoformat(),
                    "learning_features": assignment_result.get('learning_features', {})
                }
            }
            
            response = requests.put(
                f"{self.api_url}/collections/{self.learning_collection}/points",
                json={"points": [learning_point]}
            )
            
            if response.status_code == 200:
                print(f"   💾 Пример обучения сохранен в Qdrant")
            else:
                print(f"   ⚠️ Ошибка сохранения обучения: {response.status_code}")
                
        except Exception as e:
            print(f"   ⚠️ Ошибка сохранения примера обучения: {e}")

    def get_similar_learning_examples(self, subject: str, description: str, limit: int = 10) -> List[Dict]:
        """Ищет похожие примеры обучения"""
        try:
            query_vector = self._generate_text_vector(f"{subject} {description}")
            
            response = requests.post(
                f"{self.api_url}/collections/{self.learning_collection}/points/search",
                json={
                    "vector": query_vector,
                    "limit": limit,
                    "with_payload": True
                }
            )
            
            if response.status_code == 200:
                results = response.json().get('result', [])
                learning_examples = []
                for item in results:
                    learning_examples.append({
                        'score': item['score'],
                        'technician': item['payload'].get('assigned_technician'),
                        'was_correct': item['payload'].get('was_correct', False),
                        'success_rate': item['payload'].get('success_rate', 0),
                        'subject': item['payload'].get('subject', ''),
                        'description': item['payload'].get('description', '')
                    })
                
                print(f"   🔍 Qdrant обучение: найдено {len(learning_examples)} примеров")
                return learning_examples
            return []
            
        except Exception as e:
            print(f"   ⚠️ Ошибка поиска примеров обучения: {e}")
            return []

    def _generate_text_vector(self, text: str) -> List[float]:
        """Генерирует вектор для текста (упрощенная версия)"""
        if not text:
            return [0.0] * 384
            
        # Используем хэш для создания детерминированного вектора
        hash_obj = hashlib.sha256(text.encode('utf-8'))
        hash_hex = hash_obj.hexdigest()
        
        # Создаем псевдо-вектор из хэша
        vector = []
        for i in range(0, min(384, len(hash_hex)), 2):
            try:
                vector.append(int(hash_hex[i:i+2], 16) / 255.0)
            except:
                vector.append(0.0)
        
        # Дополняем до нужной размерности
        while len(vector) < 384:
            vector.append(0.0)
            
        return vector[:384]

    def get_technician_learning_stats(self, technician_name: str, subject: str, description: str) -> Dict:
        """Получает статистику обучения для конкретного техника"""
        try:
            similar_examples = self.get_similar_learning_examples(subject, description, limit=20)
            tech_examples = [ex for ex in similar_examples if ex.get('technician') == technician_name]
            
            if not tech_examples:
                return {
                    'total_examples': 0,
                    'success_rate': 0.5,
                    'confidence': 0.1
                }
            
            successful = [ex for ex in tech_examples if ex.get('was_correct', False)]
            success_rate = len(successful) / len(tech_examples)
            
            # Уверенность зависит от количества примеров
            confidence = min(len(tech_examples) / 10.0, 1.0)
            
            return {
                'total_examples': len(tech_examples),
                'success_rate': success_rate,
                'confidence': confidence,
                'recent_examples': tech_examples[:3]  # Последние 3 примера
            }
            
        except Exception as e:
            print(f"   ⚠️ Ошибка получения статистики обучения: {e}")
            return {'total_examples': 0, 'success_rate': 0.5, 'confidence': 0.1}

    def analyze_historical_patterns(self, subject: str, description: str) -> Dict:
        """Анализирует исторические паттерны для обучения"""
        similar_requests = self.search_similar_requests(subject, description, limit=30)
        
        if not similar_requests:
            return {
                'technician_patterns': {'most_frequent': {}, 'total_assignments': 0},
                'success_rates': {},
                'total_requests': 0
            }

        # Анализ успешности техников
        tech_success = {}
        tech_failures = {}
        
        for req in similar_requests:
            technician = req.get('technician')
            if technician:
                has_solution = req.get('solution') and len(str(req.get('solution', ''))) > 10
                if has_solution:
                    tech_success[technician] = tech_success.get(technician, 0) + 1
                else:
                    tech_failures[technician] = tech_failures.get(technician, 0) + 1

        # Расчет успешности
        success_rates = {}
        for tech in set(list(tech_success.keys()) + list(tech_failures.keys())):
            success = tech_success.get(tech, 0)
            failures = tech_failures.get(tech, 0)
            total = success + failures
            if total > 0:
                success_rates[tech] = success / total

        return {
            'technician_patterns': {
                'most_frequent': dict(sorted(tech_success.items(), key=lambda x: x[1], reverse=True)[:5]),
                'total_assignments': len(similar_requests)
            },
            'success_rates': success_rates,
            'total_requests': len(similar_requests)
        }
