"""Project-wide exception hierarchy.

Every error raised on purpose by our code derives from ``ElChanchitoError`` so that the
outer layers (API, Streamlit, bot) can translate them into user-facing messages
without swallowing unexpected failures.
"""


class ElChanchitoError(Exception):
    """Base class for every intentional error of the project."""


class ConfigurationError(ElChanchitoError):
    """The runtime configuration is missing or inconsistent."""


class DomainError(ElChanchitoError):
    """A business rule was violated."""


class InvalidInstallmentPlanError(DomainError, ValueError):
    """An installment purchase cannot produce a valid schedule.

    It also subclasses ``ValueError`` so that, when raised inside a Pydantic validator,
    it is reported as a regular validation error at the system boundaries.
    """


class NotFoundError(ElChanchitoError):
    """A requested entity does not exist."""


class AnalyticsNotReadyError(ElChanchitoError):
    """The dbt analytics marts have not been built yet in the database."""


class ExchangeRatesUnavailableError(ElChanchitoError):
    """External exchange rate provider failed and no historical fallback exists."""
