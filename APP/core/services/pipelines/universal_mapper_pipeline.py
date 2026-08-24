"""Universal Table Mapper & Reconciliation Pipeline."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from core.infra.universal_mapper import (
    UniversalComparisonResult,
    export_universal_reconciliation_to_excel,
    read_table_as_universal_rows,
    run_universal_reconciliation,
)

logger = logging.getLogger("UniversalMapperPipeline")


@dataclass(frozen=True)
class TableSourceSpec:
    file_path: Path
    sheet_name: Optional[str] = None
    name_col: Optional[str] = None
    amt_col: str = ""
    id_col: Optional[str] = None
    date_col: Optional[str] = None


@dataclass
class UniversalReconciliationRequest:
    source_a: TableSourceSpec
    source_b: TableSourceSpec
    tolerance: str | float = "0.00"
    output_path: Optional[Path] = None
    alias_repo: Any = None


@dataclass
class UniversalReconciliationResult:
    success: bool
    summary: Optional[UniversalComparisonResult] = None
    output_path: Optional[Path] = None
    error_message: Optional[str] = None


class UniversalMapperPipeline:
    """Service pipeline orchestrating universal multi-table reconciliation."""

    def execute(self, request: UniversalReconciliationRequest) -> UniversalReconciliationResult:
        try:
            a = request.source_a
            b = request.source_b

            rows_a = read_table_as_universal_rows(
                file_path=a.file_path,
                sheet_name=a.sheet_name,
                name_col=a.name_col,
                amount_col=a.amt_col,
                id_col=a.id_col,
                date_col=a.date_col,
            )

            rows_b = read_table_as_universal_rows(
                file_path=b.file_path,
                sheet_name=b.sheet_name,
                name_col=b.name_col,
                amount_col=b.amt_col,
                id_col=b.id_col,
                date_col=b.date_col,
            )

            summary = run_universal_reconciliation(
                rows_a=rows_a,
                rows_b=rows_b,
                file_a_name=a.file_path.name,
                file_b_name=b.file_path.name,
                tolerance=request.tolerance,
                alias_repo=request.alias_repo,
            )

            if request.output_path:
                export_universal_reconciliation_to_excel(summary, request.output_path)

            return UniversalReconciliationResult(
                success=True,
                summary=summary,
                output_path=request.output_path,
            )
        except Exception as e:
            logger.error("Universal reconciliation pipeline failed: %s", e, exc_info=True)
            return UniversalReconciliationResult(
                success=False,
                error_message=str(e),
            )
