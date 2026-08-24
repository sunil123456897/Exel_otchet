# 0002. Fast Excel Reader and Hybrid Storage Architecture

## Context
Processing large Excel bank statements (РСЧ) and curator workbooks via standard Pandas or OpenPyXL caused noticeable lag and high memory consumption during batch scans.

## Decision
Adopt a hybrid pipeline: use `python-calamine` / `polars` for ultra-fast read-only ingestion into a local SQLite transactional cache (`cache.db`), while using `openpyxl` strictly for producing stylized, formula-rich `Master_Report.xlsx` workbooks.

## Why
This provides up to 10-15x faster file reading with minimal RAM footprint while preserving rich formatting, cell formulas, and visual styling in the final Excel deliverables.
