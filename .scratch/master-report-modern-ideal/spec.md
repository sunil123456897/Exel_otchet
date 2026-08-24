# Specification: Master-Report Modern Ideal

## Problem Statement

The financial and accounting operations team processes large volumes of bank statement extracts (РСЧ), curator portfolios, and employee allocations to generate the consolidated Master-Report workbook. The legacy system suffered from UI freezing during heavy processing, monolithic controller coupling, vulnerability to Windows file lock collisions when target Excel files were open, lack of strict guarantees against silent data omission for ambiguous entities, and performance degradation when browsing thousands of ledger rows.

## Solution

A modernized, high-performance financial accounting desktop platform built on the Clean Pipelines architecture and the Swiss Financial Terminal design system. The system features fast hybrid ingestion (calamine/polars) into a normalized SQLite WAL cache, a dedicated background worker thread communicating with the UI via a thread-safe event queue, a 3-tier customer-to-curator matching cascade with zero silent data omission, centralized alias management, an atomic Excel exporter with automated backups, pre-flight self-diagnostics, and a cell-by-cell Golden regression verification gate.

## User Stories

1. As an Accountant, I want to ingest multiple bank statement files (РСЧ) simultaneously without freezing the UI, so that I can monitor progress in real time while continuing to work.
2. As a Financial Auditor, I want the system to run a 3-tier matching cascade (Exact → Alias → Fuzzy $\ge 85\%$), so that known customers are matched automatically while ambiguous ones are flagged with a review status.
3. As an Accountant, I want all unmatched or divergent transactions to be routed to a dedicated Data Loss Audit log rather than dropped, so that no financial entries are silently lost.
4. As an Operations Manager, I want to manage customer aliases in a dedicated, secure view rather than inline in active tables, so that entity mappings are deliberate, reviewed, and protected against accidental edits.
5. As an Accountant, I want tables with thousands of financial rows to display smoothly via SQL pagination (50/100 rows) with instant search and status filtering, so that I can quickly inspect records without lag.
6. As a Financial Controller, I want the system to write Master-Report outputs atomically through temporary files and automatic versioned backups, so that power cuts or app crashes never corrupt production reports.
7. As an Accountant, I want a clear prompt when target Excel files are locked by another open Excel process, so that I can close Excel and retry or save a timestamped copy without losing calculated data.
8. As an Auditor, I want financial calculations and cell formatting to be verified cell-by-cell against golden baseline files, so that I have mathematical certainty of zero regression across updates.
9. As a System Administrator, I want the application to perform automated pre-flight diagnostics of SQLite integrity and network shares, so that environmental issues are detected before accounting workflows begin.
10. As an Accountant, I want automatic updates to preserve my custom configuration and alias dictionary, so that my customized rules are never overwritten by new version releases.
11. As an Operations Manager, I want network timeouts to prevent remote file scanning from hanging the application, so that offline or degraded network drives fail gracefully with clear status badges.
12. As an Accountant, I want monetary figures and currency balances to be displayed in tabular monospaced numbers with vertical decimal alignment, so that I can scan millions and pennies instantaneously.

## Implementation Decisions

### Architectural & Domain Layer
- **Clean Pipelines Architecture**: Decompose business operations into isolated domain pipelines (`ConsolidationPipeline`, `RschIngestionPipeline`, `ReconciliationPipeline`, `ExportPipeline`), reducing the controller to a lightweight mediator.
- **3-Tier Matching Cascade**: Implement matching logic that evaluates exact normalized strings first, checks the SQLite customer alias repository second, and evaluates token sort ratio fuzzy matching ($\ge 85\%$) third, flagging fuzzy matches with status `Warning / Needs Review`.
- **Data Loss Audit**: Capture all unmatched, divergent, or template-violating rows in a dedicated audit structure and workbook sheet to guarantee zero silent omission.

### Infrastructure & Storage Layer
- **Fast Reader & Hybrid Storage**: Utilize fast read parsers (`python-calamine` / `polars`) for file ingestion into SQLite, and `openpyxl` exclusively for producing styled, formula-rich Excel workbooks.
- **SQLite Relational WAL Storage**: Maintain relational schema tables (`sessions`, `source_files`, `staging_rows`, `reconciliation_matches`, `customer_aliases`, `audit_log`) in SQLite configured with `PRAGMA journal_mode=WAL;` and `PRAGMA synchronous=NORMAL;`.
- **Safe Atomic Exporter**: Enforce output writing to temporary (`.tmp`) files before atomic filesystem rename, coupled with automated timestamped backup generation in `backups/`.
- **File Lock Collision Strategy**: Intercept file permission errors when Excel files are locked and provide interactive retry or timestamped copy creation.
- **Network Timeout Guard**: Wrap SMB network share access in asynchronous worker calls with a 2.5-second timeout to prevent Windows system call thread lockups.

### UI & Presentation Layer
- **Threaded Worker & Event Queue**: Offload all heavy computation to worker threads communicating with the Flet UI via thread-safe progress and log events (`PipelineProgressEvent`, `LogMessageEvent`, `StatusChangedEvent`).
- **Centralized Alias View**: Maintain entity alias authoring within a dedicated administrative view (`aliases_view.py`) with explicit search, addition, and deletion controls.
- **Paginated Financial Grid**: Render high-volume datasets using server-side SQL pagination (`LIMIT / OFFSET`) with instant client-side filtering by status and customer.
- **Swiss Financial Terminal Compliance**: Enforce visual styling with monospaced numbers (`JetBrains Mono`), muted pastel status badges, compact row spacing, and keyboard shortcuts.

### Diagnostics & Update Layer
- **Pre-Flight Health Check**: Automatically validate network drive availability, SQLite cache integrity (`PRAGMA integrity_check`), and template integrity on application bootstrap.
- **Isolated Updates**: Ensure installer and update mechanisms preserve user configuration (`config.yaml`) and database state.

## Testing Decisions

- **Testing Seam**: The primary testing seam is the Pipeline layer (`ConsolidationPipeline`, `RschIngestionPipeline`, `ReconciliationPipeline`, `ExportPipeline`) and the `BackendBridge` event queue. This allows testing complete workflows end-to-end without UI rendering dependencies.
- **Good Test Standard**: Tests assert solely on externally observable outcomes—database state, generated Excel cell values and formulas, and emitted pipeline event streams—rather than internal helper methods.
- **Golden File Verification Gate**: Automated test harness comparing generated test workbooks against verified baseline files cell-by-cell.
- **Static Quality Gate**: Strict type checking via `mypy` and linting via `ruff` enforced before build packaging.

## Out of Scope

- Multi-tenant cloud SaaS deployment (the application is a standalone Windows desktop solution).
- Real-time online banking API integrations (ingestion remains file-based from exported bank statements).
- Arbitrary in-grid spreadsheet formula editing in the desktop UI.

## Further Notes

- Fully adheres to [`CONTEXT.md`](file:///e:/Dlia%20Dashi/Version5/CONTEXT.md), [`DESIGN.md`](file:///e:/Dlia%20Dashi/Version5/DESIGN.md), and architectural decisions ADR 0001 through ADR 0012 in `docs/adr/`.
