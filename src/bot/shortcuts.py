"""Editable category shortcut table for the Telegram bot.

Add or adjust aliases in ``CATEGORY_ALIASES`` below: keys are canonical category names
from ``negocio.categorias`` and values are short, accent-insensitive keywords the user
can type from mobile (e.g. ``4500 com empanadas`` -> ``Comida``).
"""

import unicodedata
from collections.abc import Mapping
from typing import Final

from domain.enums import DEFAULT_CATEGORIES

CATEGORY_ALIASES: Final[dict[str, tuple[str, ...]]] = {
    "Vivienda": ("vivienda", "viv", "alquiler", "expensas", "hogar", "casa"),
    "Servicios": ("servicios", "serv", "luz", "gas", "agua", "internet", "celular", "celu"),
    "Comida": (
        "comida",
        "com",
        "super",
        "supermercado",
        "almacen",
        "verdu",
        "verduleria",
        "carniceria",
        "panaderia",
        "cafe",
        "delivery",
        "pedidosya",
        "rappi",
    ),
    "Transporte": (
        "transporte",
        "trans",
        "sube",
        "bondi",
        "subte",
        "uber",
        "cabify",
        "taxi",
        "nafta",
    ),
    "Salud": ("salud", "farmacia", "farma", "medico", "prepaga", "gym", "gimnasio"),
    "Salidas y ocio": (
        "salidas",
        "sal",
        "ocio",
        "birra",
        "bar",
        "cine",
        "resto",
        "restaurante",
        "cena",
        "salida",
    ),
    "Suscripciones": (
        "suscripciones",
        "susc",
        "netflix",
        "spotify",
        "youtube",
        "icloud",
        "prime",
    ),
    "Compras": ("compras", "comp", "ropa", "meli", "mercadolibre", "regalo"),
    "Educación": ("educacion", "edu", "curso", "libros", "libro", "facultad", "facu"),
    "Otros": ("otros", "otro", "varios"),
}


def normalize_token(text: str) -> str:
    """Lowercase and strip Spanish accents so ``educación`` and ``educacion`` match equally."""
    decomposed = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def build_shortcut_lookup(
    aliases: Mapping[str, tuple[str, ...]] = CATEGORY_ALIASES,
) -> dict[str, str]:
    """Flatten ``{category: (alias, ...)}`` into ``{normalized_alias: canonical_category}``."""
    lookup: dict[str, str] = {}
    for canonical in DEFAULT_CATEGORIES:
        lookup[normalize_token(canonical)] = canonical
    for canonical, words in aliases.items():
        lookup[normalize_token(canonical)] = canonical
        for word in words:
            lookup[normalize_token(word)] = canonical
    return lookup


DEFAULT_SHORTCUT_LOOKUP: Final[dict[str, str]] = build_shortcut_lookup()

# Multi-word canonical category names (e.g. "salidas y ocio") matched before single tokens.
_MULTIWORD_CATEGORIES: Final[tuple[tuple[tuple[str, ...], str], ...]] = tuple(
    (tuple(normalize_token(canonical).split()), canonical)
    for canonical in DEFAULT_CATEGORIES
    if " " in canonical
)


def extract_category_and_concept(
    tokens: list[str],
    *,
    shortcuts: Mapping[str, str] = DEFAULT_SHORTCUT_LOOKUP,
) -> tuple[str | None, str | None]:
    """Extract ``(category, concept)`` from tokens following amount/installments.

    Returns ``(None, concept)`` when the first token does not match any known category
    or shortcut so the bot can prompt the user with inline category buttons.
    """
    if not tokens:
        return None, None

    normalized = [normalize_token(token) for token in tokens]
    for words, canonical in _MULTIWORD_CATEGORIES:
        if len(normalized) >= len(words) and tuple(normalized[: len(words)]) == words:
            rest = " ".join(tokens[len(words) :]).strip() or None
            return canonical, rest

    matched = shortcuts.get(normalized[0])
    if matched is not None:
        rest = " ".join(tokens[1:]).strip() or None
        return matched, rest

    concept = " ".join(tokens).strip() or None
    return None, concept
