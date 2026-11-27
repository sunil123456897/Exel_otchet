"""Общие константы движка ingestion.

Вынесены из ingestion_reader.py: используются и mixin'ами заголовков,
и mixin'ом строк, поэтому живут в нейтральном модуле без циклических
импортов.
"""

from __future__ import annotations

import re

MAX_HEADER_SCAN_ROWS = 6000

TRASH_KEYWORDS = (
    "c16",
    "d16",
    "название клиента",
    "согласно платежному",
    "процентном формате",
    "итого",
    "всего",
    "итог",
    "итог дня",
    "итоги дня",
)
# Pre-compiled trash-row detector: is_trash_row used to rebuild this
# regex (re.escape + re.search) once per cell × keyword — the profiler
# showed it dominated ingestion (~86% of wall time on a 10-file batch,
# 2.27M re.escape calls). Compiling the alternation once collapses
# that to a single regex search per cell. Word boundaries are kept via
# the same lookarounds so matching semantics are unchanged.
TRASH_PATTERN = re.compile(
    r"(?<![а-яёa-z0-9])(?:"
    + "|".join(re.escape(tk) for tk in TRASH_KEYWORDS if tk)
    + r")(?![а-яёa-z0-9])"
)

NUMERIC_FIELDS = frozenset(
    {
        "amount",
        "income",
        "expense",
        "total",
        "transit_obligation",
        "commission",
        "percent_broker",
        "percent_broker2",
        "broker1",
        "broker2",
        "exchange_rate",
        "currency_amount",
    }
)

PREFERRED_HEADER_ORDER = (
    "customer",
    "contractor",
    "amount",
    "income",
    "expense",
    "commission",
    "total",
    "transit_obligation",
    "percent_broker",
    "broker1",
    "percent_broker2",
    "broker2",
    "exchange_rate",
    "currency_amount",
    "currency",
    "filters",
)
# ponytail: тот же список, другое имя. PREFERRED задаёт порядок дисплея
# заголовков в каноническом выводе, STRICT — контракт шаблона для валидации
# структуры (required keys, column order, unexpected columns). Сейчас
# идентичны; разойдутся, если формат шаблона изменится — тогда развести.
STRICT_TEMPLATE_ORDER = PREFERRED_HEADER_ORDER
STRICT_OPTIONAL_KEYS = frozenset(
    {
        "filters",
        "transit_obligation",
        "percent_broker2",
        "exchange_rate",
        "currency_amount",
        "currency",
        "income",
        "expense",
    }
)
STRICT_SOFT_MISSING_KEYS = frozenset({"filters"})
STRICT_HELPER_HEADERS = frozenset(
    {
        "итог дня",
        "итоги дня",
        "итоги дня (данные колонка должна быть скрытой)",
        "итоги дня (данная колонка должна быть скрытой)",
        "оплата постащику, выплата зарплатного реестра",
        "список р/с",
    }
)

DEFAULT_SH1_MARKERS: dict[str, str] = {
    "source": "Источник",
    "amount": "сумма платежа",
    "broker1": "посредник 1(кэш)",
    "broker2": "посредник 2",
    "commission": "комиссия",
    "contractor": "Исполнитель",
    "currency": "валюта",
    "currency_amount": "сумма",
    "exchange_rate": "курс",
    "customer": "Заказчик",
    "expense": "расход",
    "filters": "фильтры",
    "income": "приход",
    "percent_broker": "% посредника",
    "transit_obligation": "отправка транзитных обязательств",
    "total": "итог",
}
