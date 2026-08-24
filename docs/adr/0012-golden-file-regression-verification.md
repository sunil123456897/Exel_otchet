# 0012. Golden File Regression Verification Gate

## Context
Financial calculations, column orders, and formula preservation in `Master_Report.xlsx` must remain bit-level accurate across refactorings and dependency updates.

## Decision
Establish an automated golden-test harness comparing generated Excel workbooks cell-by-cell (values, formulas, data types, sheet names) against verified baseline fixtures. Enforce strict `mypy` type validation and `ruff` linting as mandatory prerequisites for build packaging.

## Why
This provides mathematical proof that refactoring or feature additions introduce zero regressions or formula corruptions into production outputs.
