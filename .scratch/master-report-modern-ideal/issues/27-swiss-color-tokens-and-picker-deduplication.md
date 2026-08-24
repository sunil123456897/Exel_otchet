# 27: Swiss Color Tokens & Picker Deduplication

**What to build:**
Eliminate hardcoded `color="#ffffff"` literals across all views, replacing them with `ft.Colors.WHITE` / `AppTheme.TEXT_MAIN`. Extract duplicated file picking routines in `universal_mapper_view.py` into a unified helper.

**Blocked by:** 26: Settings Encapsulation & Law of Demeter

**Status:** ready-for-agent

- [x] All `color="#ffffff"` string literals replaced with semantic design tokens or `ft.Colors.WHITE`.
- [x] `universal_mapper_view.py` file selection logic unified without duplication.
- [x] Strict mypy, ruff, and all 1135+ tests pass 100% green.
