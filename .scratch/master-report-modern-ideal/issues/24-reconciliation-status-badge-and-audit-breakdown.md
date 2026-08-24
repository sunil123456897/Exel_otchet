# 24: Reconciliation Status Badge Mapping & Audit Breakdown

**What to build:**
Update `reconciliation_view.py` so that ambiguous `FUZZY` matches are rendered with the `"warning"` status badge (amber background) instead of green, and display an aggregated audit breakdown KPI strip at the top of the results section (Exact, Alias, Fuzzy, Unmapped).

**Blocked by:** 23: Swiss Financial Typography & Discovery Service Delegation

**Status:** ready-for-agent

- [x] `FUZZY` reconciliation matches display with amber `"warning"` badge.
- [x] Top breakdown displays counts for Exact, Alias, Fuzzy, and Unmapped transactions.
- [x] UI appearance tested and verified across dark and light modes.
