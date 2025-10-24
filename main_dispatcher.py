# main_dispatcher.py - С НАЗНАЧЕНИЕМ ГРУПП И ОЧИСТКОЙ HTML
from typing import Dict
import json
import os
import re
import html
from datetime import datetime
from service_desk import ServiceDeskAPI
from technician_selector import TechnicianSelector
from config import SERVICE_DESK_CONFIG

try:
    from bs4 import BeautifulSoup
    BEAUTIFUL_SOUP_AVAILABLE = True
except ImportError:
    BEAUTIFUL_SOUP_AVAILABLE = False
    print("⚠️ BeautifulSoup не установлен, используем простую очистку HTML")

class LearningAIDispatcher:
    def __init__(self):
        self.sd_api = ServiceDeskAPI(
            SERVICE_DESK_CONFIG["base_url"],
            SERVICE_DESK_CONFIG["api_key"]
        )
        self.tech_selector = TechnicianSelector(self.sd_api)
        print("🚀 AI Dispatcher с обучением, назначением групп и очисткой HTML запущен")

    def _clean_html_description(self, html_text: str) -> str:
        """Очищает HTML-описание до чистого текста - УЛУЧШЕННАЯ ВЕРСИЯ"""
        if not html_text:
            return ""

        # Если текст не содержит HTML тегов, возвращаем как есть
        if '<' not in html_text and '>' not in html_text:
            return html_text.strip()

        try:
            if BEAUTIFUL_SOUP_AVAILABLE:
                # Используем BeautifulSoup для качественной очистки
                soup = BeautifulSoup(html_text, 'html.parser')
                
                # Удаляем ненужные элементы
                for element in soup(['script', 'style', 'meta', 'link', 'head', 'title']):
                    element.decompose()
                
                # Получаем чистый текст
                clean_text = soup.get_text(separator=' ', strip=True)
            else:
                # Простая очистка регулярными выражениями
                clean_text = re.sub(r'<[^>]+>', ' ', html_text)
            
            # Дополнительная очистка
            clean_text = html.unescape(clean_text)  # Преобразуем HTML-сущности
            clean_text = re.sub(r'\s+', ' ', clean_text)  # Убираем лишние пробелы
            clean_text = clean_text.strip()
            
            return clean_text

        except Exception as e:
            print(f"   ⚠️ Ошибка очистки HTML: {e}")
            # Fallback: простая замена тегов
            clean_text = re.sub(r'<[^>]+>', '', html_text)
            return clean_text.strip()

    def _get_request_details(self, request_id: str) -> Dict:
        """Получает полные детали заявки по ID"""
        try:
            print(f"   🔍 Получаем детали заявки #{request_id}...")
            full_request = self.sd_api.get_request_by_id(request_id)
            
            if not full_request:
                print(f"   ❌ Не удалось получить детали заявки #{request_id}")
                return {}
                
            return full_request
            
        except Exception as e:
            print(f"   ❌ Ошибка получения деталей заявки #{request_id}: {e}")
            return {}

    def distribute_unassigned_requests(self):
        """Распределение с обучением на переназначениях"""
        print("🔍 Ищем неназначенные заявки...")

        # Сначала проверяем предыдущие назначения на переназначения
        self.tech_selector.check_and_learn_from_reassignments()

        unassigned = self.sd_api.get_unassigned_requests()
        print(f"📋 Найдено неназначенных заявок: {len(unassigned)}")

        success_count = 0
        error_count = 0

        for request in unassigned:
            success = self._process_single_request(request)
            if success:
                success_count += 1
            else:
                error_count += 1

        if unassigned:
            print(f"\n🎉 РАСПРЕДЕЛЕНИЕ ЗАВЕРШЕНО!")
            print(f"   ✅ Успешно: {success_count} заявок")
            print(f"   ❌ Ошибок: {error_count} заявок")
            print(f"   📊 Эффективность: {(success_count/(success_count+error_count))*100:.1f}%" if (success_count+error_count) > 0 else "N/A")
        else:
            print(f"\n✅ Неназначенных заявок нет")

    def _process_single_request(self, request: Dict) -> bool:
        """Обрабатывает одну заявку с назначением группы и очисткой HTML"""
        request_id = request.get('id')
        subject = request.get('subject', '')

        print(f"\n🧠 Обрабатываем заявку #{request_id}")
        print(f"   📌 Тема: {subject}")

        # 🔥 КРИТИЧЕСКОЕ ИЗМЕНЕНИЕ: Получаем полные детали заявки
        full_request = self._get_request_details(request_id)
        if not full_request:
            return False

        # Извлекаем описание из полной заявки
        raw_description = full_request.get('description', '')
        
        # 🔥 КРИТИЧЕСКОЕ ИЗМЕНЕНИЕ: Очищаем HTML
        description = self._clean_html_description(raw_description)

        if description:
            print(f"   📄 Описание: {description[:100]}{'...' if len(description) > 100 else ''}")
            if raw_description and raw_description != description:
                print(f"   🔧 HTML очищен: {len(raw_description)} → {len(description)} символов")
        else:
            print(f"   📄 Описание: [отсутствует]")

        try:
            # 1. AI выбирает группу и техника - ПЕРЕДАЕМ ОЧИЩЕННОЕ ОПИСАНИЕ
            selection_result = self.tech_selector.select_technician_for_request(subject, description)

            if not selection_result['technician']:
                print("   ❌ Не удалось выбрать техника")
                return False

            selected_technician = selection_result['technician']
            selected_group = selection_result['group_analysis']['selected_group']
            group_confidence = selection_result['group_analysis']['confidence']

            print(f"   🎯 Выбран техник: {selected_technician}")
            print(f"   📋 Выбрана группа: {selected_group} (уверенность: {group_confidence:.1%})")

            # 2. 🔥 УМНОЕ НАЗНАЧЕНИЕ С ОБРАБОТКОЙ ОШИБОК
            success = False

            if group_confidence > 0.7:  # Высокая уверенность в группе
                print(f"   🔄 Комплексное назначение техника и группы...")
                success = self.sd_api.assign_request_with_group(request_id, selected_technician, selected_group)

                if not success:
                    print(f"   ⚠️ Комплексное назначение не удалось, пробуем раздельное...")
                    # Пробуем раздельное назначение как fallback
                    tech_success = self.sd_api.assign_request(request_id, selected_technician)
                    if tech_success:
                        group_success = self.sd_api.assign_group(request_id, selected_group)
                        success = tech_success  # Главное - техник назначен
                        if group_success:
                            print(f"   ✅ Группа также назначена: {selected_group}")
                        else:
                            print(f"   ⚠️ Группа не назначена, но техник назначен")
            else:
                print(f"   ⚠️ Низкая уверенность в группе, назначаем только техника...")
                success = self.sd_api.assign_request(request_id, selected_technician)
                if success and selected_group:
                    # Пробуем назначить группу отдельно
                    group_success = self.sd_api.assign_group(request_id, selected_group)
                    if group_success:
                        print(f"   ✅ Группа также назначена: {selected_group}")

            # 3. Записываем назначение для отслеживания С ДАННЫМИ ДЛЯ ОБУЧЕНИЯ
            self.tech_selector.record_assignment(
                request_id,
                selected_technician,
                selected_group,
                subject,
                description  # 🔥 Сохраняем ОЧИЩЕННОЕ описание
            )

            if success:
                group_status = selected_group if success else "группа не назначена"
                print(f"   ✅ УСПЕШНО: #{request_id} → {selected_technician} [{group_status}]")

                # Помечаем как успешное (пока что - проверим позже на переназначение)
                try:
                    self.tech_selector.mark_successful_assignment(request_id)
                except Exception as e:
                    print(f"   ⚠️ Ошибка отметки успешного назначения: {e}")
                return True
            else:
                print(f"   ❌ ОШИБКА API: Не удалось назначить #{request_id}")
                return False

        except Exception as e:
            print(f"   💥 Критическая ошибка обработки заявки: {e}")
            import traceback
            print(f"   📍 Детали ошибки: {traceback.format_exc()}")
            return False

    def run_once(self):
        """Запуск распределения"""
        print("=" * 60)
        print("🧠 AI DISPATCHER - С НАЗНАЧЕНИЕМ ГРУПП И ОЧИСТКОЙ HTML")
        print(f"🎯 BeautifulSoup: {'✅ доступен' if BEAUTIFUL_SOUP_AVAILABLE else '⚠️ не доступен'}")
        print("🎯 Обучение на переназначениях + назначение групп")
        print("=" * 60)

        self.distribute_unassigned_requests()

        print("=" * 60)
        print("🏁 РАБОТА ЗАВЕРШЕНА")
        print("=" * 60)

if __name__ == "__main__":
    dispatcher = LearningAIDispatcher()
    dispatcher.run_once()
