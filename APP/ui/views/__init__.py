"""Modern Views Package."""

from ui.views.consolidation_view import build_consolidation_view
from ui.views.rsch_view import build_rsch_view
from ui.views.reconciliation_view import build_reconciliation_view
from ui.views.employees_view import build_employees_view
from ui.views.aliases_view import build_aliases_view
from ui.views.settings_view import build_settings_view
from ui.views.diagnostics_view import build_diagnostics_view

__all__ = [
    "build_consolidation_view",
    "build_rsch_view",
    "build_reconciliation_view",
    "build_employees_view",
    "build_aliases_view",
    "build_settings_view",
    "build_diagnostics_view",
]
