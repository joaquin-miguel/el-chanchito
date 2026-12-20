"""Telegram update dispatcher and use cases delegating strictly to internal module services."""

from __future__ import annotations

import hmac
import logging
import secrets
from collections import deque
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from threading import Lock

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from core import clock
from core.errors import DomainError, ServiceUnavailableError, UnauthorizedError
from core.money import ZERO_AMOUNT, CurrencyCode, to_money
from core.months import first_day_of_month
from modules.analytics import service as analytics_service
from modules.categories import service as categories_service
from modules.installments import service as installments_service
from modules.movements import service as movements_service
from modules.telegram.client import (
    InlineKeyboardButton,
    TelegramApiError,
    TelegramBotProtocol,
)
from modules.telegram.parser import (
    CategoryOption,
    ParsedBalanceCommand,
    ParsedHelpCommand,
    ParsedIncome,
    ParsedInstallment,
    ParsedVariableExpense,
    parse_telegram_message,
)
from modules.telegram.schemas import TelegramCallbackQuery, TelegramMessage, TelegramUpdate

logger = logging.getLogger(__name__)

PENDING_SELECTION_TTL_SECONDS = 600
MAX_PENDING_SELECTIONS = 64
MAX_RECENT_UPDATE_IDS = 256
INLINE_BUTTONS_PER_ROW = 2

CALLBACK_CATEGORY_PREFIX = "cat"
CALLBACK_CANCEL_PREFIX = "cancel"

_SPANISH_MONTHS: tuple[str, ...] = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)

HELP_MESSAGE = (
    "el-chanchito · Carga rápida por Telegram\n\n"
    "Ejemplos:\n"
    "• Gasto variable: 2500 comida café\n"
    "• Gasto sin categoría (abre botones): 2500 café\n"
    "• Ingreso ARS/USD: +500000 sueldo  |  +1200 usd bono cliente\n"
    "• Compra en cuotas: 85000 compras 6c zapatillas\n"
    "• Saldo del mes: /saldo\n"
    "• Ayuda: /ayuda\n\n"
    "Tip: edición y borrado de movimientos se hacen desde la web."
)


@dataclass(frozen=True, slots=True)
class PendingCategorySelection:
    """Short-lived draft waiting for the owner to tap a category button."""

    entry_id: str
    chat_id: int
    created_at: datetime
    draft: ParsedVariableExpense | ParsedInstallment


class PendingSelectionStore:
    """Bounded, TTL-enforced in-memory store for single-owner missing-category prompts."""

    def __init__(
        self,
        *,
        ttl_seconds: int = PENDING_SELECTION_TTL_SECONDS,
        max_entries: int = MAX_PENDING_SELECTIONS,
    ) -> None:
        self._ttl = timedelta(seconds=ttl_seconds)
        self._max_entries = max_entries
        self._entries: dict[str, PendingCategorySelection] = {}
        self._lock = Lock()

    def _prune_locked(self, now: datetime) -> None:
        expired_ids = [
            entry_id
            for entry_id, entry in self._entries.items()
            if now - entry.created_at > self._ttl
        ]
        for entry_id in expired_ids:
            self._entries.pop(entry_id, None)

        while len(self._entries) >= self._max_entries:
            oldest_key = next(iter(self._entries))
            self._entries.pop(oldest_key, None)

    def put(
        self,
        *,
        chat_id: int,
        draft: ParsedVariableExpense | ParsedInstallment,
    ) -> str:
        """Persist a short-lived pending draft and return its opaque callback ID."""
        now = clock.now_art()
        entry_id = secrets.token_hex(6)
        with self._lock:
            self._prune_locked(now)
            self._entries[entry_id] = PendingCategorySelection(
                entry_id=entry_id,
                chat_id=chat_id,
                created_at=now,
                draft=draft,
            )
        return entry_id

    def pop(self, entry_id: str, *, chat_id: int) -> PendingCategorySelection | None:
        """Atomically consume a valid non-expired draft belonging to `chat_id`."""
        now = clock.now_art()
        with self._lock:
            entry = self._entries.get(entry_id)
            if entry is None:
                return None
            if now - entry.created_at > self._ttl:
                self._entries.pop(entry_id, None)
                return None
            if entry.chat_id != chat_id:
                return None
            return self._entries.pop(entry_id, None)

    def clear(self) -> None:
        """Reset all in-memory pending entries (used in tests)."""
        with self._lock:
            self._entries.clear()


class ProcessedUpdateTracker:
    """Bounded in-memory deduplicator protecting against Telegram webhook redeliveries."""

    def __init__(self, *, max_entries: int = MAX_RECENT_UPDATE_IDS) -> None:
        self._max_entries = max_entries
        self._order: deque[int] = deque()
        self._seen: set[int] = set()
        self._lock = Lock()

    def mark_if_new(self, update_id: int) -> bool:
        """Return `True` on first sight of `update_id`, or `False` if already processed."""
        with self._lock:
            if update_id in self._seen:
                return False
            if len(self._order) >= self._max_entries:
                oldest = self._order.popleft()
                self._seen.discard(oldest)
            self._order.append(update_id)
            self._seen.add(update_id)
            return True

    def unmark(self, update_id: int) -> None:
        """Release a tracked `update_id` if processing failed before DB commit so retries work."""
        with self._lock:
            if update_id not in self._seen:
                return
            self._seen.discard(update_id)
            with suppress(ValueError):
                self._order.remove(update_id)

    def clear(self) -> None:
        """Reset tracked update IDs (used in tests)."""
        with self._lock:
            self._order.clear()
            self._seen.clear()


_pending_store = PendingSelectionStore()
_processed_updates = ProcessedUpdateTracker()


def verify_webhook_secret(
    *,
    provided_secret: str | None,
    expected_secret: str | None,
) -> None:
    """Validate Telegram's `X-Telegram-Bot-Api-Secret-Token` header in constant time."""
    if expected_secret is None:
        raise ServiceUnavailableError(
            "Telegram webhook is not configured on this instance.",
            code="telegram_not_configured",
        )
    if provided_secret is None or not hmac.compare_digest(provided_secret, expected_secret):
        raise UnauthorizedError(
            "Invalid Telegram webhook secret token.",
            code="invalid_telegram_secret",
        )


def format_money(amount: Decimal, *, currency: CurrencyCode = "ARS") -> str:
    """Format a 2-decimal `Decimal` in Argentine locale style (`$ 1.234,56` / `US$ 120,00`)."""
    quantized = to_money(amount)
    is_negative = quantized < ZERO_AMOUNT
    absolute = -quantized if is_negative else quantized
    integer_part, decimal_part = f"{absolute:.2f}".split(".")
    grouped_int = f"{int(integer_part):,}".replace(",", ".")
    prefix = "US$ " if currency == "USD" else "$ "
    sign = "-" if is_negative else ""
    return f"{sign}{prefix}{grouped_int},{decimal_part}"


def format_balance_message(summary: analytics_service.MonthlySummary) -> str:
    """Render the live monthly summary for `/saldo` in Spanish."""
    month_label = f"{_SPANISH_MONTHS[summary.mes.month - 1]} {summary.mes.year}"
    lines = [
        f"Saldo de {month_label}",
        f"• Ingresos ARS: {format_money(summary.ingresos_ars)}",
        (
            f"• Egresos ARS: {format_money(summary.total_egresos_ars)} "
            f"(Fijos {format_money(summary.gastos_fijos_ars)} · "
            f"Variables {format_money(summary.gastos_variables_ars)} · "
            f"Cuotas {format_money(summary.cuotas_ars)})"
        ),
        f"• Sobrante ARS: {format_money(summary.sobrante_ars)}",
    ]

    has_usd_flows = summary.ingresos_usd > ZERO_AMOUNT or summary.total_egresos_usd > ZERO_AMOUNT
    if has_usd_flows:
        lines.extend(
            [
                f"• Ingresos USD: {format_money(summary.ingresos_usd, currency='USD')}",
                f"• Egresos USD: {format_money(summary.total_egresos_usd, currency='USD')}",
                f"• Sobrante USD: {format_money(summary.sobrante_usd, currency='USD')}",
            ]
        )

    if (
        summary.sobrante_ars_eq is not None
        and summary.sobrante_usd_eq is not None
        and summary.cotizacion_usd is not None
    ):
        rate_label = summary.dolar_referencia.upper()
        lines.append(
            f"• Consolidado ({rate_label} {format_money(summary.cotizacion_usd)}): "
            f"{format_money(summary.sobrante_ars_eq)} "
            f"({format_money(summary.sobrante_usd_eq, currency='USD')})"
        )

    return "\n".join(lines)


def _format_remaining_footer(summary: analytics_service.MonthlySummary) -> str:
    """Build the compact remaining-balance line appended after each saved movement."""
    has_usd_flows = summary.ingresos_usd > ZERO_AMOUNT or summary.total_egresos_usd > ZERO_AMOUNT
    if has_usd_flows and summary.sobrante_ars_eq is not None:
        return (
            f"Saldo restante del mes: {format_money(summary.sobrante_ars)} "
            f"(consolidado: {format_money(summary.sobrante_ars_eq)})"
        )
    return f"Saldo restante del mes: {format_money(summary.sobrante_ars)}"


def _release_read_transaction(session: Session) -> None:
    """Close any open read-only DB transaction before blocking on outbound Telegram HTTP I/O."""
    if session.in_transaction():
        session.rollback()


def _safe_get_remaining_footer(session: Session) -> str | None:
    """Fetch the post-commit remaining balance line without risking duplicate retries on failure."""
    try:
        summary = analytics_service.get_monthly_summary(session)
        return _format_remaining_footer(summary)
    except (SQLAlchemyError, RuntimeError) as exc:
        logger.warning("Movement saved, but live balance summary failed: %s", exc)
        return None
    finally:
        _release_read_transaction(session)


def _format_saved_reply(confirmation_line: str, footer: str | None) -> str:
    """Combine a movement confirmation line with the optional remaining-balance footer."""
    return f"{confirmation_line}\n{footer}" if footer else confirmation_line


def _load_category_options(session: Session) -> list[CategoryOption]:
    """Load active categories strictly through `categories.service` without importing its model."""
    categories = [
        CategoryOption(id=category.id_categoria, nombre=category.nombre)
        for category in categories_service.list_categories(session, include_inactive=False)
    ]
    _release_read_transaction(session)
    return categories


def _build_category_keyboard(
    categories: Sequence[CategoryOption],
    *,
    entry_id: str,
) -> list[list[InlineKeyboardButton]]:
    """Arrange categories in a 2-column mobile-friendly inline keyboard plus Cancel."""
    rows: list[list[InlineKeyboardButton]] = []
    current_row: list[InlineKeyboardButton] = []
    for category in categories:
        current_row.append(
            InlineKeyboardButton(
                text=category.nombre,
                callback_data=f"{CALLBACK_CATEGORY_PREFIX}:{entry_id}:{category.id}",
            )
        )
        if len(current_row) == INLINE_BUTTONS_PER_ROW:
            rows.append(current_row)
            current_row = []
    if current_row:
        rows.append(current_row)

    rows.append(
        [
            InlineKeyboardButton(
                text="Cancelar",
                callback_data=f"{CALLBACK_CANCEL_PREFIX}:{entry_id}",
            )
        ]
    )
    return rows


def _persist_variable_expense(
    session: Session,
    *,
    monto: Decimal,
    categoria_id: int,
    categoria_nombre: str,
    concepto: str | None,
) -> str:
    """Save a variable expense via `movements.service` and return confirmation + live balance."""
    expense = movements_service.create_variable_expense(
        session,
        categoria_id=categoria_id,
        monto=monto,
        concepto=concepto,
    )
    footer = _safe_get_remaining_footer(session)
    concept_suffix = f" ({expense.concepto})" if expense.concepto else ""
    confirmation = (
        f"Gasto guardado: {format_money(expense.monto)} · {categoria_nombre}{concept_suffix}"
    )
    return _format_saved_reply(confirmation, footer)


def _persist_income(session: Session, *, parsed: ParsedIncome) -> str:
    """Save an income via `movements.service` and return confirmation + live balance."""
    income = movements_service.create_income(
        session,
        concepto=parsed.concepto,
        tipo=parsed.tipo,
        monto=parsed.monto,
        moneda=parsed.moneda,
    )
    footer = _safe_get_remaining_footer(session)
    type_label = parsed.tipo.capitalize()
    concept_suffix = (
        f" ({income.concepto})" if income.concepto.lower() != parsed.tipo.lower() else ""
    )
    confirmation = (
        f"Ingreso guardado: +{format_money(income.monto, currency=parsed.moneda)} · "
        f"{type_label}{concept_suffix}"
    )
    return _format_saved_reply(confirmation, footer)


def _persist_installment(
    session: Session,
    *,
    monto_total: Decimal,
    moneda: CurrencyCode,
    cant_cuotas: int,
    categoria_id: int,
    categoria_nombre: str,
    concepto: str | None,
) -> str:
    """Save an installment purchase via `installments.service` starting in the current ART month."""
    today = clock.today_art()
    resolved_concept = concepto or f"Compra {categoria_nombre} ({cant_cuotas} cuotas)"
    view = installments_service.create_installment(
        session,
        concepto=resolved_concept,
        categoria_id=categoria_id,
        monto_total=monto_total,
        cant_cuotas=cant_cuotas,
        mes_primera_cuota=first_day_of_month(today),
        moneda=moneda,
        fecha_compra=today,
    )
    footer = _safe_get_remaining_footer(session)
    monthly_part = (
        f" ({format_money(view.snapshot.monto_cuota_actual, currency=moneda)}/mes)"
        if view.snapshot.monto_cuota_actual is not None
        else ""
    )
    confirmation = (
        f"Cuotas guardadas: {format_money(view.purchase.monto_total, currency=moneda)} "
        f"en {view.purchase.cant_cuotas}c{monthly_part} · {categoria_nombre} "
        f"({view.purchase.concepto})"
    )
    return _format_saved_reply(confirmation, footer)


def _safe_send_message(
    client: TelegramBotProtocol,
    *,
    chat_id: int,
    text: str,
    inline_keyboard: Sequence[Sequence[InlineKeyboardButton]] | None = None,
) -> None:
    """Send a Telegram reply, logging transport failures without failing post-commit webhooks."""
    try:
        client.send_message(chat_id=chat_id, text=text, inline_keyboard=inline_keyboard)
    except TelegramApiError as exc:
        logger.warning("Failed to send Telegram reply: %s", exc)


def _safe_finish_callback(
    client: TelegramBotProtocol,
    *,
    callback_query: TelegramCallbackQuery,
    toast_text: str,
    final_message: str | None = None,
) -> None:
    """Acknowledge a callback query and optionally replace the picker message."""
    try:
        client.answer_callback_query(callback_query_id=callback_query.id, text=toast_text)
    except TelegramApiError as exc:
        logger.warning("Failed to answer Telegram callback query: %s", exc)

    if final_message is None or callback_query.message is None:
        return

    try:
        client.edit_message_text(
            chat_id=callback_query.message.chat.id,
            message_id=callback_query.message.message_id,
            text=final_message,
        )
    except TelegramApiError:
        # Fallback to a fresh message if the original picker message can no longer be edited.
        _safe_send_message(
            client,
            chat_id=callback_query.message.chat.id,
            text=final_message,
        )


def _format_domain_error_hint(error: DomainError) -> str:
    """Translate domain validation errors into concise Spanish guidance for Telegram."""
    if error.code == "unknown_command":
        return "Comando no reconocido. Usá /saldo o /ayuda."
    if error.code == "invalid_installment_count":
        return "La cantidad de cuotas debe estar entre 1 y 120 (ej: 85000 compras 6c zapatillas)."
    if error.code == "invalid_amount":
        return "Monto inválido. Usá un número positivo (ej: 2500 comida café o 2500,50 café)."
    if error.code == "unsupported_variable_expense_currency":
        return (
            "Los gastos variables solo se registran en ARS "
            "(en ingresos y cuotas sí podés usar USD)."
        )
    if error.code == "invalid_concept_length":
        return "El concepto es demasiado largo (máximo 120 caracteres)."
    if error.code == "category_inactive":
        return "Esa categoría está desactivada. Reactivala desde Configuración o elegí otra."
    return (
        "No entendí el formato.\n"
        "Probá con: 2500 comida café · +500000 sueldo · 85000 compras 6c zapatillas · /saldo"
    )


def _prompt_category_selection(
    *,
    chat_id: int,
    draft: ParsedVariableExpense | ParsedInstallment,
    categories: Sequence[CategoryOption],
    client: TelegramBotProtocol,
    pending_store: PendingSelectionStore,
) -> str:
    """Store a pending draft and send an inline category keyboard (or empty-catalog hint)."""
    if not categories:
        _safe_send_message(
            client,
            chat_id=chat_id,
            text="No hay categorías cargadas en el sistema. Creá una desde la web primero.",
        )
        return "replied_no_categories"

    entry_id = pending_store.put(chat_id=chat_id, draft=draft)
    concept_preview = f" ({draft.concepto})" if draft.concepto else ""
    if isinstance(draft, ParsedVariableExpense):
        prompt = (
            f"¿En qué categoría guardo el gasto de {format_money(draft.monto)}{concept_preview}?"
        )
    else:
        prompt = (
            f"¿En qué categoría guardo {format_money(draft.monto_total, currency=draft.moneda)} "
            f"en {draft.cant_cuotas} cuotas{concept_preview}?"
        )

    _safe_send_message(
        client,
        chat_id=chat_id,
        text=prompt,
        inline_keyboard=_build_category_keyboard(categories, entry_id=entry_id),
    )
    return "prompted_category"


def _handle_text_message(
    session: Session,
    *,
    message: TelegramMessage,
    client: TelegramBotProtocol,
    pending_store: PendingSelectionStore,
) -> str:
    """Parse and execute a text message from the authorized owner chat."""
    if message.text is None or not message.text.strip():
        return "ignored_unsupported"

    raw_text = message.text.strip()
    chat_id = message.chat.id
    # Only query categories for expense/installment messages (commands and `+` incomes need none).
    categories = [] if raw_text.startswith(("/", "+")) else _load_category_options(session)

    try:
        parsed = parse_telegram_message(raw_text, categories=categories)

        if isinstance(parsed, ParsedHelpCommand):
            _safe_send_message(client, chat_id=chat_id, text=HELP_MESSAGE)
            return "replied_help"

        if isinstance(parsed, ParsedBalanceCommand):
            summary = analytics_service.get_monthly_summary(session)
            _release_read_transaction(session)
            _safe_send_message(client, chat_id=chat_id, text=format_balance_message(summary))
            return "replied_balance"

        if isinstance(parsed, ParsedIncome):
            reply = _persist_income(session, parsed=parsed)
            _safe_send_message(client, chat_id=chat_id, text=reply)
            return "saved_income"

        if parsed.categoria_id is None or parsed.categoria_nombre is None:
            return _prompt_category_selection(
                chat_id=chat_id,
                draft=parsed,
                categories=categories,
                client=client,
                pending_store=pending_store,
            )

        if isinstance(parsed, ParsedVariableExpense):
            reply = _persist_variable_expense(
                session,
                monto=parsed.monto,
                categoria_id=parsed.categoria_id,
                categoria_nombre=parsed.categoria_nombre,
                concepto=parsed.concepto,
            )
            _safe_send_message(client, chat_id=chat_id, text=reply)
            return "saved_variable_expense"

        reply = _persist_installment(
            session,
            monto_total=parsed.monto_total,
            moneda=parsed.moneda,
            cant_cuotas=parsed.cant_cuotas,
            categoria_id=parsed.categoria_id,
            categoria_nombre=parsed.categoria_nombre,
            concepto=parsed.concepto,
        )
        _safe_send_message(client, chat_id=chat_id, text=reply)
        return "saved_installment"
    except DomainError as exc:
        _release_read_transaction(session)
        _safe_send_message(client, chat_id=chat_id, text=_format_domain_error_hint(exc))
        return "replied_validation_error"


def _handle_callback_query(
    session: Session,
    *,
    callback_query: TelegramCallbackQuery,
    client: TelegramBotProtocol,
    pending_store: PendingSelectionStore,
) -> str:
    """Resolve an inline category selection or cancellation callback."""
    if callback_query.message is None or not callback_query.data:
        return "ignored_unsupported"

    chat_id = callback_query.message.chat.id
    parts = callback_query.data.split(":")

    if len(parts) == 2 and parts[0] == CALLBACK_CANCEL_PREFIX:
        entry = pending_store.pop(parts[1], chat_id=chat_id)
        if entry is None:
            _safe_finish_callback(
                client,
                callback_query=callback_query,
                toast_text="Esta carga ya expiró o fue procesada.",
                final_message="Esta carga ya expiró o fue procesada.",
            )
            return "expired_pending"
        _safe_finish_callback(
            client,
            callback_query=callback_query,
            toast_text="Carga cancelada.",
            final_message="Carga cancelada.",
        )
        return "cancelled_pending"

    if len(parts) != 3 or parts[0] != CALLBACK_CATEGORY_PREFIX:
        _safe_finish_callback(
            client,
            callback_query=callback_query,
            toast_text="Acción no reconocida.",
        )
        return "ignored_unsupported"

    entry_id = parts[1]
    try:
        selected_category_id = int(parts[2])
    except ValueError:
        _safe_finish_callback(
            client,
            callback_query=callback_query,
            toast_text="Categoría inválida.",
        )
        return "ignored_unsupported"

    entry = pending_store.pop(entry_id, chat_id=chat_id)
    if entry is None:
        _safe_finish_callback(
            client,
            callback_query=callback_query,
            toast_text="Esta carga ya expiró o fue procesada.",
            final_message="Esta carga ya expiró o fue procesada.",
        )
        return "expired_pending"

    categories = {cat.id: cat.nombre for cat in _load_category_options(session)}
    category_name = categories.get(selected_category_id)
    if category_name is None:
        _safe_finish_callback(
            client,
            callback_query=callback_query,
            toast_text="Categoría no disponible.",
            final_message=(
                "La categoría seleccionada fue desactivada o ya no existe. "
                "Volvé a enviar el mensaje."
            ),
        )
        return "replied_validation_error"

    draft = entry.draft
    try:
        if isinstance(draft, ParsedVariableExpense):
            reply = _persist_variable_expense(
                session,
                monto=draft.monto,
                categoria_id=selected_category_id,
                categoria_nombre=category_name,
                concepto=draft.concepto,
            )
            action = "saved_variable_expense"
        else:
            reply = _persist_installment(
                session,
                monto_total=draft.monto_total,
                moneda=draft.moneda,
                cant_cuotas=draft.cant_cuotas,
                categoria_id=selected_category_id,
                categoria_nombre=category_name,
                concepto=draft.concepto,
            )
            action = "saved_installment"
    except DomainError as exc:
        _release_read_transaction(session)
        _safe_finish_callback(
            client,
            callback_query=callback_query,
            toast_text="No se pudo guardar.",
            final_message=_format_domain_error_hint(exc),
        )
        return "replied_validation_error"

    _safe_finish_callback(
        client,
        callback_query=callback_query,
        toast_text="Guardado",
        final_message=reply,
    )
    return action


def process_update(
    session: Session,
    *,
    update: TelegramUpdate,
    allowed_chat_id: int,
    client: TelegramBotProtocol,
    pending_store: PendingSelectionStore | None = None,
    update_tracker: ProcessedUpdateTracker | None = None,
) -> str:
    """Process one Telegram `Update`, enforcing `allowed_chat_id` before dedup and DB access."""
    tracker = update_tracker if update_tracker is not None else _processed_updates
    store = pending_store if pending_store is not None else _pending_store

    if update.callback_query is not None:
        callback_message = update.callback_query.message
        if callback_message is None:
            return "ignored_unsupported"
        if callback_message.chat.id != allowed_chat_id:
            # Silently ignore unauthorized chats (no dedup eviction, no DB access, HTTP 200).
            logger.warning(
                "Rejected Telegram callback from unauthorized chat_id=%s.",
                callback_message.chat.id,
            )
            return "ignored_unauthorized"
        if not tracker.mark_if_new(update.update_id):
            return "ignored_duplicate"
        try:
            return _handle_callback_query(
                session,
                callback_query=update.callback_query,
                client=client,
                pending_store=store,
            )
        except Exception:
            tracker.unmark(update.update_id)
            raise

    if update.message is not None:
        if update.message.chat.id != allowed_chat_id:
            # Silently ignore unauthorized chats (no dedup eviction, no DB access, HTTP 200).
            logger.warning(
                "Rejected Telegram message from unauthorized chat_id=%s.",
                update.message.chat.id,
            )
            return "ignored_unauthorized"
        if not tracker.mark_if_new(update.update_id):
            return "ignored_duplicate"
        try:
            return _handle_text_message(
                session,
                message=update.message,
                client=client,
                pending_store=store,
            )
        except Exception:
            tracker.unmark(update.update_id)
            raise

    return "ignored_unsupported"
