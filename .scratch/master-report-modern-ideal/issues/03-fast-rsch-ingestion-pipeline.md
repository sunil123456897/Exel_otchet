# 03: Fast Bank Statement (РСЧ) Ingestion Pipeline & Hybrid Storage

**What to build:** An ultra-fast bank statement ingestion pipeline leveraging fast read parsers (`python-calamine` / `polars`) to parse large monthly RSCH Excel files and store normalized rows in SQLite staging tables with exact decimal representations, connected to the RSCH view with live streaming progress.

**Blocked by:** 02: Thread-Safe Worker Event Queue & Reactive UI Progress

**Status:** ready-for-agent

- [x] Fast read parser integration parses RSCH files up to 10x faster than legacy reader.
- [x] Financial figures stored in SQLite staging tables as exact decimals without floating-point inaccuracies.
- [x] RSCH view triggers ingestion with real-time file-by-file progress streaming.
- [x] Automated tests verify parsing fidelity across varying bank statement layouts.
