# 0011. Pre-Flight Diagnostics and Safe Auto-Update Isolation

## Context
Environmental discrepancies across accountant workstations—including broken SMB network mappings, corrupted SQLite cache files, or template drift—lead to hard-to-debug runtime failures.

## Decision
Execute an automated pre-flight health check on startup to verify network drive availability, SQLite cache integrity (`PRAGMA integrity_check`), and Excel template schema sanity. Isolate updater routines to never overwrite user-configured `config.yaml` or custom alias databases during upgrades.

## Why
This catches 99% of environment and configuration failures before financial calculations begin and guarantees user settings persist safely across version upgrades.
