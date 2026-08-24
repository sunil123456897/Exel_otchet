# 10: Server-Side SQL LIMIT/OFFSET Pagination & In-DB Search

**What to build:** True server-side SQL pagination (`LIMIT / OFFSET`) in `StagingDataRepository` and parameterized SQL `LIKE` search in `CustomerAliasRepository` for instant response times ($<5$ms) without full table in-memory scans.

**Blocked by:** 09 (Clean Architecture Pipeline Decoupling & Consolidation Pipeline).

**Status:** ready-for-agent

- [x] `StagingDataRepository.fetch_paginated_staging(...)` executes SQL `LIMIT :limit OFFSET :offset` with status/query filters.
- [x] `CustomerAliasRepository.search_aliases(...)` queries SQLite with SQL `LIKE` filters.
- [x] `PaginatedFinancialGrid` queries repository directly for high-volume paginated chunks.
- [x] Automated tests verify repository SQL pagination and search query edge cases.
