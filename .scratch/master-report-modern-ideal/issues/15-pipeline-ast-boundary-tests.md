# 15: Clean Architecture Pipeline AST Boundary Tests

**What to build:** Add automated AST inspection tests in `tests/test_architecture_boundaries.py` asserting that `core.services.pipelines` does not import `openpyxl` or raw `sqlite3` cursors.

**Blocked by:** 13 (Pipeline Layering & Pure Token Sort Matching).

**Status:** ready-for-agent

- [x] AST test scans all `.py` files in `APP/core/services/pipelines/`.
- [x] Asserts 0 `openpyxl` or `openpyxl.*` imports.
- [x] Asserts 0 raw `sqlite3` cursor executions in service pipelines.
- [x] All boundary tests pass with 0 violations.
