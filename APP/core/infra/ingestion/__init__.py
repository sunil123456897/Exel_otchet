"""Ingestion subpackage — декомпозиция движка чтения Excel.

Модули:
- constants — маркеры мусорных строк, порядки шаблонов, наборы полей
- dates     — извлечение и фильтрация дат имён листов
- headers   — HeaderDetectionMixin: поиск и классификация строк заголовков
- rows      — RowProcessingMixin: валидация, коэрция и сборка строк данных

Публичный API остаётся в ``core.infra.ingestion_reader`` (фасад).
"""
