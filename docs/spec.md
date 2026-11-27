# Specification: Code Quality Gate Remediation — Complexity & File Cap Modularization

## Problem Statement

A rigorous static analysis audit using `code-quality-gate` identified code quality debt violating the project's 10 Invariants:
1. **File Length Violations (> 500 LOC)**: 8 files exceed the 500 LOC cap (`app_controller.py` at 883 LOC, `updater_model.py` at 755 LOC, `export_writer.py` at 752 LOC, `reconciliation/_collect.py` at 748 LOC, `rsch/_build.py` at 611 LOC, `reconciliation_view.py` at 602 LOC, `bridge.py` at 578 LOC, `logic_service.py` at 535 LOC).
2. **Cyclomatic Complexity Violations (McCabe > 20)**: 14 functions and methods have branching complexity exceeding 20 (notably `run_universal_reconciliation` with complexity 36, `ui/app.py:main` with 31, and view builders ranging from 21 to 27).
3. These violations increase cognitive load, elevate bug risk during future feature development, and hinder seamless AI and developer navigation.

## Solution

Systematically decompose monolithic modules and high-complexity functions using the **Decompose-First** playbook:
1. **Extract Pure Domain Strategies & Helpers**: Split complex branching scoring, matching cascades, and file processing into single-responsibility pure functions with McCabe complexity <= 15.
2. **Modularize Large Infrastructure & Domain Modules**: Break files exceeding 500 LOC into cohesive sub-packages and sub-modules with well-defined facades.
3. **Deconstruct UI View Builders**: Extract UI component widgets (filter toolbars, summary cards, action panels) from top-level view builder functions.
4. **Preserve 100% Behavioral Compatibility**: Maintain strict public API contracts, 0 `mypy --strict` errors, and ensure all 1139+ automated tests pass with green branch coverage.

## User Stories

1. As a software engineer, I want each source file to be under 500 LOC, so that code is modular, readable, and easy to maintain.
2. As a software engineer, I want cyclomatic complexity of all functions to be <= 15 (well below the maximum threshold of 20), so that control flow is flat, testable, and free of hidden edge-case bugs.
3. As a developer modifying the matching cascade, I want scoring logic separated from row collection, so that scoring rules can be tested in isolation.
4. As a developer working on report generation, I want Excel styling and data writing decoupled, so that changes in report layout do not risk breaking data calculation.
5. As a UI engineer, I want UI views broken down into composable component builders, so that individual view controls can be styled and tested independently.
6. As a DevOps engineer, I want the updater subsystem split into discrete network, validation, and execution modules, so that update failures can be precisely isolated and handled.
7. As an end user, I want the application behavior, visual theme, and performance to remain identical and rock-solid during and after all refactoring.

## Implementation Decisions

1. **Universal Mapping Subsystem (`universal_mapping`)**:
   - Decompose `run_universal_reconciliation` in `engine.py` into dedicated sub-routines: `_index_rows_by_exact_keys`, `_compute_fuzzy_candidates`, and `_build_match_result`.
   - Maintain full backwards compatibility with existing pipelines.

2. **Excel Export Subsystem (`export_writer`)**:
   - Extract formatting and style definitions into dedicated helper modules (`export_formatter.py` / `export_styles.py`).
   - Split `_append_data_rows` into row-type specific sub-handlers (header rows, summary rows, reconciliation rows).

3. **RSCH Ingestion & Generation (`rsch`)**:
   - Modularize `_build.py` and `_collect.py` into discrete steps: Workbook Header Reader, Row Normalizer, Summary Aggregator, and Worksheet Painter.

4. **Reconciliation Engine (`reconciliation/_collect.py`)**:
   - Extract `_score_pair` and candidate matching into a dedicated pure strategy module `reconciliation_scorer.py`.
   - Extract row construction and status categorization into `reconciliation_builder.py`.

5. **App Controller & Logic Service**:
   - Extract task-specific workflow coordinators (e.g., file processing lifecycle, batch session coordination) out of `app_controller.py` into cohesive domain services.

6. **Self-Updater Subsystem (`updater_model.py`)**:
   - Separate update manifest parsing, binary download verification (checksum check), and process execution into dedicated classes.

7. **UI Views & Application Bridge**:
   - Break large view functions in `reconciliation_view.py`, `universal_mapper_view.py`, `rsch_view.py`, `employees_view.py` into atomic component factories (e.g., `_build_filter_bar`, `_build_stats_card`, `_build_table_container`).
   - Group bridge domain methods into cohesive facades.

## Testing Decisions

- All refactorings are pure structural/architectural improvements: no external behaviour or public signature changes.
- Test against the highest existing seams: `pytest` suite of 1139 unit, integration, and golden tests.
- Every decomposition step must maintain `mypy --strict` with 0 findings and `ruff` lint check with 0 warnings.
- Run `ruff check --select C901 --config "lint.mccabe.max-complexity = 20"` to verify complexity reduction.

## Out of Scope

- New business features, new UI pages, or changing the Swiss Financial design tokens.
- Changes to database schemas or file format protocols.

## Further Notes

- Execution follows vertical slices / tickets 28–36 in dependency order.
