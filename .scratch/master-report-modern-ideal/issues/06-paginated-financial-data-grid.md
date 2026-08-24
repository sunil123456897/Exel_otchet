# 06: SQL-Backed Paginated Financial Data Grid

**What to build:** A high-performance paginated tabular grid component displaying large financial datasets (50/100 rows per page) powered by SQLite indexed queries (`LIMIT / OFFSET`) with instant server-side search, status filters (`All`, `Only Mismatches`, `Only Verified`), and monospaced number alignment in compliance with `DESIGN.md`.

**Blocked by:** 04: 3-Tier Matching Cascade & Data Loss Audit Engine

**Status:** ready-for-agent

- [x] Paginated grid renders large datasets (5000+ rows) at fluid 60 FPS without memory spikes.
- [x] Instant search filtering and status chips query SQLite directly in $<5$ms.
- [x] Tabular numbers rendered in monospaced font with vertical decimal point alignment.
- [x] Automated tests verify pagination calculations, query generation, and edge-case offsets.
