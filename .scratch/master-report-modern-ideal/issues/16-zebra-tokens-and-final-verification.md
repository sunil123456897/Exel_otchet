# 16: Swiss UI Zebra Tokens & Full Verification Gate

**What to build:** Update table row background styling in `aliases_view.py` and `reconciliation_view.py` to use `AppTheme.LIGHT_SURFACE_VARIANT` / `AppTheme.DARK_SURFACE_VARIANT`, and verify the complete quality gate (strict mypy, ruff, golden test suite).

**Blocked by:** 14, 15.

**Status:** ready-for-agent

- [x] `aliases_view.py` and `reconciliation_view.py` use semantic zebra striping tokens.
- [x] Mypy strict passes clean in zero-tolerance mode.
- [x] Ruff check passes with 0 warnings.
- [x] All 55 golden tests and full pytest suite pass 100% green.
