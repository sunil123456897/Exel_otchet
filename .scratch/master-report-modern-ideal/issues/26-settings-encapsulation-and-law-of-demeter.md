# 26: Settings Encapsulation & Law of Demeter

**What to build:**
Encapsulate configuration reads and saves behind `BackendBridge` methods (`get_paths_config()`, `get_network_config()`, `get_backup_config()`, `save_app_settings(...)`), eliminating direct manipulations of `bridge.cfg_ctl.config` in `settings_view.py` and `reconciliation_view.py`.

**Blocked by:** 25: Database Health Badge in Status Bar

**Status:** ready-for-agent

- [x] `BackendBridge` exposes typed getters and a unified `save_app_settings(dict)` mutation method.
- [x] `settings_view.py` and `reconciliation_view.py` access config exclusively via bridge methods.
- [x] Automated tests verify setting persistence without direct controller leakage.
