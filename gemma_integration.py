# gemma_integration.py - УЛУЧШЕННАЯ ВЕРСИЯ С ДИАГНОСТИКОЙ
import requests
import json
import re
from typing import List, Dict

class GemmaAI:
    def __init__(self, api_url: str = "http://localhost:11434"):
        self.api_url = api_url
        print(f"   🔗 AI инициализирован: {self.api_url}")

    def _enrich_groups_with_context(self, available_groups: List[str]) -> str:
        """Добавляет контекст к названиям групп для лучшего понимания нейросетью"""
        
        group_contexts = {
            "1ЛП_1С": "Группа 1С - проблемы с 1С, БИТФИНАНС, бухгалтерия, контрагенты, отчетность",
            "2ЛП_1С": "Группа 1С - проблемы с 1С, БИТФИНАНС, бухгалтерия, маршруты, СЭД",
            "3ЛП_1С": "Группа 1С - проблемы с 1С, БИТФИНАНС, бухгалтерия, согласования, карточки",
            "!ТехПоддержка (Авилон)": "Общая техподдержка - рабочие места, компьютеры, принтеры, настройка, программы",
            "!Системные и сетевые администраторы": "Сети, VPN, интернет, WiFi, серверы, удаленный доступ, телефония",
            "СКУД и СВН": "Системы контроля доступа, камеры, домофоны, турникеты, биосмарт, RTSP",
            "ИБ": "Информационная безопасность - вирусы, антивирусы, безопасность, доступы",
        }
        
        enriched_groups = []
        for group in available_groups:
            if group in group_contexts:
                enriched_groups.append(f"• {group} - {group_contexts[group]}")
            elif "ТехПоддержка" in group and "(" in group:
                # Локационная техподдержка
                location = group.split("(")[-1].replace(")", "")
                enriched_groups.append(f"• {group} - Техподдержка для локации {location}")
            elif "1С" in group or "ЛП" in group:
                enriched_groups.append(f"• {group} - Группа поддержки 1С и бухгалтерских систем")
            else:
                enriched_groups.append(f"• {group} - Специализированная группа поддержки")
        
        return "\n".join(enriched_groups)

    def analyze_request_with_learning(self, subject: str, description: str, available_groups: List[str], learning_context: str = "") -> Dict:
        """Анализирует заявку через семантическое сопоставление с группами"""

        # Формируем детальное описание групп для нейросети
        groups_with_context = self._enrich_groups_with_context(available_groups)

        prompt = f"""
Ты - AI помощник для распределения заявок в техническую поддержку.

АНАЛИЗ ЗАЯВКИ ЧЕРЕЗ СЕМАНТИЧЕСКОЕ СОПОСТАВЛЕНИЕ:

ЗАЯВКА ДЛЯ РАСПРЕДЕЛЕНИЯ:
ТЕМА: {subject or 'Нет темы'}
ОПИСАНИЕ: {description or 'Нет описания'}

ДОСТУПНЫЕ ГРУППЫ ПОДДЕРЖКИ (сопоставь заявку с наиболее подходящей):
{groups_with_context}

{learning_context}

🎯 ИНСТРУКЦИЯ ПО СЕМАНТИЧЕСКОМУ СОПОСТАВЛЕНИЮ:

1. **ПРОЧИТАЙ ВНИМАТЕЛЬНО** названия всех доступных групп
2. **ПРОАНАЛИЗИРУЙ** тему и описание заявки
3. **НАЙДИ НАИБОЛЕЕ ТОЧНОЕ СООТВЕТСТВИЕ** между содержанием заявки и названием группы
4. **УЧИТЫВАЙ КОНТЕКСТ** из истории обучения

🔍 КЛЮЧЕВЫЕ ПРИНЦИПЫ СОПОСТАВЛЕНИЯ:
- Если в заявка о камерах, СКУД, СВН - выбирай группу СКУД и СВН
- Если в заявке упоминается конкретная локация (Ленинградский вокзал, Нахабино и т.д.) - выбирай группу с этим названием
- Если заявка о 1С, бухгалтерии, БИТФИНАНС - выбирай группы 1ЛП_1С, 2ЛП_1С, 3ЛП_1С
- Если заявка о сетях, VPN, интернете - выбирай !Системные и сетевые администраторы  
- Если заявка о рабочих местах, оборудовании, настройке ПК - выбирай техподдержку
- Если нет явного соответствия - выбирай общую техподдержку (!ТехПоддержка (Авилон))

📊 ОЦЕНКА УВЕРЕННОСТИ:
- 95-100%: есть прямое упоминание группы/локации в заявке
- 80-94%: четкое семантическое соответствие  
- 60-79%: общее соответствие по смыслу
- <60%: слабое соответствие, требуется проверка

Верни ответ в JSON:
{{
    "selected_group": "название выбранной группы",
    "reasoning": "обоснование выбора через семантическое сопоставление (укажи какие слова/фразы из заявки соответствуют группе)",
    "confidence": 0.95,
    "problem_type": "тип проблемы",
    "learning_considered": true,
    "risk_assessment": "низкий/средний/высокий",
    "semantic_match": "описание семантического соответствия"
}}

ПРИМЕРЫ СЕМАНТИЧЕСКОГО СОПОСТАВЛЕНИЯ:
- Заявка: "рабочее место Лен вокзал" → Группа: "ТехПоддержка (Ленинградский вокзал)" [прямое упоминание локации]
- Заявка: "не работает 1С" → Группа: "1ЛП_1С" [тематическое соответствие]
- Заявка: "проблемы с VPN" → Группа: "!Системные и сетевые администраторы" [семантическое соответствие]
- Заявка: "настройка нового компьютера" → Группа: "!ТехПоддержка (Авилон)" [общая техподдержка]

ВАЖНО: Верни ТОЛЬКО JSON, без дополнительного текста.
СОПОСТАВЬ заявку с наиболее релевантной группой!
"""
        try:
            print("   🤖 AI определяет группу с учетом обучения...")
            print(f"   📊 Доступно групп: {len(available_groups)}")

            response = requests.post(
                f"{self.api_url}/api/generate",
                json={
                    "model": "gemma3:latest",
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.1}
                },
                timeout=90  # Увеличили для надежности
            )

            if response.status_code == 200:
                result = response.json().get('response', '').strip()
                print(f"   📨 Ответ AI получен ({len(result)} символов)")
                return self._parse_group_analysis(result, available_groups)
            else:
                print(f"   ❌ Ошибка AI API: {response.status_code} - {response.text[:200]}")
                return self._get_fallback_group(available_groups)

        except requests.exceptions.Timeout:
            print(f"   ⏰ Таймаут подключения к AI 90 сек)")
            return self._get_fallback_group(available_groups)
        except requests.exceptions.ConnectionError as e:
            print(f"   🔌 Ошибка подключения к AI: {e}")
            print(f"   🔧 Проверьте: docker ps | grep ollama")
            return self._get_fallback_group(available_groups)
        except Exception as e:
            print(f"   ❌ Неожиданная ошибка AI: {e}")
            return self._get_fallback_group(available_groups)

    def _parse_group_analysis(self, result: str, available_groups: List[str]) -> Dict:
        """Парсит анализ группы от AI"""
        try:
            # Убираем markdown коды и лишние символы
            cleaned_result = re.sub(r'```json|```', '', result).strip()

            # Ищем JSON
            json_match = re.search(r'\{[^{}]*\{[^{}]*\}[^{}]*\}|{[^{}]*}', cleaned_result, re.DOTALL)
            if json_match:
                json_str = json_match.group()
                print(f"   🔍 Найден JSON в ответе AI")

                analysis = json.loads(json_str)

                # Валидация выбранной группы
                selected_group = analysis.get('selected_group', '')
                if selected_group not in available_groups:
                    print(f"   ⚠️ AI выбрал несуществующую группу: {selected_group}")
                    print(f"   📋 Доступные группы: {available_groups}")
                    return self._get_fallback_group(available_groups)

                confidence = analysis.get('confidence', 0.5)
                reasoning = analysis.get('reasoning', '')[:100] + "..." if len(analysis.get('reasoning', '')) > 100 else analysis.get('reasoning', '')
                
                print(f"   ✅ AI выбрал: {selected_group} (уверенность: {confidence:.1%})")
                print(f"   💡 Обоснование: {reasoning}")
                
                return analysis
            else:
                print(f"   ⚠️ Не найден JSON в ответе AI")
                print(f"   📨 Ответ: {cleaned_result[:150]}...")
                return self._get_fallback_group(available_groups)

        except json.JSONDecodeError as e:
            print(f"   ⚠️ Ошибка парсинга JSON от AI: {e}")
            print(f"   📨 Сырой ответ: {result[:200]}...")
            return self._get_fallback_group(available_groups)
        except Exception as e:
            print(f"   ⚠️ Неожиданная ошибка парсинга: {e}")
            return self._get_fallback_group(available_groups)


    def _get_fallback_group(self, available_groups: List[str]) -> Dict:
        """Запасной вариант выбора группы"""
        fallback_group = "!ТехПоддержка (Авилон)"

        if fallback_group not in available_groups and available_groups:
            fallback_group = available_groups[0]

        return {
            "selected_group": fallback_group,
            "reasoning": "Автоматический выбор (fallback) - AI временно недоступен",
            "confidence": 0.1,
            "problem_type": "Общая поддержка",
            "learning_considered": False,
            "risk_assessment": "средний"
        }

    # Сохраняем старый метод для обратной совместимости
    def analyze_request_for_group(self, subject: str, description: str, available_groups: List[str]) -> Dict:
        """Старый метод для обратной совместимости"""
        return self.analyze_request_with_learning(subject, description, available_groups, "")
