# 11: Complete Alias CRUD & Contextual Discrepancy Quick-Actions

**What to build:** Complete CRUD support in the Customer Aliases view (including inline Edit/Update dialog) and direct contextual quick-action buttons on unmapped items in the Reconciliation view to register aliases in 1 click.

**Blocked by:** 10 (Server-Side SQL LIMIT/OFFSET Pagination & In-DB Search).

**Status:** ready-for-agent

- [x] `CustomerAliasRepository.update_alias(...)` supports editing existing alias mappings.
- [x] `aliases_view.py` provides inline editing modal/controls for existing alias records.
- [x] `reconciliation_view.py` renders a direct `+ Создать синоним` action button on each unmapped row.
- [x] Clicking the action button pre-fills the alias form and navigates smoothly.
- [x] Automated UI and repository tests verify alias update and navigation flows.
