# 01: Pre-Flight Health Diagnostics & SQLite WAL Foundation

**What to build:** An automated startup diagnostic system that initializes the SQLite database with WAL mode (`PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;`), validates schema integrity, and tests SMB network share reachability via the 2.5-second Timeout Guard, reporting real-time status to the Swiss Financial Terminal UI status bar without blocking application launch.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [x] SQLite cache connection configured with WAL journal mode and normal synchronization.
- [x] Pre-flight health check runs on background thread upon bootstrap.
- [x] SMB network drive reachability evaluated with 2.5s timeout guard.
- [x] Status bar displays real-time health badges (Database OK, Q:/Z: status).
- [x] Automated tests verify WAL configuration and timeout guard behavior.
