# 07: Cyclomatic Complexity Remediation Gate

**What to build:** Refactor all four functions exceeding McCabe complexity 15 into cohesive sub-functions, enforcing a strict maximum complexity threshold of 15 across the entire repository.

**Blocked by:** 06: Unified Event Bus and Controller Facade

**Status:** ready-for-agent

- [ ] Refactor `validate_row` in `APP/core/domain/validator.py` (complexity 18 -> $\le 10$) by extracting `_has_content`, `_contains_header_words`, and `_has_excessive_junk_markers`.
- [ ] Refactor `_classify_header_structure` in `APP/core/infra/ingestion/headers.py` (complexity 16 -> $\le 10$) by extracting column mapping and missing key validation helpers.
- [ ] Refactor `_build_data_row_payload` in `APP/core/infra/ingestion/rows.py` (complexity 19 -> $\le 10$) by separating numeric field coercion from warning aggregation.
- [ ] Refactor `get_local_copy` in `APP/core/infra/utils.py` (complexity 19 -> $\le 8$) by extracting `_resolve_remote_file_stat` with timeout handling.
- [ ] Verify `ruff check --select C901 --config "lint.mccabe.max-complexity = 15" APP` exits with 0 errors across the entire repository.
- [ ] Verify that all existing unit tests in `tests/test_validator.py`, `tests/test_ingestion_headers.py`, and `tests/test_utils.py` pass without changes.
