"""Shared utilities package.

Modules here are pure helpers with no dependency on either the domain
or the infra layer. They exist so that domain code (e.g.
``core.domain.data_loss_log``) can use path-scrubbing directly without
importing from ``core.infra`` (TD-007 layer boundary).
"""
