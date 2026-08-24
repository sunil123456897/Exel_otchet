# 05: Centralized Customer Alias Management View

**What to build:** A dedicated administrative interface in the Aliases view (`aliases_view.py`) for creating, searching, editing, and deleting persistent customer-to-curator entity aliases in SQLite, ensuring that all alias rules are authored deliberately without accidental inline edits.

**Blocked by:** 04: 3-Tier Matching Cascade & Data Loss Audit Engine

**Status:** ready-for-agent

- [x] Complete CRUD operations for customer aliases in the dedicated Aliases view.
- [x] Instant search and filter across customer aliases in SQLite.
- [x] Direct navigation cue from Unmapped items in Reconciliation view to the Aliases view.
- [x] UI styled strictly according to the Swiss Financial Terminal design system.
- [x] Automated tests verify alias repository transactions and search queries.
