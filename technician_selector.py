# technician_selector.py - ПОЛНЫЙ ИСПРАВЛЕННЫЙ ФАЙЛ
from typing import Dict, List
import json
import os
import re
from datetime import datetime
from gemma_integration import GemmaAI
from qdrant_client import QdrantClient

class TechnicianSelector:
    def __init__(self, service_desk_api=None):
        self.sd_api = service_desk_api
        self.gemma_ai = GemmaAI("http://localhost:11434")
        self.qdrant = QdrantClient("http://localhost:6333")
        self.groups_db = self._load_groups_database()
        self.learning_db = "learning_data.json"
        self.ai_feedback_db = "ai_learning_feedback.json"

    def _load_groups_database(self) -> Dict:
        """Загружает базу данных групп"""
        try:
            with open('complete_groups_database.json', 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            print("   ❌ Файл complete_groups_database.json не найден")
            return {"groups": {}, "technicians": []}

    def _load_learning_data(self) -> Dict:
        """Загружает данные для обучения"""
        if not os.path.exists(self.learning_db):
            return {"technicians": {}, "assignments": {}}

        try:
            with open(self.learning_db, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if not content:
                    return {"technicians": {}, "assignments": {}}
                data = json.loads(content)
                
                if not isinstance(data, dict):
                    return {"technicians": {}, "assignments": {}}
                    
                if 'technicians' not in data:
                    data['technicians'] = {}
                if 'assignments' not in data:
                    data['assignments'] = {}
                    
                return data

        except json.JSONDecodeError as e:
            print(f"   ⚠️ Файл learning_data.json поврежден: {e}")
            backup_name = f"learning_data_corrupted_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            if os.path.exists(self.learning_db):
                os.rename(self.learning_db, backup_name)
                print(f"   📦 Создан backup: {backup_name}")
            return {"technicians": {}, "assignments": {}}
        except Exception as e:
            print(f"   ❌ Ошибка загрузки learning_data: {e}")
            return {"technicians": {}, "assignments": {}}

    def _save_learning_data(self, data: Dict):
        """Сохраняет данные для обучения"""
        try:
            with open(self.learning_db, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"   ❌ Ошибка сохранения learning data: {e}")

    def get_available_groups(self) -> List[str]:
        """Получает список всех доступных групп"""
        groups = []
        for group_id, group_data in self.groups_db.get('groups', {}).items():
            if group_data.get('verified', False):
                groups.append(group_data['name'])
        return groups

    def select_technician_for_request(self, subject: str, description: str) -> Dict:
        """Основной метод выбора техника С ИНТЕГРАЦИЕЙ QDRANT"""
        print(f"   🎯 Выбор техника для: {subject}")

        # 1. AI определяет группу
        available_groups = self.get_available_groups()
        group_analysis = self.gemma_ai.analyze_request_with_learning(
            subject, description, available_groups, self._get_learning_context()
        )

        print(f"   📊 AI выбрал группу: {group_analysis['selected_group']} (уверенность: {group_analysis['confidence']:.1%})")

        # 2. Получаем техников из выбранной группы
        technicians = self._get_technicians_from_group(group_analysis['selected_group'])
        if not technicians:
            print("   ❌ В выбранной группе нет техников")
            return {"technician": None, "group_analysis": group_analysis}

        print(f"   👥 Техников в группе: {len(technicians)}")

        # 3. Выбор техника с интеграцией Qdrant
        selected_technician = self._select_with_qdrant_integration(technicians, subject, description)

        if selected_technician:
            print(f"   🎯 Выбран техник: {selected_technician}")
        else:
            print("   ❌ Не удалось выбрать техника")

        return {
            "technician": selected_technician,
            "group_analysis": group_analysis,
            "technicians_in_group": [t['name'] for t in technicians]
        }

    def _get_technicians_from_group(self, group_name: str) -> List[Dict]:
        """Получает техников из группы"""
        technicians = []
        for group_id, group_data in self.groups_db.get('groups', {}).items():
            if group_data.get('name') == group_name:
                for tech in group_data.get('technicians', []):
                    if self._is_technician_active(tech):
                        technicians.append(tech)
                break
        return technicians

    def _is_technician_active(self, tech: Dict) -> bool:
        """Проверяет активен ли техник"""
        tech_name = tech.get('name', '').lower()
        inactive_list = ['шапиро', 'ольховой', 'отставнов', 'сергеева', 'tst_eng', 'sdapi']
        return not any(inactive in tech_name for inactive in inactive_list)

    def _get_technician_success_rate(self, technician_name: str) -> float:
        """Получает процент успешных назначений техника"""
        learning_data = self._load_learning_data()

        tech_data = learning_data.get('technicians', {}).get(technician_name, {
            'successful_assignments': 0,
            'total_assignments': 0,
            'reassigned_count': 0,
            'groups': []
        })

        if tech_data['total_assignments'] == 0:
            return 0.5  # Базовая уверенность для новых техников

        success_rate = (tech_data['successful_assignments'] / tech_data['total_assignments'])
        reassignment_penalty = tech_data['reassigned_count'] * 0.15

        return max(0.1, success_rate - reassignment_penalty)

    def _select_with_qdrant_integration(self, technicians: List[Dict], subject: str, description: str) -> str:
        """Выбор техника с интеграцией Qdrant"""
        best_technician = None
        best_score = -1

        # 🔥 ПОЛУЧАЕМ ДАННЫЕ ИЗ QDRANT
        qdrant_analysis = self.qdrant.analyze_historical_patterns(subject, description)
        similar_examples = self.qdrant.get_similar_learning_examples(subject, description, limit=15)

        print(f"   🔍 Qdrant: {len(similar_examples)} примеров обучения, {qdrant_analysis['total_requests']} исторических заявок")

        for tech in technicians:
            tech_name = tech['name']

            # БАЗОВЫЕ МЕТРИКИ
            success_rate = self._get_technician_success_rate(tech_name)
            ai_confidence = self._get_ai_confidence_for_technician(tech_name, subject, description)

            # 🔥 QDRANT МЕТРИКИ
            qdrant_learning_score = self._calculate_qdrant_learning_score(tech_name, similar_examples)
            historical_success = qdrant_analysis['success_rates'].get(tech_name, 0.3)
            pattern_confidence = self._get_pattern_confidence(tech_name, qdrant_analysis)

            # 🔥 ИНТЕГРИРОВАННАЯ ФОРМУЛА
            score = (success_rate * 0.25) + \
                   (ai_confidence * 0.2) + \
                   (qdrant_learning_score * 0.25) + \
                   (historical_success * 0.2) + \
                   (pattern_confidence * 0.1)

            # ДОПОЛНИТЕЛЬНЫЙ БОНУС ЗА СХОЖИЕ ЗАДАЧИ
            similar_tasks = self._get_similar_tasks_count(tech_name, subject, description)
            similarity_bonus = min(similar_tasks / 5.0, 0.3)
            score += similarity_bonus

            print(f"      {tech_name}: "
                  f"успешность={success_rate:.1%}, "
                  f"AI={ai_confidence:.3f}, "
                  f"Qdrant_learn={qdrant_learning_score:.3f}, "
                  f"история={historical_success:.3f}, "
                  f"похожих={similar_tasks}, "
                  f"score={score:.3f}")

            if score > best_score:
                best_score = score
                best_technician = tech_name

        return best_technician

    def _calculate_qdrant_learning_score(self, technician: str, similar_examples: List[Dict]) -> float:
        """Рассчитывает оценку на основе данных обучения из Qdrant"""
        if not similar_examples:
            return 0.3
        
        tech_examples = [ex for ex in similar_examples if ex.get('technician') == technician]
        
        if not tech_examples:
            return 0.3
        
        successful_examples = [ex for ex in tech_examples if ex.get('was_correct', False)]
        success_rate = len(successful_examples) / len(tech_examples)
        
        # Учитываем уверенность на основе количества примеров
        confidence = min(len(tech_examples) / 8.0, 1.0)
        
        return success_rate * confidence

    def _get_pattern_confidence(self, technician: str, qdrant_analysis: Dict) -> float:
        """Рассчитывает уверенность на основе исторических паттернов"""
        tech_patterns = qdrant_analysis['technician_patterns']['most_frequent']
        total_assignments = qdrant_analysis['technician_patterns']['total_assignments']
        
        if technician in tech_patterns and total_assignments > 0:
            frequency = tech_patterns[technician] / total_assignments
            return min(frequency * 2.0, 1.0)
        
        return 0.1

    def _get_similar_tasks_count(self, technician_name: str, subject: str, description: str) -> int:
        """Считает количество похожих задач у техника"""
        try:
            similar_tickets = self.qdrant.search_similar_requests(subject, description, limit=20)
            tech_tickets = [t for t in similar_tickets if t.get('technician') == technician_name]
            return len(tech_tickets)
        except:
            return 0

    def _get_ai_confidence_for_technician(self, technician_name: str, subject: str, description: str) -> float:
        """Получает уверенность AI для данного техника"""
        feedback_data = self._load_ai_feedback_data()
        
        tech_feedback = feedback_data.get('technicians', {}).get(technician_name, {
            'successful_predictions': 0,
            'failed_predictions': 0,
            'total_predictions': 0
        })

        if tech_feedback['total_predictions'] == 0:
            return 0.5

        success_rate = tech_feedback['successful_predictions'] / tech_feedback['total_predictions']
        return success_rate

    def _get_learning_context(self) -> str:
        """Создает контекст обучения для нейросети"""
        learning_data = self._load_learning_data()
        
        context = "ИСТОРИЯ ОБУЧЕНИЯ И QDRANT ДАННЫЕ:\n"
        
        # Статистика по техникам
        for tech_name, tech_data in list(learning_data.get('technicians', {}).items())[:5]:
            if tech_data['total_assignments'] > 0:
                success_rate = tech_data['successful_assignments'] / tech_data['total_assignments']
                context += f"- {tech_name}: успешность {success_rate:.1%}, переназначений: {tech_data['reassigned_count']}\n"
        
        return context

    def _load_ai_feedback_data(self) -> Dict:
        """Загружает данные обратной связи для AI"""
        if not os.path.exists(self.ai_feedback_db):
            return {"predictions": {}, "technicians": {}}

        try:
            with open(self.ai_feedback_db, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {"predictions": {}, "technicians": {}}

    def _save_ai_feedback_data(self, data: Dict):
        """Сохраняет данные обратной связи для AI"""
        try:
            with open(self.ai_feedback_db, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"   ❌ Ошибка сохранения AI feedback: {e}")

    # 🎯 МЕТОДЫ ОБУЧЕНИЯ И ОТСЛЕЖИВАНИЯ

    def record_assignment(self, request_id: str, technician: str, group: str, subject: str = "", description: str = ""):
        """Записывает назначение для отслеживания"""
        learning_data = self._load_learning_data()

        if technician not in learning_data['technicians']:
            learning_data['technicians'][technician] = {
                'successful_assignments': 0,
                'total_assignments': 0,
                'reassigned_count': 0,
                'groups': []
            }

        if group not in learning_data['technicians'][technician]['groups']:
            learning_data['technicians'][technician]['groups'].append(group)

        learning_data['assignments'][request_id] = {
            'technician': technician,
            'group': group,
            'subject': subject,
            'description': description,
            'assigned_at': datetime.now().isoformat(),
            'was_reassigned': False,
            'reassigned_to': None,
            'checked_for_reassignment': False,
            'marked_successful': False,
            'learning_features': self._extract_learning_features(subject, description)
        }

        learning_data['technicians'][technician]['total_assignments'] += 1

        self._save_learning_data(learning_data)
        print(f"   📝 Записано назначение: #{request_id} → {technician}")

    def _extract_learning_features(self, subject: str, description: str) -> Dict:
        """Извлекает фичи для обучения"""
        text = f"{subject} {description}".lower()
        
        return {
            'has_1c': any(word in text for word in ['1с', '1c', 'битфинанс', 'контрагент']),
            'has_network': any(word in text for word in ['сеть', 'wifi', 'интернет', 'vpn']),
            'has_equipment': any(word in text for word in ['принтер', 'компьютер', 'ноутбук', 'оборудование']),
            'has_access': any(word in text for word in ['доступ', 'логин', 'пароль', 'учетка']),
            'has_skud': any(word in text for word in ['скуд', 'домофон', 'турникет']),
            'word_count': len(text.split()),
            'contains_urgent': any(word in text for word in ['срочно', 'urgent', 'не работает', 'ошибка'])
        }

    def record_learning_result(self, request_id: str, technician: str, was_correct: bool, subject: str = "", description: str = ""):
        """Записывает результат обучения в Qdrant"""
        try:
            success_rate = self._get_technician_success_rate(technician)
            #uluchshenniy poisk
            full_text = f"{subject} {description}".lower()
            
            learning_data = {
                'id': request_id,
                'subject': subject,
                'description': description,
                'assigned_technician': technician,
                'was_correct': was_correct,
                'success_rate': success_rate,
                'learning_features': self._extract_learning_features(subject, description),
                #newblock_code
                'full_text': full_text,  # Полный текст для поиска
                'has_bitfinance': 'битфинанс' in full_text,  # Специальная фича для БИТФИНАНС
                'has_1c': '1с' in full_text or '1c' in full_text,
                'text_length': len(full_text),
                'keywords': self._extract_keywords(full_text),  # Ключевые слова
                'request_type': self._classify_request_type(subject, description)
            }
            
            assignment_result = {
                'technician': technician,
                'was_correct': was_correct,
                'success_rate': success_rate,
                'learning_features': learning_data['learning_features']
            }
            
            self.qdrant.store_learning_example(learning_data, assignment_result)
            
            print(f"   💾 Результат обучения сохранен в Qdrant: {technician} - {'✅' if was_correct else '❌'}")
            
        except Exception as e:
            print(f"   ⚠️ Ошибка сохранения результата обучения: {e}")

      #newclass

    def _extract_keywords(self, text: str) -> List[str]:
        """Извлекает ключевые слова из текста"""
        keywords = []
        important_words = ['битфинанс', '1с', '1c', 'доступ', 'права', 'ошибка', 'не работает', 'установить']
    
        for word in important_words:
            if word in text:
                keywords.append(word)
    
        return keywords

     #newCLASS_forWORDS
    def _classify_request_type(self, subject: str, description: str) -> str:
        """Классифицирует тип заявки"""
        text = f"{subject} {description}".lower()
    
        if any(word in text for word in ['битфинанс', '1с', '1c', 'бухгалтер']):
            return 'bitfinance_1c'
        elif any(word in text for word in ['сеть', 'wifi', 'интернет', 'vpn', 'ping']):
            return 'network'
        elif any(word in text for word in ['принтер', 'компьютер', 'ноутбук', 'оборудование']):
            return 'equipment'
        elif any(word in text for word in ['доступ', 'логин', 'пароль', 'учетка', 'права']):
            return 'access'
        elif any(word in text for word in ['скуд', 'домофон', 'турникет']):
            return 'skud'
        elif any(word in text for word in ['почта', 'email', 'outlook']):
            return 'email'
        elif any(word in text for word in ['телефон', 'ip-телефония', 'звонок']):
            return 'phone'
        else:
            return 'other'



    def check_and_learn_from_reassignments(self):
        """Проверяет переназначения и обучается на них"""
        print("   🔍 Проверяем переназначения...")
        learning_data = self._load_learning_data()
        feedback_data = self._load_ai_feedback_data()
        reassignment_count = 0

        for request_id, assignment in learning_data['assignments'].items():
            if assignment.get('checked_for_reassignment', False):
                continue

            try:
                current_technician = self.sd_api.get_current_technician(request_id)
                original_technician = assignment['technician']

                if current_technician and current_technician != original_technician:
                    # ПЕРЕНАЗНАЧЕНИЕ - ШТРАФ
                    print(f"   ⚠️ Заявка #{request_id} переназначена: {original_technician} → {current_technician}")

                    assignment['was_reassigned'] = True
                    assignment['reassigned_to'] = current_technician

                    if original_technician in learning_data['technicians']:
                        learning_data['technicians'][original_technician]['reassigned_count'] += 1
                        if learning_data['technicians'][original_technician]['successful_assignments'] > 0:
                            learning_data['technicians'][original_technician]['successful_assignments'] -= 1

                    # 🔥 ОБНОВЛЯЕМ QDRANT
                    self.record_learning_result(
                        request_id, original_technician, False,
                        assignment.get('subject', ''), assignment.get('description', '')
                    )

                    # ШТРАФ ДЛЯ AI
                    self._apply_ai_penalty(request_id, original_technician, current_technician)
                    reassignment_count += 1

                else:
                    # УСПЕХ
                    if not assignment.get('was_reassigned', False):
                        if original_technician in learning_data['technicians']:
                            if not assignment.get('marked_successful', False):
                                learning_data['technicians'][original_technician]['successful_assignments'] += 1
                                assignment['marked_successful'] = True
                                
                                # 🔥 ОБНОВЛЯЕМ QDRANT
                                self.record_learning_result(
                                    request_id, original_technician, True,
                                    assignment.get('subject', ''), assignment.get('description', '')
                                )
                                
                                self._apply_ai_reward(request_id, original_technician)
                                print(f"   ✅ Назначение #{request_id} успешно завершено")

                assignment['checked_for_reassignment'] = True

            except Exception as e:
                print(f"   ⚠️ Ошибка проверки заявки #{request_id}: {e}")
                continue

        if reassignment_count > 0:
            print(f"   📉 Обнаружено переназначений: {reassignment_count}")
            self._save_learning_data(learning_data)
            self._save_ai_feedback_data(feedback_data)
        else:
            print("   ✅ Переназначений не обнаружено")

    def _apply_ai_reward(self, request_id: str, technician: str):
        """Применяет награду для AI"""
        feedback_data = self._load_ai_feedback_data()
        
        if request_id in feedback_data.get('predictions', {}):
            prediction = feedback_data['predictions'][request_id]
            prediction['was_correct'] = True
            prediction['reward'] = 1
            
            if 'technicians' not in feedback_data:
                feedback_data['technicians'] = {}
                
            if technician not in feedback_data['technicians']:
                feedback_data['technicians'][technician] = {
                    'successful_predictions': 0,
                    'failed_predictions': 0,
                    'total_predictions': 0
                }
                
            feedback_data['technicians'][technician]['successful_predictions'] += 1
            feedback_data['technicians'][technician]['total_predictions'] += 1

    def _apply_ai_penalty(self, request_id: str, original_technician: str, new_technician: str):
        """Применяет штраф для AI"""
        feedback_data = self._load_ai_feedback_data()
        
        if request_id in feedback_data.get('predictions', {}):
            prediction = feedback_data['predictions'][request_id]
            prediction['was_correct'] = False
            prediction['reward'] = -1
            prediction['correct_technician'] = new_technician
            
            if 'technicians' not in feedback_data:
                feedback_data['technicians'] = {}
                
            if original_technician not in feedback_data['technicians']:
                feedback_data['technicians'][original_technician] = {
                    'successful_predictions': 0,
                    'failed_predictions': 0,
                    'total_predictions': 0
                }
                
            feedback_data['technicians'][original_technician]['failed_predictions'] += 1
            feedback_data['technicians'][original_technician]['total_predictions'] += 1

    def mark_successful_assignment(self, request_id: str):
        """Помечает назначение как успешное"""
        try:
            learning_data = self._load_learning_data()

            if request_id in learning_data['assignments']:
                assignment = learning_data['assignments'][request_id]
                technician = assignment['technician']

                if not assignment.get('was_reassigned', False) and not assignment.get('marked_successful', False):
                    if technician in learning_data['technicians']:
                        learning_data['technicians'][technician]['successful_assignments'] += 1
                        assignment['marked_successful'] = True

                self._save_learning_data(learning_data)
        except Exception as e:
            print(f"   ⚠️ Ошибка отметки успешного назначения: {e}")

    def get_learning_stats(self) -> Dict:
        """Возвращает статистику обучения"""
        learning_data = self._load_learning_data()

        total_assignments = 0
        successful_assignments = 0
        reassigned_count = 0
        technician_stats = {}

        for tech_name, tech_data in learning_data.get('technicians', {}).items():
            total_assignments += tech_data['total_assignments']
            successful_assignments += tech_data['successful_assignments']
            reassigned_count += tech_data['reassigned_count']

            if tech_data['total_assignments'] > 0:
                success_rate = tech_data['successful_assignments'] / tech_data['total_assignments']
                reassignment_rate = tech_data['reassigned_count'] / tech_data['total_assignments']
            else:
                success_rate = 0
                reassignment_rate = 0

            technician_stats[tech_name] = {
                'success_rate': success_rate,
                'reassignment_rate': reassignment_rate,
                'total_assignments': tech_data['total_assignments']
            }

        return {
            'total_assignments': total_assignments,
            'successful_assignments': successful_assignments,
            'reassigned_count': reassigned_count,
            'overall_success_rate': successful_assignments / total_assignments if total_assignments > 0 else 0,
            'technicians': technician_stats
        }
