# 0005. Three-Tier Matching Cascade for Customer and Curator Reconciliation

## Context
Customer and contractor names in raw bank statements (РСЧ) frequently contain typographical variations, differing legal prefixes (ООО vs ИП), and colloquial abbreviations, making purely exact string matching brittle.

## Decision
Implement a 3-tier cascade in the reconciliation engine:
1. Normalized exact matching (trimmed, case-folded, stripped punctuation).
2. Customer Alias repository lookup (persisted dictionary in SQLite).
3. Fuzzy string matching (token sort ratio $\ge 85\%$) flagged with status `Warning / Needs Review`. Transactions below threshold are routed to `Unmapped` for explicit operator resolution.

## Why
This automates the vast majority of routine reconciliations while preventing false-positive assignments and maintaining 100% auditable accounting transparency.
