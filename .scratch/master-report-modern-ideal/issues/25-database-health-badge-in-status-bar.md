# 25: Database Health Badge in Status Bar

**What to build:**
Add an explicit SQLite WAL database health indicator badge to `status_bar.py` (Database OK / Degraded / Offline) reading dynamically from `AppState.preflight_report.database`.

**Blocked by:** 24: Reconciliation Status Badge Mapping & Audit Breakdown

**Status:** ready-for-agent

- [x] Status bar renders a dedicated SQLite status badge next to network drive indicators.
- [x] Tooltip provides detailed health check message.
- [x] Status updates reactively upon diagnostics refresh.
