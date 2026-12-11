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
DOLARAPI_HOUSE_TO_TYPE: dict[str, DollarRateType] = {"bolsa": "mep", "oficial": "oficial"}
MAX_DOLARAPI_RESPONSE_BYTES = 65_536


class DolarApiError(RuntimeError):
    """Raised when DolarAPI cannot be reached or returns an unusable payload."""


@dataclass(frozen=True, slots=True)
class DolarApiQuote:
    moneda: RateCurrency
    tipo: DollarRateType
    compra: Decimal | None
    venta: Decimal
    actualizado_en: datetime


def _parse_updated_at(raw: object, *, fallback: datetime) -> datetime:
    if not isinstance(raw, str) or not raw.strip():
        return fallback
    try:
        return clock.ensure_aware_art(datetime.fromisoformat(raw.strip()))
    except ValueError:
        return fallback


def fetch_usd_quotes(*, base_url: str, timeout_seconds: int) -> dict[DollarRateType, DolarApiQuote]:
    """Fetch `mep` (`bolsa`) and `oficial` USD quotes in a single call to `/dolares`."""
    normalized_url = base_url.strip().rstrip("/")
    if not normalized_url.startswith(("http://", "https://")):
        raise DolarApiError("DolarAPI base URL must use http:// or https://.")

    request = Request(
        f"{normalized_url}/dolares",
        headers={"Accept": "application/json", "User-Agent": "el-chanchito/2.0"},
    )
    try:
        with urlopen(request, timeout=timeout_seconds) as response:  # noqa: S310
            if getattr(response, "status", 200) != 200:
                raise DolarApiError(f"DolarAPI returned HTTP {getattr(response, 'status', 0)}.")
            raw_bytes = response.read(MAX_DOLARAPI_RESPONSE_BYTES + 1)
            if len(raw_bytes) > MAX_DOLARAPI_RESPONSE_BYTES:
                raise DolarApiError("DolarAPI response exceeded maximum allowed size.")
            # Parse JSON numbers as strings so exchange rates never touch IEEE-754 floats.
            payload = json.loads(raw_bytes.decode("utf-8"), parse_float=str, parse_int=str)
    except (
        HTTPError,
        URLError,
        TimeoutError,
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as exc:
        raise DolarApiError(f"DolarAPI request failed: {exc}") from exc

    if not isinstance(payload, list):
        raise DolarApiError("DolarAPI payload is not a list.")

    fallback_now = clock.now_art()
    quotes: dict[DollarRateType, DolarApiQuote] = {}
    for entry in payload:
        if not isinstance(entry, dict) or not isinstance(entry.get("casa"), str):
            continue
        rate_type = DOLARAPI_HOUSE_TO_TYPE.get(entry["casa"].strip().lower())
        raw_venta = entry.get("venta")
        if rate_type is None or not isinstance(raw_venta, (str, int, Decimal)):
            continue
        try:
            venta = validate_positive_rate(raw_venta, field_name="venta")
        except ValidationDomainError:
            continue

        raw_compra = entry.get("compra")
        compra: Decimal | None = None
        if isinstance(raw_compra, (str, int, Decimal)):
            try:
                compra = validate_positive_rate(raw_compra, field_name="compra")
            except ValidationDomainError:
                compra = None

        quotes[rate_type] = DolarApiQuote(
            moneda=DEFAULT_RATE_CURRENCY,
            tipo=rate_type,
            compra=compra,
            venta=venta,
            actualizado_en=_parse_updated_at(
                entry.get("fechaActualizacion"), fallback=fallback_now
            ),
        )

    if not quotes:
        raise DolarApiError("DolarAPI returned no valid MEP or Oficial quotes.")
    return quotes
