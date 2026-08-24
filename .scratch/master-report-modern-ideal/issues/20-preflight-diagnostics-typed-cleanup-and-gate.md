# 20: Preflight Diagnostics Typed Cleanup & Verification Gate

**What to build:** Clean up `PreFlightHealthChecker._get_connection()` to strictly resolve connections through typed interfaces without deep reflection/duck-typing probing, and run full quality gates (strict mypy, ruff, golden test suite).

**Blocked by:** 17, 18, 19.

**Status:** ready-for-agent

- [x] `PreFlightHealthChecker._get_connection` simplified to typed dispatch.
- [x] Strict mypy passes clean with 0 errors.
- [x] Ruff check passes with 0 warnings.
- [x] All golden regression tests and full test suite pass 100% green.
