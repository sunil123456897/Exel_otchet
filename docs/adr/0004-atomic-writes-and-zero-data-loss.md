# 0004. Atomic Writes, Backups, and Zero Silent Data Loss

## Context
Writing directly to the target Excel file risks corrupting mission-critical financial workbooks if the application crashes or power is lost during a write cycle. Additionally, unmapped bank transactions risk being silently dropped.

## Decision
Enforce safe export mechanics: write to a temporary file (`.tmp`) before atomic filesystem renaming, generate timestamped backups in `backups/`, and isolate all unmapped or divergent transactions in a dedicated Data Loss Audit log and workbook sheet.

## Why
This guarantees file integrity against corruption, provides instantaneous rollback, and ensures zero financial transactions are lost or unaccounted for during automated reconciliation.
