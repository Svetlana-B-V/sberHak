import json
from pathlib import Path
from typing import Dict, Any
from ml.schemas import CourseProgram, ModuleItem, TopicItem, CompetencyItem
from ml.llm_client import llm_client

KB_PATH = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.json"
with open(KB_PATH, "r", encoding="utf-8") as f:
    KNOWLEDGE_BASE = json.load(f)


def recalculate_and_balance_hours(course_dict: Dict[str, Any], target_total_hours: int) -> Dict[str, Any]:
    """Распределяет учебные часы пропорционально, сохраняя точную сумму."""
    template = course_dict.get("template_type", "dpp_pk")
    default_ia_hours = 2 if template == "dpp_pk" else 6
    ia_hours = int(course_dict.get("ia_hours", default_ia_hours))
    course_dict["ia_hours"] = min(max(0, ia_hours), target_total_hours - 1)
    course_dict["total_hours"] = target_total_hours
    study_hours = target_total_hours - course_dict["ia_hours"]

    fields = ("lecture_hours", "practice_hours", "lab_hours", "srs_hours")
    modules = course_dict.get("modules", [])
    topics = [topic for module in modules for topic in module.get("topics", [])]
    if not topics:
        return course_dict

    cells = [
        (topic, field, max(0, int(topic.get(field, 0))))
        for topic in topics
        for field in fields
    ]
    total_weight = sum(weight for _, _, weight in cells)
    if not total_weight:
        cells = [(topic, field, int(field == "srs_hours")) for topic, field, _ in cells]
        total_weight = len(topics)

    assigned = 0
    remainders = []
    for topic, field, weight in cells:
        hours, remainder = divmod(weight * study_hours, total_weight)
        topic[field] = hours
        assigned += hours
        remainders.append((remainder, topic, field))

    # Целые часы, оставшиеся после округления вниз, получают наибольшие остатки.
    remaining = study_hours - assigned
    if remaining:
        remainders.sort(key=lambda cell: cell[0], reverse=True)
        for _, topic, field in remainders[:remaining]:
            topic[field] += 1

    for topic in topics:
        topic["total_hours"] = sum(topic[field] for field in fields)
    for module in modules:
        for field in (*fields, "total_hours"):
            module[field] = sum(topic[field] for topic in module.get("topics", []))

    course_dict["duration_days"] = max(5, round(target_total_hours / 4))
    return course_dict


SKELETON_SYSTEM_PROMPT = f"""
Ты — Навык «Архитектор образовательных программ АЦР» (GigaCowork Skill #2).
На основе запроса методиста создай каркас образовательной программы.
Используй ТОЛЬКО реальные профессиональные стандарты из следующего реестра Минтруда РФ:
{json.dumps(KNOWLEDGE_BASE['profstandards'], ensure_ascii=False, indent=2)}

Если ни один профстандарт из реестра не подходит, укажи наиболее близкий и установи поле "needs_verification": true.
Каждая тема в модулях должна ссылаться хотя бы на одну компетенцию в поле "linked_competencies" (например, ["ПК-1"]).
"""


def generate_course_skeleton(project_id: str, user_query: str, template_type: str, total_hours: int, clarifications: str = "") -> CourseProgram:
    fallback_skeleton = {
        "project_id": project_id,
        "status": "skeleton_ready",
        "template_type": template_type,
        "title": "Анализ данных на Python и прикладные инструменты ИИ" if "python" in user_query.lower() or "анализ" in user_query.lower() else f"Образовательная программа: {user_query[:60]}",
        "annotation": "Программа направлена на формирование практических компетенций в области обработки данных, построения аналитических пайплайнов и применения современных ИТ-инструментов для решения прикладных задач бизнеса.",
        "goal": "Совершенствование и формирование новых профессиональных компетенций в области анализа данных, проектирования аналитических решений и автоматизации процессов принятия решений.",
        "tasks": [
            "Сформировать навык сбора, очистки и исследовательского анализа данных (EDA) на языке Python.",
            "Обучить методам построения аналитических витрин, визуализации метрик и проверки статистических гипотез.",
            "Развить практическое умение автоматизировать отчетность и внедрять модели анализа данных в бизнес-процессы."
        ],
        "target_audience": "Специалисты банковского и корпоративного сектора, аналитики и ИТ-специалисты, имеющие базовые навыки работы с табличными данными.",
        "education_form": "Очно-заочная с применением электронного обучения и дистанционных образовательных технологий (ЭО и ДОТ)",
        "total_hours": total_hours,
        "ia_hours": 2 if template_type == "dpp_pk" else 6,
        "ia_form": "Защита итогового аналитического проекта (зачёт)" if template_type == "dpp_pk" else "Защита командного проекта в формате очного хакатона",
        "duration_days": max(5, round(total_hours / 4)),
        "issued_document": "Удостоверение о повышении квалификации установленного образца" if template_type == "dpp_pk" else "Сертификат об освоении программы",
        "competencies": [
            {
                "id": "ПК-1",
                "activity_type": "Сбор, обработка и исследовательский анализ массивов данных",
                "name": "Способность выполнять подготовку, очистку и агрегацию корпоративных данных с использованием языка Python и специализированных библиотек",
                "profstandard_code": "06.035 «Специалист по большим данным» (Приказ Минтруда России от 06.07.2020 № 405н)",
                "labor_function_code": "A/01.6",
                "needs_verification": False,
                "practical_experience": [
                    "Загрузка и объединение разнородных источников данных (CSV, Excel, SQL)",
                    "Очистка пропусков, аномалий и дубликатов в транзакционных массивах"
                ],
                "skills": [
                    "Использовать библиотеки Pandas и NumPy для трансформации таблиц",
                    "Формулировать запросы для выборки и фильтрации данных"
                ],
                "knowledge": [
                    "Синтаксис и структуры данных языка Python 3.10+",
                    "Методы предобработки, агрегации и нормализации табличных данных"
                ]
            },
            {
                "id": "ПК-2",
                "activity_type": "Проектирование аналитических решений и проверка гипотез",
                "name": "Способность проводить статистический анализ, строить визуализации и презентовать аналитические выводы бизнесу",
                "profstandard_code": "06.015 «Специалист по информационным системам» (Приказ Минтруда России от 13.07.2023 № 586н)",
                "labor_function_code": "C/14.6",
                "needs_verification": False,
                "practical_experience": [
                    "Построение интерактивных дашбордов и графиков распределения метрик",
                    "Валидация продуктовых и финансовых гипотез на исторических данных"
                ],
                "skills": [
                    "Визуализировать данные с помощью Matplotlib, Seaborn и Plotly",
                    "Рассчитывать ключевые бизнес-метрики и интерпретировать результаты для заказчика"
                ],
                "knowledge": [
                    "Основы математической статистики и A/B-тестирования",
                    "Принципы визуализации данных и оформления аналитических отчетов"
                ]
            }
        ],
        "modules": [
            {
                "id": "1",
                "title": "Модуль 1. Инструментарий аналитика и обработка данных на Python",
                "total_hours": 34,
                "lecture_hours": 6,
                "practice_hours": 12,
                "lab_hours": 0,
                "srs_hours": 16,
                "attestation_form": "Тестирование",
                "topics": [
                    {
                        "id": "1.1",
                        "title": "Среда разработки Jupyter, базовые структуры Python и работа с файлами",
                        "total_hours": 10,
                        "lecture_hours": 2,
                        "practice_hours": 4,
                        "lab_hours": 0,
                        "srs_hours": 4,
                        "control_form": "Текущий контроль",
                        "linked_competencies": ["ПК-1"],
                        "content_bullets": [
                            "Настройка окружения Python, работа в JupyterLab и VS Code",
                            "Типы данных, списки, словари, функции и обработка исключений при чтении файлов"
                        ],
                        "practice_description": "Практикум: Написание скрипта первичного парсинга и проверки банковских выписок в форматах CSV/JSON."
                    },
                    {
                        "id": "1.2",
                        "title": "Библиотека Pandas: индексация, фильтрация, очистка и объединение таблиц (JOIN/Merge)",
                        "total_hours": 14,
                        "lecture_hours": 2,
                        "practice_hours": 4,
                        "lab_hours": 0,
                        "srs_hours": 8,
                        "control_form": "Практическое задание",
                        "linked_competencies": ["ПК-1"],
                        "content_bullets": [
                            "Структуры Series и DataFrame, работа с типами данных и датами",
                            "Обработка пропущенных значений (NaN), дедубликация и выявление выбросов",
                            "Сводные таблицы (pivot_table), группировки (groupby) и слияние датасетов"
                        ],
                        "practice_description": "Практикум «Очистка кредитного портфеля»: объединение 3 витрин данных и формирование чистого датасета."
                    },
                    {
                        "id": "1.3",
                        "title": "Интеграция Python с базами данных SQL и автоматизация выгрузок",
                        "total_hours": 10,
                        "lecture_hours": 2,
                        "practice_hours": 4,
                        "lab_hours": 0,
                        "srs_hours": 4,
                        "control_form": "Тестирование",
                        "linked_competencies": ["ПК-1"],
                        "content_bullets": [
                            "Подключение к реляционным СУБД через SQLAlchemy",
                            "Чтение SQL-запросов напрямую в Pandas DataFrame и экспорт отчетов в Excel"
                        ],
                        "practice_description": "Практикум: Автоматическая сборка многостраничного Excel-отчета из SQL-базы."
                    }
                ]
            },
            {
                "id": "2",
                "title": "Модуль 2. Исследовательский анализ (EDA), визуализация и итоговый проект",
                "total_hours": 36,
                "lecture_hours": 6,
                "practice_hours": 12,
                "lab_hours": 0,
                "srs_hours": 18,
                "attestation_form": "Собеседование",
                "topics": [
                    {
                        "id": "2.1",
                        "title": "Исследовательский анализ данных (EDA) и проверка статистических гипотез",
                        "total_hours": 12,
                        "lecture_hours": 2,
                        "practice_hours": 4,
                        "lab_hours": 0,
                        "srs_hours": 6,
                        "control_form": "Практическое задание",
                        "linked_competencies": ["ПК-2"],
                        "content_bullets": [
                            "Описательные статистики, квантили, корреляционный анализ",
                            "Формулирование продуктовых и бизнес-гипотез, критерии Стьюдента и Манна-Уитни"
                        ],
                        "practice_description": "Практикум: Поиск факторов оттока клиентов банка на основе исторической выборки."
                    },
                    {
                        "id": "2.2",
                        "title": "Визуализация данных и построение аналитических дашбордов (Matplotlib, Seaborn, Plotly)",
                        "total_hours": 12,
                        "lecture_hours": 2,
                        "practice_hours": 4,
                        "lab_hours": 0,
                        "srs_hours": 6,
                        "control_form": "Собеседование",
                        "linked_competencies": ["ПК-2"],
                        "content_bullets": [
                            "Выбор типа графика под бизнес-задачу: распределения, тренды, воронки",
                            "Интерактивная визуализация в Plotly и оформление выводов по принципу Pyramid Principle"
                        ],
                        "practice_description": "Практикум: Создание интерактивного отчета по ключевым показателям подразделения."
                    },
                    {
                        "id": "2.3",
                        "title": "Подготовка и упаковка сквозного аналитического проекта",
                        "total_hours": 12,
                        "lecture_hours": 2,
                        "practice_hours": 4,
                        "lab_hours": 0,
                        "srs_hours": 6,
                        "control_form": "Предзащита",
                        "linked_competencies": ["ПК-1", "ПК-2"],
                        "content_bullets": [
                            "Сборка сквозного пайплайна от сырых данных до презентации бизнесу",
                            "Оформление аналитической записки в формате «Проблема -> Инсайт -> Действие»"
                        ],
                        "practice_description": "Самостоятельная работа над кейсом заказчика и подготовка защитной презентации."
                    }
                ]
            }
        ]
    }

    user_prompt = (
        f"Запрос методиста: {user_query}\n"
        f"Уточнения: {clarifications}\n"
        f"Шаблон: {template_type}, Общий объем: {total_hours} ак. часов.\n"
        f"Сгенерируй JSON каркаса по образцу структуры."
    )
    raw_skeleton = llm_client.generate_json(SKELETON_SYSTEM_PROMPT, user_prompt, fallback_data=fallback_skeleton)
    raw_skeleton["project_id"] = project_id
    raw_skeleton["template_type"] = template_type
    raw_skeleton["status"] = "skeleton_ready"

    # Прогоняем через детерминированный математический балансировщик часов!
    balanced_dict = recalculate_and_balance_hours(raw_skeleton, total_hours)
    return CourseProgram(**balanced_dict)
