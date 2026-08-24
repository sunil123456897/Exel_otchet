# 0008. SQLite WAL Mode and Normalized Relational Storage

## Context
Concurrent access from background worker threads and the UI layer caused intermittent database lock contention, and floating-point representations posed risks of accounting precision loss.

## Decision
Configure SQLite with `PRAGMA journal_mode=WAL;` and `PRAGMA synchronous=NORMAL;`. Persist financial figures as exact decimal-compatible strings/integers within normalized relational schema tables (`sessions`, `source_files`, `staging_rows`, `reconciliation_matches`, `customer_aliases`, `audit_log`).

## Why
WAL mode enables simultaneous multi-reader and single-writer concurrency without lockouts, while normalized relational storage provides fast SQL aggregations and mathematical precision.
