# 02: Unified 4-Tier Matching Cascade Engine

**What to build:** A single, shared matching cascade engine that attributes transactions to counterparties across both bank statement reconciliation and the universal table mapper using a calibrated four-tier resolution process: Exact -> Alias -> Fuzzy -> Data Loss Audit.

**Blocked by:** 01: Canonical Normalization and Typed Domain Records

**Status:** ready-for-agent

- [ ] Create `MatchingCascadeEngine` in `core.domain.matching` implementing:
  - Tier 1: Exact match on normalized canonical identifier and exact amount.
  - Tier 2: Customer alias lookup against `CustomerAliasRepository`.
  - Tier 3: Fuzzy matching evaluating Token-Sort Ratio ($\ge 85\%$) and Bigram Jaccard similarity ($\ge 0.80$) within configured monetary tolerance.
  - Tier 4: Unmapped transaction registration in `DataLossAudit` with structured reason and raw original value.
- [ ] Unify standard bank statement reconciliation and Universal Mapper to execute against this shared matching engine instead of independent algorithms.
- [ ] Expose clean, small interface `match(source_a, source_b, options) -> CascadeMatchResult`.
- [ ] Verify that all existing reconciliation and universal mapper tests pass without regressions.
