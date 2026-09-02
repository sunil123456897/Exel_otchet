# 08: Golden Regression Quality Gate and Verification

**What to build:** Comprehensive end-to-end regression validation and quality gate verification ensuring that all architectural transformations maintain bit-exact financial accuracy, zero openpyxl leaks, zero type errors, zero dead code, and full compliance with the 10 Invariants.

**Blocked by:** 01: Canonical Normalization and Typed Domain Records, 02: Unified 4-Tier Matching Cascade Engine, 03: Deep ExcelReportWriter Encapsulation, 04: Deep ConsolidationEngine and Shadow Pipeline Deletion, 05: Deep RschEngine and ReconciliationEngine Consolidation, 06: Unified Event Bus and Controller Facade, 07: Cyclomatic Complexity Remediation Gate

**Status:** ready-for-agent

- [ ] Execute full unit and integration test suite: `.venv\Scripts\python.exe -m pytest -q` passes with 100% green exit code 0 across 1166+ tests.
- [ ] Run strict static type checking: `.venv\Scripts\python.exe -m mypy -p core -p ui --strict` exits with 0 findings across all source files.
- [ ] Run linter and complexity audit: `.venv\Scripts\python.exe -m ruff check --select C901 --config "lint.mccabe.max-complexity = 15" APP tools tests` exits with 0 warnings.
- [ ] Verify zero `openpyxl` imports outside of `core/infra/excel/`.
- [ ] Verify that all source files remain strictly under 450 lines of code.
- [ ] Run golden spreadsheet verification comparing generated Excel artifacts cell-by-cell against verified baselines.
- [ ] Update `CONTEXT.md` and repository documentation reflecting the v6.0 deep-module architecture.
