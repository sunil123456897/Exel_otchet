# Master-Report

Desktop application for automated accounting reconciliation, bank statement (РСЧ) consolidation, and curator report generation into Master Excel workbooks.

## Language

**Master-Report**:
The unified consolidation Excel workbook containing aggregated financial metrics, curator allocations, and reconciliation summaries.
_Avoid_: Final report, main spreadsheet, summary file

**RSCH (РСЧ)**:
Bank statement extract representing cash flow and transaction ledger entries across bank accounts.
_Avoid_: Bank sheet, payment export

**Curator**:
The account manager responsible for specific client portfolios and partner relationships.
_Avoid_: Manager, supervisor, agent

**Employee**:
An internal team member assigned to specific operational roles and payroll mappings.
_Avoid_: Worker, staff, user

**Reconciliation**:
The process of cross-matching transaction records from source bank statements with curator ledgers.
_Avoid_: Matching, alignment, sync

**Universal Mapper**:
Dynamic schema-mapping engine that translates varying column structures from external Excel files into normalized internal schemas.
_Avoid_: Column parser, file converter

**Customer Alias**:
An alternative legal or colloquial name mapped to a canonical client entity for unambiguous identification.
_Avoid_: Nickname, synonym, alternate name

**Swiss Financial Terminal**:
The UI design system prioritizing dense tabular data legibility, subtle pastel status badges, monospaced figures, and keyboard-first workflows.
_Avoid_: GUI skin, visual theme

**Pipeline**:
An isolated, testable domain workflow step executing a single end-to-end business operation (e.g. ingestion, consolidation, reconciliation, export).
_Avoid_: Controller method, script, processor

**Data Loss Audit**:
The domain mechanism detecting, logging, and reporting unmapped or divergent transactions to guarantee zero silent omission of financial records.
_Avoid_: Error log, reject list, discrepancy tracker

**Safe Atomic Exporter**:
The file generation component that writes output to a temporary file before an atomic rename, coupled with automated timestamped backups.
_Avoid_: File saver, direct writer, overwrite routine

**Worker Event Queue**:
The thread-safe messaging channel dispatching structured progress events and telemetry from background pipelines to the UI thread.
_Avoid_: Polling loop, direct callback, shared global state

**Matching Cascade**:
The multi-tiered resolution algorithm (exact normalized match → alias repository lookup → fuzzy token sort ratio) for attributing bank transactions to customer accounts.
_Avoid_: Heuristic parser, loose search, name guesser

**File Lock Collision**:
An operating system condition where a target spreadsheet cannot be overwritten because it is actively opened in Microsoft Excel or another external process.
_Avoid_: File error, write bug, crash

**Timeout Guard**:
A bounded asynchronous worker execution wrapper preventing external network shares (SMB) or slow filesystem operations from blocking process threads.
_Avoid_: Wait loop, freeze check, sleep retry

**Centralized Alias View**:
The dedicated configuration interface for deliberately authoring and reviewing persistent entity mapping rules.
_Avoid_: Inline quick editor, auto-assign popup

**Paginated Financial Grid**:
The high-performance tabular UI component displaying bounded slices (50/100 rows) backed by indexed SQLite queries.
_Avoid_: Infinite list, full memory table

**Pre-Flight Health Check**:
The startup diagnostic routine verifying network accessibility, SQLite integrity, and Excel template schema before operations commence.
_Avoid_: Error handler, crash logger

**Golden Verification Gate**:
The automated regression validation suite comparing generated Excel artifacts cell-by-cell against verified baselines.
_Avoid_: Manual QA, eyeball check

## Architecture (v6.0 Deep-Module Transformation)

### Core Deep Modules
1. **Canonical Normalization Engine** (`APP/core/domain/normalization.py`):
   - Single canonical decimal parser (`parse_decimal`) handling currencies, scientific notation, European comma/dot decimals, and negative parentheses.
   - Canonical token normalizer (`normalize_token_stream`, `normalize_canonical_text`) providing deterministic text normalization across Russian legal forms.

2. **Typed Domain Records** (`APP/core/domain/records.py`):
   - Strongly typed, immutable frozen dataclasses (`ConsolidatedFinancialRecord`, `RschStatementRecord`, `ReconciliationMatchItem`) replacing untyped tuples and dictionaries.

3. **Unified 4-Tier Matching Cascade Engine** (`APP/core/domain/matching.py`):
   - Tier 1: Exact normalized canonical name + exact amount.
   - Tier 2: Customer alias match via persistent resolver + exact amount.
   - Tier 3: High-confidence fuzzy match (Token Sort Ratio & Bigram Jaccard) within configurable monetary tolerance.
   - Tier 4: Unmapped fallback with structured reason and automated data loss auditing.

4. **Deep ExcelReportWriter Encapsulation** (`APP/core/infra/excel/`):
   - Complete encapsulation of `openpyxl` workbook manipulation, cell coordinate arithmetic, Swiss Financial styling, and formula injection protection behind declarative sheet specifications (`ReportSheetSpec`, `ReportCell`).
   - Atomic replace via PID-stamped temporary files, versioned backups in `backups/excel_outputs/`, and automated timestamped fallback on Excel file lock collisions.

5. **Deep Service Engines** (`APP/core/services/`):
   - `ConsolidationEngine`: Encapsulates curator file discovery, Calamine ingestion, domain rules, and atomic export.
   - `RschEngine`: Encapsulates RSCH bank statement parsing, date/account normalization, balance aggregation, and atomic export.
   - `ReconciliationEngine`: Encapsulates cross-matching attribution via `MatchingCascadeEngine` and structured report generation.

6. **Unified Event Bus & Controller Facade** (`APP/core/bootstrap.py`, `APP/core/app_controller.py`, `APP/ui/bridge.py`):
   - Single authoritative `WorkerEventQueue` shared between backend engines and UI bridge.
   - AppController acts as the single entry facade for UI operations (vacuum, reconciliation, consolidation, RSCH) eliminating direct SQLite queries or raw background thread spawns from UI components.

7. **Code Quality & Complexity Invariants**:
   - 100% of methods and functions strictly adhere to McCabe Cyclomatic Complexity $\le 15$.
   - Strict static typing with zero implicit `Any` across domain and UI layers.
   - Zero openpyxl imports in presentation and domain layers.
   - Bit-exact financial invariants verified against golden synthetic test suites.
