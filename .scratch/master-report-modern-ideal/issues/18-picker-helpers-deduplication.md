# 18: FilePicker Service Extraction & UI Deduplication

**What to build:** Create `APP/ui/components/picker_helpers.py` with `get_or_create_file_pickers(page, count=2)` and replace duplicated picker lookup logic in `reconciliation_view.py`, `rsch_view.py`, `universal_mapper_view.py`, and `employees_view.py`.

**Blocked by:** None.

**Status:** ready-for-agent

- [x] `get_or_create_file_pickers` extracted into `APP/ui/components/picker_helpers.py`.
- [x] Duplicated picker logic in `reconciliation_view.py`, `rsch_view.py`, `universal_mapper_view.py`, and `employees_view.py` replaced.
- [x] UI test suite passes 100% green.
