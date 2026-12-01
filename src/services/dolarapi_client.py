"""HTTP adapter for DolarAPI (``https://dolarapi.com``) using ``Decimal`` JSON parsing.

Uses ``json.loads(..., parse_float=Decimal)`` so binary floats never touch exchange
rates, and tracks only USD MEP (DolarAPI's ``bolsa``) and USD Oficial. Regional
currencies (EUR, BRL, CLP, UYU) will plug into this client when the Trips module lands.
"""

import json
import logging
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Final

import httpx2

from core.clock import now, to_local, today
from core.exceptions import ElChanchitoError
from domain.enums import QuoteCurrency, ReferenceDollarType

logger = logging.getLogger(__name__)

DOLARAPI_SOURCE: Final = "dolarapi"
DEFAULT_TIMEOUT_SECONDS: Final = 5
RATE_QUANT: Final = Decimal("0.0001")

_USD_HOUSE_MAP: Final[dict[str, ReferenceDollarType]] = {
    "bolsa": ReferenceDollarType.MEP,
    "oficial": ReferenceDollarType.OFICIAL,
}

REGIONAL_TRAVEL_CURRENCIES: Final[frozenset[str]] = frozenset({"EUR", "BRL", "CLP", "UYU"})


class DolarApiError(ElChanchitoError):
    """Raised when DolarAPI cannot be reached or returns an invalid payload."""


@dataclass(frozen=True)
class RawQuote:
    """Validated quote returned by DolarAPI before persistence."""

    quoted_on: date
    currency: str
    kind: str
    buy: Decimal | None
    sell: Decimal
    source: str
    updated_at: datetime


def _parse_optional_positive_rate(raw: object) -> Decimal | None:
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise DolarApiError("Valor booleano inválido en cotización.")
    try:
        value = Decimal(str(raw))
    except InvalidOperation as error:
        raise DolarApiError(f"Cotización no numérica: {raw!r}") from error
    if not value.is_finite() or value <= 0:
        raise DolarApiError(f"Cotización fuera de rango: {value}")
    return value.quantize(RATE_QUANT)


def _parse_timestamp(raw: object) -> datetime:
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = datetime.fromisoformat(raw.strip())
            return to_local(parsed) if parsed.tzinfo is not None else now()
        except ValueError:
            return now()
    return now()


class DolarApiClient:
    """Synchronous client for DolarAPI public endpoints."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._transport = transport

    def _get_json_list(self, path: str) -> list[dict[str, Any]]:
        try:
            with httpx2.Client(
                base_url=self._base_url,
                timeout=self._timeout,
                transport=self._transport,
            ) as http:
                response = http.get(path)
        except httpx2.RequestError as error:
            raise DolarApiError(f"No se pudo conectar con DolarAPI ({path}).") from error

        if not response.is_success:
            raise DolarApiError(f"DolarAPI respondió HTTP {response.status_code} en {path}.")

        try:
            # Parse floats directly as Decimal so binary float never enters the pipeline.
            parsed = json.loads(response.text, parse_float=Decimal, parse_int=Decimal)
        except ValueError as error:
            raise DolarApiError(f"Respuesta JSON inválida desde DolarAPI ({path}).") from error

        if not isinstance(parsed, list) or not all(isinstance(item, dict) for item in parsed):
            raise DolarApiError(f"Formato inesperado desde DolarAPI ({path}): se esperaba lista.")
        return parsed

    def fetch_all(self) -> list[RawQuote]:
        """Fetch USD MEP and USD Oficial from ``/v1/dolares``."""
        snapshot_day = today()
        quotes: list[RawQuote] = []

        dolares_payload = self._get_json_list("/v1/dolares")
        for item in dolares_payload:
            raw_house = str(item.get("casa", "")).strip().lower()
            mapped = _USD_HOUSE_MAP.get(raw_house)
            if mapped is None:
                continue
            sell = _parse_optional_positive_rate(item.get("venta"))
            if sell is None:
                raise DolarApiError(f"Falta precio de venta para dólar '{raw_house}'.")
            buy = _parse_optional_positive_rate(item.get("compra"))
            quotes.append(
                RawQuote(
                    quoted_on=snapshot_day,
                    currency=QuoteCurrency.USD.value,
                    kind=mapped.value,
                    buy=buy,
                    sell=sell,
                    source=DOLARAPI_SOURCE,
                    updated_at=_parse_timestamp(item.get("fechaActualizacion")),
                )
            )

        if not quotes:
            raise DolarApiError("DolarAPI no devolvió cotizaciones de USD MEP/Oficial válidas.")

        # Secondary endpoint for EUR/BRL/CLP/UYU: keep USD quotes if transiently unavailable.
        try:
            quotes.extend(self.fetch_regional_currencies())
        except DolarApiError:
            logger.warning(
                "DolarAPI /v1/cotizaciones unavailable; continuing with USD MEP/Oficial."
            )

        return quotes

    def fetch_regional_currencies(self) -> list[RawQuote]:
        """Fetch regional currencies (EUR, BRL, CLP, UYU) from ``/v1/cotizaciones`` for Trips."""
        snapshot_day = today()
        payload = self._get_json_list("/v1/cotizaciones")
        quotes: list[RawQuote] = []

        for item in payload:
            code = str(item.get("moneda", "")).strip().upper()
            if code not in REGIONAL_TRAVEL_CURRENCIES:
                continue
            sell = _parse_optional_positive_rate(item.get("venta"))
            if sell is None:
                continue
            try:
                buy = _parse_optional_positive_rate(item.get("compra"))
            except DolarApiError:
                buy = None
            quotes.append(
                RawQuote(
                    quoted_on=snapshot_day,
                    currency=code,
                    kind="oficial",
                    buy=buy,
                    sell=sell,
                    source=DOLARAPI_SOURCE,
                    updated_at=_parse_timestamp(item.get("fechaActualizacion")),
                )
            )

        if not quotes:
            raise DolarApiError("DolarAPI no devolvió cotizaciones regionales válidas.")

        return quotes
