"""Minimal synchronous DolarAPI HTTP client built on stdlib `urllib` (zero floats)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from core import clock
from core.errors import ValidationDomainError
from core.money import validate_positive_rate
from modules.rates.models import DEFAULT_RATE_CURRENCY, DollarRateType, RateCurrency

# DolarAPI exposes MEP under the house slug `bolsa`.
DOLARAPI_HOUSE_TO_TYPE: dict[str, DollarRateType] = {
    "bolsa": "mep",
    "oficial": "oficial",
}
USER_AGENT = "el-chanchito/2.0"


class DolarApiError(RuntimeError):
    """Raised when DolarAPI cannot be reached or returns an unusable payload."""


@dataclass(frozen=True, slots=True)
class DolarApiQuote:
    """Validated USD quote parsed from DolarAPI without ever touching IEEE-754 floats."""

    moneda: RateCurrency
    tipo: DollarRateType
    compra: Decimal | None
    venta: Decimal
    actualizado_en: datetime


def _parse_updated_at(raw_value: object, *, fallback: datetime) -> datetime:
    """Parse DolarAPI's ISO-8601 `fechaActualizacion` into an aware ART timestamp."""
    if not isinstance(raw_value, str) or not raw_value.strip():
        return fallback
    try:
        parsed = datetime.fromisoformat(raw_value.strip())
        return clock.ensure_aware_art(parsed)
    except ValueError:
        return fallback


def _parse_optional_compra(raw_value: object) -> Decimal | None:
    """Parse optional `compra` price as `Decimal`, treating missing/non-positive values as None."""
    if raw_value is None or not isinstance(raw_value, (str, int, Decimal)):
        return None
    try:
        return validate_positive_rate(raw_value, field_name="compra")
    except ValidationDomainError:
        return None


def fetch_usd_quotes(
    *,
    base_url: str,
    timeout_seconds: int,
) -> dict[DollarRateType, DolarApiQuote]:
    """Fetch `mep` (`bolsa`) and `oficial` USD quotes in a single call to `/dolares`."""
    endpoint = f"{base_url.rstrip('/')}/dolares"
    request = Request(
        endpoint,
        headers={
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="GET",
    )

    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            status_code = getattr(response, "status", 200)
            if status_code != 200:
                raise DolarApiError(f"DolarAPI returned unexpected HTTP status {status_code}.")
            raw_body = response.read().decode("utf-8")
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeDecodeError) as exc:
        raise DolarApiError(f"Failed to fetch quotes from DolarAPI: {exc}") from exc

    try:
        # Parse JSON numbers directly as strings so monetary rates never pass through `float`.
        payload = json.loads(raw_body, parse_float=str, parse_int=str)
    except json.JSONDecodeError as exc:
        raise DolarApiError("DolarAPI returned invalid JSON.") from exc

    if not isinstance(payload, list):
        raise DolarApiError("DolarAPI payload is not a list of quotes.")

    fallback_now = clock.now_art()
    quotes: dict[DollarRateType, DolarApiQuote] = {}

    for entry in payload:
        if not isinstance(entry, dict):
            continue
        raw_house = entry.get("casa")
        if not isinstance(raw_house, str):
            continue
        rate_type = DOLARAPI_HOUSE_TO_TYPE.get(raw_house.strip().lower())
        if rate_type is None:
            continue

        raw_venta = entry.get("venta")
        if not isinstance(raw_venta, (str, int, Decimal)):
            continue
        try:
            venta = validate_positive_rate(raw_venta, field_name="venta")
        except ValidationDomainError:
            continue

        quotes[rate_type] = DolarApiQuote(
            moneda=DEFAULT_RATE_CURRENCY,
            tipo=rate_type,
            compra=_parse_optional_compra(entry.get("compra")),
            venta=venta,
            actualizado_en=_parse_updated_at(
                entry.get("fechaActualizacion"),
                fallback=fallback_now,
            ),
        )

    if not quotes:
        raise DolarApiError("DolarAPI returned no valid MEP or Oficial USD quotes.")

    return quotes
