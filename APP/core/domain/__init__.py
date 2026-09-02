from core.domain.interfaces import (
    IDataSource as IDataSource,
    IPersistence as IPersistence,
    IValidator as IValidator,
    ILogicService as ILogicService,
    IExporter as IExporter,
)
from core.domain.normalization import (
    NumericParsingError as NumericParsingError,
    parse_decimal as parse_decimal,
    normalize_token_stream as normalize_token_stream,
    normalize_canonical_text as normalize_canonical_text,
)
from core.domain.records import (
    ConsolidatedFinancialRecord as ConsolidatedFinancialRecord,
    RschStatementRecord as RschStatementRecord,
    ReconciliationMatchItem as ReconciliationMatchItem,
)
from core.domain.utils_helpers import (
    to_decimal as to_decimal,
    to_decimal_percent as to_decimal_percent,
)
from core.domain.data_schemas import FinancialRowSchema as FinancialRowSchema
from core.domain.matching import (
    AliasRepositoryProtocol as AliasRepositoryProtocol,
    AliasResolverType as AliasResolverType,
    CascadeMatchResult as CascadeMatchResult,
    CascadeMatchSummary as CascadeMatchSummary,
    MatchCandidate as MatchCandidate,
    MatchingCascadeEngine as MatchingCascadeEngine,
    MatchingOptions as MatchingOptions,
    MatchResultItem as MatchResultItem,
)

# NOTE: ``LogicService`` / ``Validator`` are intentionally NOT re-exported
# here. Doing so made ``core.domain`` import ``logic_service`` at package
# init while ``logic_service`` imports ``core.domain.interfaces`` — an import
# cycle that made mypy resolve the interfaces as ``Any`` and flag every
# ``class X(IValidator/ILogicService/IPersistence/…)`` as "cannot subclass
# (has type Any)". Import the implementations directly from
# ``core.domain.logic_service`` instead.
