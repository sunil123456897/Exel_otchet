# 0009. Centralized Alias Management Workflow

## Context
When unmapped customer entities are encountered during reconciliation, updating alias mappings directly inline within data grids risks accidental modifications or unreviewed alias associations during rapid operator review.

## Decision
Keep alias management centralized in a dedicated Aliases view (`aliases_view.py`). Unmapped or ambiguous rows in data grids display explicit navigation cues to the Aliases management view for deliberate, reviewed assignment.

## Why
This ensures administrative control, prevents accidental mass-remapping errors in active reconciliation grids, and keeps alias rule authoring explicit and auditable.
