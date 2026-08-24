# 0006. Graceful Handling of Excel File Lock Collisions

## Context
When exporting to `Master_Report.xlsx`, the operation may encounter Windows `PermissionError` (Errno 13) if the workbook is open in Microsoft Excel by an operator.

## Decision
Catch file lock exceptions and present the user with an intelligent retry modal offering two paths:
1. Retry the atomic write once the operator has closed Excel.
2. Save to a timestamped alternative file (e.g. `Master_Report_2026-08-24_1514.xlsx`) to prevent pipeline interruption.

## Why
This prevents runtime crashes, protects in-memory calculations from being discarded, and avoids spawning uncontrolled duplicated files unless explicitly requested.
