# Specification: Master-Report Ideal State Architecture (v6.0)

## Problem Statement

From the user's perspective, while Master-Report v5.6 performs its financial duties, the system has accumulated architectural debt from past mechanical refactorings:
1. Operational workflows (Curator Consolidation, Bank Statement processing, Transaction Reconciliation) are divided between dormant "Clean Architecture" pipelines that are never actually run, and a sprawling procedural chain of 15 service wrappers passing complex callback lambdas.
2. Excel output generation is fragile: openpyxl styling and cell positioning leak across eight separate infrastructure modules, causing occasional file collisions and formula injection vulnerabilities.
3. Financial amount parsing and customer name matching are duplicated across five different decimal conversion routines and four separate fuzzy algorithms, causing subtle discrepancies between standard reconciliation and the universal table mapper.
4. User interface operations sometimes stall because background workers spawn nested threads and the UI layer directly runs maintenance queries against the SQLite database.

## Solution

Transform Master-Report into a cohesive, deep-module architecture (v6.0):
1. **Deep Domain Engines**: Replace the disconnected shadow pipelines and procedural service wrappers with self-contained, deep use-case engines (`ConsolidationEngine`, `RschEngine`, `ReconciliationEngine`) that present a simple, 1-method execution interface while fully managing ingestion, rules calculation, and audit logging internally.
2. **Unified Excel Report Engine**: Completely encapsulate openpyxl, Swiss Financial styling, formula injection protection, versioned backups, and atomic file lock handling behind a single deep `ExcelReportWriter`.
3. **Canonical Normalization & 4-Tier Matching Cascade**: Consolidate all financial number parsing and string tokenization into a single canonical module, and unify bank reconciliation and universal table mapping onto a shared, calibrated 4-tier matching cascade.
4. **Single-Seam UI Bridge & Event Bus**: Establish a single shared worker event queue for all telemetry and background progress, ensuring the application controller is the sole facade for all backend operations with zero raw SQL execution in the UI layer.

## User Stories

1. As a financial accountant, I want curator consolidation to run through a unified domain engine, so that all calculation rules and data loss audits are executed consistently without hidden code paths.
2. As a financial accountant, I want bank statements (РСЧ) to be ingested and normalized by a single dedicated engine, so that statements of any size are parsed rapidly without UI stutter.
3. As an auditor, I want transaction reconciliation to use an identical matching algorithm whether running bank reconciliation or universal table matching, so that match rates and confidence scores are 100% reproducible.
4. As an auditor, I want every single source transaction that fails matching to be recorded in the Data Loss Audit with its original unparsed value, so that no revenue or expense record is ever silently omitted.
5. As a financial controller, I want Excel reports to be written atomically to temporary files before replacement, so that a sudden system crash or power outage never leaves a corrupted zero-byte spreadsheet.
6. As a financial controller, I want automatic versioned backups created before any target Excel file is overwritten, so that historical reporting states can always be restored.
7. As an operator running Excel concurrently, I want the application to gracefully detect when an output file is locked in Microsoft Excel, so that my work is saved under a timestamped alternative name instead of crashing or losing data.
8. As a security auditor, I want all cell inputs to be sanitized against Excel formula injection (`=`, `+`, `-`, `@`), so that untrusted external customer descriptions cannot execute malicious code when opened in Excel.
9. As an operator, I want numeric columns in generated Excel spreadsheets to automatically calculate `=SUM(...)` total formulas, so that audit totals can be verified directly in Excel without manual formula authoring.
10. As a software engineer, I want all internal financial sums and balances to strictly use Python `Decimal` quantized to 2 decimal places, so that IEEE-754 floating-point rounding errors never corrupt account ledgers.
11. As a software engineer, I want domain records represented as typed, immutable data structures rather than dictionaries with arbitrary Russian string keys, so that field access is validated by static type checkers.
12. As a software engineer, I want all `openpyxl` dependencies completely isolated inside the Excel export module, so that domain rules and UI views have zero coupling to spreadsheet rendering libraries.
13. As a developer modifying business logic, I want to execute and test full consolidation workflows through a simple request/response interface, so that I do not need to mock complex callback hierarchies.
14. As an end user, I want background tasks (consolidation, bank statement ingestion, reconciliation) to stream smooth percentage progress and current file indicators to the status bar, so that I always know the system is making progress.
15. As an end user, I want pressing `Escape` to reliably cancel long-running operations across network shares, so that the application never hangs if a remote network path becomes unresponsive.
16. As a system administrator, I want database maintenance operations (such as SQLite `VACUUM;`) orchestrated strictly by the application controller, so that database locks and transactions are handled safely.
17. As a developer navigating the codebase, I want every source file to remain under 450 lines of code with cyclomatic complexity $\le 15$, so that modules are easy to understand, review, and maintain.
18. As an operator, I want all sensitive local Windows paths, user account names, and network share paths redacted from log files, so that logs can be safely shared for diagnostics without exposing private infrastructure details.

## Implementation Decisions

### 1. Domain Engine Architecture
- **Consolidation Engine**: Merges file discovery, Calamine spreadsheet ingestion, financial validation, business rules calculation, audit logging, and report output behind `ConsolidationEngine.consolidate(request: ConsolidationRequest) -> ConsolidationResult`.
- **Rsch Engine**: Encapsulates bank statement workbook reading, sheet detection, row normalization, and balance aggregation into `RschEngine.process_statements(request: RschRequest) -> RschResult`.
- **Reconciliation Engine**: Merges standard curator-to-bank reconciliation, automated daily reconciliation, and cross-table reconciliation on top of the shared matching cascade.
- **Decommissioning Shadow Pipelines**: Deletes the unused `ConsolidationPipeline` and `SafeExportPipeline` classes from the codebase, eliminating confusing dead abstractions.

### 2. Excel Generation Subsystem
- **Single Report Writer Seam**: Replaces eight fragmented export files with a single deep `ExcelReportWriter` exposing `write_workbook(target_path, sheets, options) -> ExportResult`.
- **Domain Data Contract**: Callers pass high-level sheet specifications containing cell values, style designations (header, currency, status pill), and total column indices. No `openpyxl` objects cross the seam.
- **Resilient File I/O**: The writer handles temporary PID-stamped file creation, atomic replacement, backup directory pruning, and fallback timestamp routing upon `PermissionError` (locked file).

### 3. Normalization and Matching Cascade
- **Canonical Parsing Module**: Creates `core.domain.normalization` providing a single battle-tested decimal parsing function and a canonical token normalizer.
- **4-Tier Cascade Matching Engine**:
  - Tier 1: Exact match on normalized amount and canonical identifier.
  - Tier 2: Customer alias lookup against SQLite repository.
  - Tier 3: Calibrated token-sort and bigram fuzzy matching with configurable monetary tolerance.
  - Tier 4: Unmapped transaction registration in Data Loss Audit.
- **Typed Domain Models**: Introduces immutable dataclasses for financial records, replacing dictionary clumps.

### 4. UI Bridge and Event System Harmonization
- **Single Event Bus**: A single `WorkerEventQueue` is instantiated during bootstrap and shared across all engines and the UI state listener.
- **Controller Facade**: `AppController` serves as the sole external seam for backend operations. `BackendBridge` acts purely as an adapter between the UI state and controller commands.
- **Thread Locality**: Background worker threads are managed uniformly by the controller's thread pool executor, eliminating nested thread creation.

### 5. Complexity Remediation
- Decomposes the four functions exceeding McCabe complexity 15 (`validate_row`, `_classify_header_structure`, `_build_data_row_payload`, `get_local_copy`) into cohesive pure helper functions with complexity $\le 10$.

## Testing Decisions

- **Seam Selection**: All verification tests hit the highest public seams: `AppController`, the domain engines, and `ExcelReportWriter`. Tests assert on observable outcomes (data rows, return codes, generated file contents, and emitted progress events) rather than internal implementation state.
- **Test Integrity**: Every refactored module must maintain 100% backward compatibility with the existing 1166 unit and integration tests.
- **Static Typing & Quality Gates**: Every change must satisfy `mypy --strict` with zero findings and `ruff check --select C901 --config "lint.mccabe.max-complexity = 15"` with zero complexity violations.
- **Prior Art**: Builds on the golden workbook verification tests in `tests/test_golden_verification.py` and the pipeline unit tests in `tests/test_pipelines.py`.

## Out of Scope

- Introducing new third-party GUI frameworks or altering the Swiss Financial Terminal visual theme.
- Modifying underlying SQLite table schemas or database migrations.
- Changing user-facing configuration formats in `config.yaml` or `employees.yaml`.

## Further Notes

- Implementation proceeds across vertical tracer-bullet slices in dependency order (Tickets 01 through 08).
- Each ticket is designed to be independently verifiable and maintain continuous CI green status.
