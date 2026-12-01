"""Telegram update dispatcher: chat-ID gate, API calls, category buttons and 1-line confirmations.

Intentionally supports only quick movement capture and read-only balance checks (``/saldo``).
Editing and deleting movements remain exclusive to the web interface.
"""

import logging
import secrets
import time
from dataclasses import dataclass
from typing import Any, Final, Protocol

from app.api_client import ApiClientError, ChanchitoApiClient
from app.formatting import (
    REFERENCE_DOLLAR_SHORT,
    convert_ars_to_usd,
    format_ars,
    format_month_label,
    format_percent,
    format_usd,
    usage_percentage,
)
from bot.parser import (
    BalanceCommand,
    HelpCommand,
    ParsedIncome,
    ParsedInstallmentPurchase,
    ParsedVariableExpense,
    ParseError,
    parse_message,
)
from bot.telegram_client import InlineButton
from core.clock import current_month, today
from domain.enums import Currency
from domain.money import ZERO
from domain.schemas import CategoryRead, MonthlySummary, RatesSnapshot

logger = logging.getLogger(__name__)

PENDING_TTL_SECONDS: Final = 900  # 15 minutes
MAX_PENDING_ITEMS: Final = 50
BUTTONS_PER_ROW: Final = 2

HELP_TEXT: Final = (
    "el-chanchito · Comandos rápidos\n"
    "• Gasto variable: 4500 comida empanadas (o 4500 com empanadas)\n"
    "• Sin categoría (elige con botones): 4500 empanadas\n"
    "• Ingreso: +150000 sueldo  |  +200 usd bono\n"
    "• Cuotas: 120000 6c compras zapatillas\n"
    "• Cuotas con recargo: 120000 6c 20% compras tele\n"
    "• Resumen del mes: /saldo  (o /saldo 2026-10)\n\n"
    "Nota: el bot solo carga y consulta; para editar o eliminar movimientos usá la web."
)


class TelegramGateway(Protocol):
    """Minimal subset of ``TelegramClient`` used by ``BotHandler`` (easy to mock in tests)."""

    def send_message(
        self,
        chat_id: int,
        text: str,
        *,
        inline_keyboard: list[list[InlineButton]] | None = None,
    ) -> None: ...

    def answer_callback_query(
        self,
        callback_query_id: str,
        *,
        text: str | None = None,
    ) -> None: ...

    def edit_message_text(self, chat_id: int, message_id: int, text: str) -> None: ...


@dataclass(frozen=True)
class _PendingEntry:
    intent: ParsedVariableExpense | ParsedInstallmentPurchase
    categories_by_id: dict[int, str]
    expires_at_monotonic: float


def _format_usd_suffix(summary: MonthlySummary, rates: RatesSnapshot | None) -> str:
    if rates is None or rates.reference_rate is None:
        return ""
    usd_equiv = convert_ars_to_usd(summary.balance_ars, rates.reference_rate.sell)
    if usd_equiv is None:
        return ""
    ref_short = REFERENCE_DOLLAR_SHORT[rates.reference_type]
    return f" (≈ {format_usd(usd_equiv)} {ref_short})"


def _build_category_keyboard(
    token: str,
    categories: list[CategoryRead],
) -> list[list[InlineButton]]:
    rows: list[list[InlineButton]] = []
    current_row: list[InlineButton] = []
    for cat in categories:
        current_row.append(InlineButton(text=cat.name, callback_data=f"cat:{token}:{cat.id}"))
        if len(current_row) == BUTTONS_PER_ROW:
            rows.append(current_row)
            current_row = []
    if current_row:
        rows.append(current_row)
    rows.append([InlineButton(text="Cancelar", callback_data=f"cancel:{token}")])
    return rows


class BotHandler:
    """Processes Telegram updates for a single authorized ``chat_id`` via FastAPI."""

    def __init__(
        self,
        *,
        allowed_chat_id: int,
        api_client: ChanchitoApiClient,
        telegram: TelegramGateway,
        pending_ttl_seconds: int = PENDING_TTL_SECONDS,
    ) -> None:
        self._allowed_chat_id = allowed_chat_id
        self._api = api_client
        self._telegram = telegram
        self._pending_ttl = pending_ttl_seconds
        self._pending: dict[str, _PendingEntry] = {}

    def handle_update(self, update: dict[str, Any]) -> None:
        """Route one raw Telegram update (message or callback_query), enforcing ``chat_id``."""
        callback = update.get("callback_query")
        if isinstance(callback, dict):
            self._handle_callback(callback)
            return

        message = update.get("message")
        if isinstance(message, dict):
            self._handle_message(message)

    def _authorized_chat_id(self, raw_chat_id: object) -> int | None:
        if isinstance(raw_chat_id, bool) or not isinstance(raw_chat_id, int):
            return None
        if raw_chat_id != self._allowed_chat_id:
            logger.warning("Ignoring Telegram update from unauthorized chat_id=%s.", raw_chat_id)
            return None
        return raw_chat_id

    def _prune_pending(self) -> None:
        now_mono = time.monotonic()
        expired = [k for k, v in self._pending.items() if v.expires_at_monotonic <= now_mono]
        for key in expired:
            del self._pending[key]
        while len(self._pending) >= MAX_PENDING_ITEMS:
            oldest_key = next(iter(self._pending))
            del self._pending[oldest_key]

    def _soft_get_rates(self) -> RatesSnapshot | None:
        try:
            return self._api.get_rates()
        except ApiClientError:
            return None

    def _balance_tail(self) -> str:
        summary = self._api.get_monthly_summary()
        rates = self._soft_get_rates()
        usd_part = _format_usd_suffix(summary, rates)
        return f"Te quedan {format_ars(summary.balance_ars)} este mes{usd_part}"

    def _save_variable_expense(self, intent: ParsedVariableExpense, category: str) -> str:
        created = self._api.create_variable_expense(
            amount=str(intent.amount),
            category=category,
            occurred_on=today(),
            concept=intent.concept,
        )
        concept_part = f" ({created.concept})" if created.concept else ""
        return (
            f"✓ Gasto {format_ars(created.amount)} en {created.category}"
            f"{concept_part} · {self._balance_tail()}"
        )

    def _save_income(self, intent: ParsedIncome) -> str:
        created = self._api.create_income(
            amount=str(intent.amount),
            concept=intent.concept,
            kind=intent.kind,
            currency=intent.currency,
            occurred_on=today(),
        )
        formatted = (
            format_usd(created.amount)
            if created.currency == Currency.USD
            else format_ars(created.amount)
        )
        return f"✓ Ingreso {formatted} ({created.concept}) · {self._balance_tail()}"

    def _save_installment_purchase(self, intent: ParsedInstallmentPurchase, category: str) -> str:
        concept = intent.concept or f"{category} ({intent.installment_count} cuotas)"
        created = self._api.create_installment_purchase(
            concept=concept,
            category=category,
            total_amount=str(intent.total_amount),
            currency=intent.currency,
            installment_count=intent.installment_count,
            first_installment_month=current_month(),
            interest_rate_pct=str(intent.interest_rate_pct),
            purchase_date=today(),
        )
        rate_part = (
            f" (+{format_percent(intent.interest_rate_pct)})"
            if intent.interest_rate_pct > ZERO
            else ""
        )
        formatted = (
            format_usd(created.total_amount)
            if created.currency == Currency.USD
            else format_ars(created.total_amount)
        )
        return (
            f"✓ Cuotas {formatted} en {created.installment_count}c"
            f"{rate_part} en {created.category} ({created.concept}) · {self._balance_tail()}"
        )

    def _format_balance(self, cmd: BalanceCommand) -> str:
        summary = self._api.get_monthly_summary(month=cmd.month)
        rates = self._soft_get_rates()
        usd_income = f" (+ {format_usd(summary.income_usd)})" if summary.income_usd > ZERO else ""
        usd_balance = _format_usd_suffix(summary, rates)
        usage_pct = usage_percentage(summary.total_expenses, summary.income_ars)
        usage_part = f" · Usado: {format_percent(usage_pct)}" if usage_pct is not None else ""

        return (
            f"Resumen de {format_month_label(summary.month)}\n"
            f"• Ingresos: {format_ars(summary.income_ars)}{usd_income}\n"
            f"• Fijos: {format_ars(summary.fixed_expenses)} · "
            f"Cuotas: {format_ars(summary.installments)} · "
            f"Variables: {format_ars(summary.variable_expenses)}\n"
            f"• Sobrante: {format_ars(summary.balance_ars)}{usd_balance}{usage_part}"
        )

    def _ask_category(
        self,
        chat_id: int,
        intent: ParsedVariableExpense | ParsedInstallmentPurchase,
    ) -> None:
        categories = self._api.get_categories()
        if not categories:
            self._telegram.send_message(chat_id, "No encontré categorías disponibles en la API.")
            return

        self._prune_pending()
        token = secrets.token_hex(4)
        self._pending[token] = _PendingEntry(
            intent=intent,
            categories_by_id={cat.id: cat.name for cat in categories},
            expires_at_monotonic=time.monotonic() + self._pending_ttl,
        )

        if isinstance(intent, ParsedVariableExpense):
            concept_part = f" ({intent.concept})" if intent.concept else ""
            prompt = f"¿En qué categoría cargo {format_ars(intent.amount)}{concept_part}?"
        else:
            concept_part = f" ({intent.concept})" if intent.concept else ""
            prompt = (
                f"¿En qué categoría cargo {format_ars(intent.total_amount)} "
                f"en {intent.installment_count} cuotas{concept_part}?"
            )

        self._telegram.send_message(
            chat_id,
            prompt,
            inline_keyboard=_build_category_keyboard(token, categories),
        )

    def _handle_message(self, message: dict[str, Any]) -> None:
        chat = message.get("chat")
        chat_id = self._authorized_chat_id(chat.get("id") if isinstance(chat, dict) else None)
        if chat_id is None:
            return

        text = message.get("text")
        if not isinstance(text, str):
            self._telegram.send_message(
                chat_id,
                "Solo proceso mensajes de texto. Escribí /ayuda para ver ejemplos.",
            )
            return

        try:
            parsed = parse_message(text)
        except ParseError as error:
            self._telegram.send_message(chat_id, str(error))
            return

        if isinstance(parsed, HelpCommand):
            self._telegram.send_message(chat_id, HELP_TEXT)
            return

        try:
            if isinstance(parsed, BalanceCommand):
                self._telegram.send_message(chat_id, self._format_balance(parsed))
            elif isinstance(parsed, ParsedIncome):
                self._telegram.send_message(chat_id, self._save_income(parsed))
            elif isinstance(parsed, ParsedVariableExpense):
                if parsed.category is None:
                    self._ask_category(chat_id, parsed)
                else:
                    self._telegram.send_message(
                        chat_id, self._save_variable_expense(parsed, parsed.category)
                    )
            else:
                if parsed.category is None:
                    self._ask_category(chat_id, parsed)
                else:
                    self._telegram.send_message(
                        chat_id, self._save_installment_purchase(parsed, parsed.category)
                    )
        except ApiClientError as error:
            self._telegram.send_message(chat_id, f"Error al comunicarse con la API: {error}")

    def _handle_callback(self, callback: dict[str, Any]) -> None:
        callback_id = callback.get("id")
        message = callback.get("message")
        chat = message.get("chat") if isinstance(message, dict) else None
        chat_id = self._authorized_chat_id(chat.get("id") if isinstance(chat, dict) else None)
        message_id = message.get("message_id") if isinstance(message, dict) else None

        if chat_id is None:
            return

        if isinstance(callback_id, str):
            self._telegram.answer_callback_query(callback_id)

        data = callback.get("data")
        if not isinstance(data, str) or not isinstance(message_id, int):
            return

        self._prune_pending()
        parts = data.split(":")
        action = parts[0]

        if action == "cancel" and len(parts) == 2:
            self._pending.pop(parts[1], None)
            self._telegram.edit_message_text(chat_id, message_id, "Carga cancelada.")
            return

        if action != "cat" or len(parts) != 3:
            return

        token, raw_cat_id = parts[1], parts[2]
        entry = self._pending.pop(token, None)
        if entry is None:
            self._telegram.edit_message_text(
                chat_id,
                message_id,
                "Esta selección venció o ya fue usada. Volvé a enviar el mensaje.",
            )
            return

        try:
            cat_id = int(raw_cat_id)
        except ValueError:
            self._telegram.edit_message_text(chat_id, message_id, "Categoría inválida.")
            return

        category_name = entry.categories_by_id.get(cat_id)
        if category_name is None:
            self._telegram.edit_message_text(chat_id, message_id, "Categoría no reconocida.")
            return

        try:
            if isinstance(entry.intent, ParsedVariableExpense):
                confirmation = self._save_variable_expense(entry.intent, category_name)
            else:
                confirmation = self._save_installment_purchase(entry.intent, category_name)
        except ApiClientError as error:
            self._telegram.edit_message_text(
                chat_id,
                message_id,
                f"Error al guardar en la API: {error}",
            )
            return

        self._telegram.edit_message_text(chat_id, message_id, confirmation)
