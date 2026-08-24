# 12: Swiss Financial UI Polish, Runtime Pipeline Wiring & Verification Gate

**What to build:** Polish UI components with strict Swiss Financial Terminal design tokens (`Slate 500 #64748B`, `Slate 200 #E2E8F0`, 8px spacing), wire domain pipelines directly into `AppController` and `BackendBridge`, and verify the complete quality gate (strict mypy, ruff, golden test suite).

**Blocked by:** 09, 10, 11.

**Status:** ready-for-agent

- [x] `paginated_grid.py` uses semantic tokens from `ui.theme.AppTheme` and conforms to the 8px grid scale.
- [x] `AppController` and `BackendBridge` delegate core operations directly to domain pipelines.
- [x] Mypy strict type checking passes with 0 errors (`clean (zero-tolerance mode)`).
- [x] Ruff linting passes with 0 warnings.
- [x] All golden file regression tests and full test suite (1110+ tests) pass 100% green.
