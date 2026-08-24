# 0010. SQL-Backed Paginated Data Grid for Large Datasets

## Context
Rendering thousands of table rows simultaneously in the Flet UI tree degrades framerates and causes memory bloat when displaying large monthly bank statements (РСЧ).

## Decision
Implement pagination (50/100 rows per page) powered by SQLite indexed queries (`LIMIT / OFFSET`) with instant server-side search and status filtering (`All`, `Only Mismatches`, `Only Verified`).

## Why
This maintains a fluid 60 FPS UI experience adhering to the Swiss Financial Terminal design system, ensures instant page transitions, and enables operators to isolate discrepancies efficiently.
