# 03: Deep ExcelReportWriter Encapsulation

**What to build:** A deep Excel report generation engine that completely encapsulates all openpyxl workbook manipulation, Swiss Financial styling, formula injection protection, versioned timestamped backups, and atomic file lock collision handling behind a clean, high-level interface.

**Blocked by:** 01: Canonical Normalization and Typed Domain Records

**Status:** ready-for-agent

- [ ] Construct deep `ExcelReportWriter` in `core.infra.excel` with single public interface `write_workbook(target_path, sheets, options) -> ExportResult`.
- [ ] Define high-level `ReportSheetSpec` and `ReportCell` contracts so callers pass domain data without any openpyxl imports or cell coordinate arithmetic.
- [ ] Consolidate styling palettes (headers, zebra striping, pastel status pills, hairline borders) inside `ExcelReportWriter`.
- [ ] Centralize formula injection defense (`excel_safe_text`: prefixing `'` on `=`, `+`, `-`, `@` and stripping XML-illegal control characters).
- [ ] Standardize atomic save mechanics: write to `.~tmp_{name}_{pid}`, create versioned backup in `backups/`, and atomically replace target.
- [ ] Implement resilient lock fallback: on `PermissionError`, cleanly unlink the temporary file, write to a timestamped alternative path, and return a non-fatal warning status.
- [ ] Ensure zero `openpyxl` imports in `core/domain`, `core/services`, or `ui`.
