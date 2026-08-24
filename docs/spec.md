# Specification: Master-Report Modern Ideal Architecture & Hardening

## Problem Statement

The consolidation and reconciliation workflow requires strict adherence to Clean Architecture boundaries, zero silent data loss, resilient file I/O, server-side SQL pagination, and interactive discrepancy resolution. Recent code review identified layering leaks in service pipelines, incomplete domain pipeline integration in `AppController`, in-memory pagination bottlenecks, and missing contextual alias quick-actions on unmapped reconciliation rows.

## Solution

1. **Clean Architecture Boundary Hardening**:
   - Service pipelines (`ConsolidationPipeline`, `RschIngestionPipeline`, `ReconciliationPipeline`, `SafeExportPipeline`) strictly orchestrate business logic, delegating raw I/O and SQL queries to `core.infra` repositories.
   - Controllers (`AppController`, `BackendBridge`) act as pure lightweight mediators dispatching commands to domain pipelines.
2. **Server-Side SQL Pagination & In-DB Search**:
   - `StagingDataRepository` and `CustomerAliasRepository` execute server-side `LIMIT / OFFSET` and `LIKE` queries directly in SQLite, guaranteeing fluid 60 FPS UI rendering for high-volume datasets.
3. **Interactive Discrepancy Resolution & Alias CRUD**:
   - Reconciliation view provides 1-click quick-action cues on unmapped rows to register aliases immediately.
   - Centralized Alias View provides complete CRUD (Create, Read, Update, Delete) with instant SQL search.
4. **Swiss Financial Terminal Design Polish**:
   - UI components use strict semantic color tokens (`Slate 500 #64748B`, `Slate 200 #E2E8F0`, pastel badges) and adhere to the 8px grid scale.

## User Stories

1. As a curator, I want high-volume datasets (5,000+ rows) to load instantly with server-side SQL pagination, so that the UI never freezes or stutters.
2. As a curator, I want to search and filter customer aliases directly against the SQLite database on keystroke, so that searches complete in under 5ms.
3. As a curator, I want to edit existing alias mappings inline without deleting and re-creating them, so that I can correct typos quickly.
4. As a curator, I want 1-click navigation from unmapped items in the Reconciliation view to create a new alias, so that I can resolve unmatched counterparties immediately.
5. As a developer, I want domain pipelines isolated from raw file I/O and SQL mutations, so that domain logic remains 100% testable without database or filesystem mocks.
6. As a developer, I want `AppController` to delegate operations to dedicated domain pipelines, so that the controller remains lean and maintainable.
7. As a QA engineer, I want automated architecture boundary tests, golden test suites, and strict mypy gates to pass with zero errors, so that regressions are blocked before release.

## Implementation Decisions

1. **Pipeline & Layering Decoupling**:
   - `ConsolidationPipeline`: Extracted into `core.services.pipelines.consolidation_pipeline.py`.
   - `SafeExportPipeline`: Delegates actual spreadsheet writing to `core.infra.export_writer` / `excel_backup`.
   - `RschIngestionPipeline`: Delegates SQLite session storage to `core.infra.staging_repo` and `session_repo`.
   - `ReconciliationPipeline`: Uses domain dataclasses (`CuratorRow`, `ReconciliationResult`) and descriptive variable naming.
2. **SQL-Backed Paginated Data Grid**:
   - `StagingDataRepository.fetch_paginated_staging(...)` executes `SELECT ... LIMIT :limit OFFSET :offset`.
   - `CustomerAliasRepository.search_aliases(query, limit, offset)` executes parameterized `LIKE` query.
3. **Contextual Discrepancy Quick-Actions**:
   - Unmapped table rows in `reconciliation_view.py` feature a direct `+ Создать синоним` action button that pre-fills the alias modal.
4. **Swiss Financial Terminal UI Consistency**:
   - Replace all ad-hoc Flet colors with tokens in `ui.theme.AppTheme` and enforce 8px spacing rules.

## Testing Decisions

1. **Boundary & Layering Tests**: Assert that `core.services.pipelines` does not import `openpyxl` or raw `sqlite3` cursors.
2. **Repository Pagination Tests**: Verify SQL `LIMIT / OFFSET` behavior and edge cases (empty pages, single-item pages, out-of-bounds offsets).
3. **Pipeline Integration Tests**: Verify end-to-end execution of `ConsolidationPipeline`, `RschIngestionPipeline`, `ReconciliationPipeline`, and `SafeExportPipeline`.
4. **Golden File Regression Gate**: 100% pass on all 55 baseline golden comparison tests.

## Out of Scope

- Multi-tenant cloud SaaS deployment.
- Arbitrary in-grid formula evaluation engine in desktop GUI.
- Direct external bank API integrations.
