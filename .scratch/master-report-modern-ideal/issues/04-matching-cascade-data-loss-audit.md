# 04: 3-Tier Matching Cascade & Data Loss Audit Engine

**What to build:** An automated reconciliation engine that attributes raw bank statement entries to customer accounts and curators using a 3-tier cascade: exact normalized string matching, SQLite alias repository lookup, and fuzzy token sort matching ($\ge 85\%$). All unmatched or divergent items are routed to the Data Loss Audit log and rendered with explicit status badges (`Success`, `Warning`, `Error`) in the Reconciliation view.

**Blocked by:** 03: Fast Bank Statement (РСЧ) Ingestion Pipeline & Hybrid Storage

**Status:** ready-for-agent

- [x] 3-tier cascade executes sequentially (Exact → Alias → Fuzzy $\ge 85\%$).
- [x] Ambiguous matches ($\ge 85\%$) flagged with `Warning / Needs Review` status.
- [x] Transactions below threshold categorized as `Unmapped` without silent drop.
- [x] Reconciliation view displays status breakdown and audit summary.
- [x] Automated tests verify matching accuracy and edge-case score thresholds.
