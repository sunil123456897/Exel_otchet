# 01: Canonical Normalization and Typed Domain Records

**What to build:** A single, authoritative normalization engine that parses financial amounts into exact Decimal values and normalizes contractor/customer text strings, accompanied by typed domain data structures that replace untyped dictionary clumps across all ingestion and reconciliation workflows.

**Blocked by:** None (can start immediately).

**Status:** completed

- [x] Create canonical `parse_decimal` in `core.domain.normalization` that safely converts strings, floats, ints, and formatted currency into exact `Decimal` objects quantized to 2 decimal places.
- [x] Deprecate and route existing divergent parsing functions (`to_decimal`, `to_decimal_lenient`, `to_decimal_percent`, `to_decimal_soft`, `safe_decimal`) to the canonical implementation.
- [x] Create canonical `normalize_token_stream` in `core.domain.normalization` that strips punctuation, collapses whitespace, normalizes case, and standardizes legal entity abbreviations (ООО, ЗАО, ИП).
- [x] Introduce typed immutable domain records (`ConsolidatedFinancialRecord`, `RschStatementRecord`, `ReconciliationMatchItem`) with type-safe field access.
- [x] Ensure 100% backward compatibility with existing tests; verify `pytest -q` and `mypy --strict -p core -p ui` remain completely green.
