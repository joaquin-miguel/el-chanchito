"""Tests for Telegram bot handlers, chat-ID security gate, inline buttons and HTTP client."""

import json
from dataclasses import dataclass
from typing import Any

import httpx2
import pytest

from app.api_client import ChanchitoApiClient
from bot.handlers import BotHandler
from bot.telegram_client import InlineButton, TelegramClient, TelegramClientError

ALLOWED_CHAT_ID = 123456
OTHER_CHAT_ID = 999999
DUMMY_API_TOKEN = "test-api-token"  # noqa: S105
DUMMY_BOT_TOKEN = "123456:SECRET_TELEGRAM_TOKEN"  # noqa: S105


@dataclass
class SentMessage:
    chat_id: int
    text: str
    inline_keyboard: list[list[InlineButton]] | None = None


class FakeTelegram:
    """In-memory spy implementing ``TelegramGateway``."""

    def __init__(self) -> None:
        self.sent: list[SentMessage] = []
        self.edited: list[tuple[int, int, str]] = []
        self.answered_callbacks: list[str] = []

    def send_message(
        self,
        chat_id: int,
        text: str,
        *,
        inline_keyboard: list[list[InlineButton]] | None = None,
    ) -> None:
        self.sent.append(SentMessage(chat_id=chat_id, text=text, inline_keyboard=inline_keyboard))

    def answer_callback_query(self, callback_query_id: str, *, text: str | None = None) -> None:
        self.answered_callbacks.append(callback_query_id)

    def edit_message_text(self, chat_id: int, message_id: int, text: str) -> None:
        self.edited.append((chat_id, message_id, text))


def _make_mock_api(
    *,
    recorded_calls: list[tuple[str, str, Any]],
    rates_status: int = 200,
) -> ChanchitoApiClient:
    def _handler(request: httpx2.Request) -> httpx2.Response:
        body: dict[str, Any] = json.loads(request.content.decode()) if request.content else {}
        recorded_calls.append((request.method, request.url.path, body))

        if request.method == "GET" and request.url.path == "/api/v1/categories":
            return httpx2.Response(
                200,
                json=[{"id": 1, "name": "Comida"}, {"id": 2, "name": "Compras"}],
            )
        if request.method == "POST" and request.url.path == "/api/v1/expenses/variable":
            return httpx2.Response(
                201,
                json={
                    "id": 10,
                    "occurred_on": body["occurred_on"],
                    "concept": body["concept"],
                    "category_id": 1,
                    "category": body["category"],
                    "amount": body["amount"],
                    "created_at": "2026-11-29T12:00:00-03:00",
                },
            )
        if request.method == "POST" and request.url.path == "/api/v1/incomes":
            return httpx2.Response(
                201,
                json={
                    "id": 11,
                    "occurred_on": body["occurred_on"],
                    "concept": body["concept"],
                    "kind": body["kind"],
                    "amount": body["amount"],
                    "currency": body["currency"],
                    "created_at": "2026-11-29T12:00:00-03:00",
                },
            )
        if request.method == "POST" and request.url.path == "/api/v1/installments":
            return httpx2.Response(
                201,
                json={
                    "id": 12,
                    "concept": body["concept"],
                    "category_id": 2,
                    "category": body["category"],
                    "total_amount": body["total_amount"],
                    "installment_count": body["installment_count"],
                    "first_installment_month": body["first_installment_month"],
                    "interest_rate_pct": body["interest_rate_pct"],
                    "actual_installment_amount": None,
                    "financed_total": "144000.00",
                    "purchase_date": body["purchase_date"],
                    "created_at": "2026-11-29T12:00:00-03:00",
                },
            )
        if request.method == "GET" and request.url.path == "/api/v1/summary":
            return httpx2.Response(
                200,
                json={
                    "month": "2026-11-01",
                    "income_ars": "500000.00",
                    "income_usd": "0.00",
                    "fixed_expenses": "100000.00",
                    "variable_expenses": "54500.00",
                    "installments": "100000.00",
                    "total_expenses": "254500.00",
                    "balance_ars": "245500.00",
                    "installment_items": [],
                },
            )
        if request.method == "GET" and request.url.path == "/api/v1/rates":
            if rates_status != 200:
                return httpx2.Response(rates_status, json={"detail": "Sin cotizaciones"})
            return httpx2.Response(
                200,
                json={
                    "reference_type": "mep",
                    "reference_rate": {
                        "quoted_on": "2026-11-29",
                        "currency": "USD",
                        "kind": "mep",
                        "buy": "1647.9000",
                        "sell": "1661.9000",
                        "source": "dolarapi",
                        "updated_at": "2026-11-29T12:00:00-03:00",
                    },
                    "rates": [],
                    "is_stale": False,
                    "fetched_at": "2026-11-29T12:00:00-03:00",
                },
            )
        return httpx2.Response(404)

    return ChanchitoApiClient(
        "https://api.chanchito.test",
        DUMMY_API_TOKEN,
        transport=httpx2.MockTransport(_handler),
    )


def _text_update(chat_id: int, text: str) -> dict[str, Any]:
    return {"update_id": 1, "message": {"chat": {"id": chat_id}, "text": text}}


def _callback_update(chat_id: int, callback_data: str, *, message_id: int = 77) -> dict[str, Any]:
    return {
        "update_id": 2,
        "callback_query": {
            "id": "cb-1",
            "data": callback_data,
            "message": {"message_id": message_id, "chat": {"id": chat_id}},
        },
    }


class TestBotHandlers:
    def test_ignores_unauthorized_chat_id_silently(self) -> None:
        api_calls: list[tuple[str, str, Any]] = []
        tg = FakeTelegram()
        handler = BotHandler(
            allowed_chat_id=ALLOWED_CHAT_ID,
            api_client=_make_mock_api(recorded_calls=api_calls),
            telegram=tg,
        )

        handler.handle_update(_text_update(OTHER_CHAT_ID, "4500 com empanadas"))
        handler.handle_update(_callback_update(OTHER_CHAT_ID, "cat:deadbeef:1"))

        assert api_calls == []
        assert tg.sent == []
        assert tg.edited == []
        assert tg.answered_callbacks == []

    def test_direct_expense_posts_to_api_and_sends_single_line_confirmation(self) -> None:
        api_calls: list[tuple[str, str, Any]] = []
        tg = FakeTelegram()
        handler = BotHandler(
            allowed_chat_id=ALLOWED_CHAT_ID,
            api_client=_make_mock_api(recorded_calls=api_calls),
            telegram=tg,
        )

        handler.handle_update(_text_update(ALLOWED_CHAT_ID, "4500 com empanadas"))

        assert api_calls[0][0:2] == ("POST", "/api/v1/expenses/variable")
        assert api_calls[0][2]["amount"] == "4500"
        assert api_calls[0][2]["category"] == "Comida"
        assert api_calls[0][2]["concept"] == "empanadas"

        assert len(tg.sent) == 1
        reply = tg.sent[0].text
        assert "\n" not in reply
        assert "$ 4.500,00" in reply
        assert "Comida" in reply
        assert "$ 245.500,00" in reply
        assert "USD 147,72 MEP" in reply

    def test_missing_category_shows_buttons_and_callback_saves_expense(self) -> None:
        api_calls: list[tuple[str, str, Any]] = []
        tg = FakeTelegram()
        handler = BotHandler(
            allowed_chat_id=ALLOWED_CHAT_ID,
            api_client=_make_mock_api(recorded_calls=api_calls),
            telegram=tg,
        )

        handler.handle_update(_text_update(ALLOWED_CHAT_ID, "4500 empanadas"))

        assert len(tg.sent) == 1
        keyboard = tg.sent[0].inline_keyboard
        assert keyboard is not None
        comida_button = keyboard[0][0]
        assert comida_button.text == "Comida"

        handler.handle_update(_callback_update(ALLOWED_CHAT_ID, comida_button.callback_data))

        assert tg.answered_callbacks == ["cb-1"]
        assert any(call[0:2] == ("POST", "/api/v1/expenses/variable") for call in api_calls)
        assert len(tg.edited) == 1
        edited_text = tg.edited[0][2]
        assert "\n" not in edited_text
        assert "$ 4.500,00" in edited_text
        assert "Comida" in edited_text

    def test_income_installments_and_balance_when_rates_unavailable(self) -> None:
        api_calls: list[tuple[str, str, Any]] = []
        tg = FakeTelegram()
        handler = BotHandler(
            allowed_chat_id=ALLOWED_CHAT_ID,
            api_client=_make_mock_api(recorded_calls=api_calls, rates_status=503),
            telegram=tg,
        )

        handler.handle_update(_text_update(ALLOWED_CHAT_ID, "+200 usd bono"))
        handler.handle_update(_text_update(ALLOWED_CHAT_ID, "120000 6c 20% compras tele"))
        handler.handle_update(_text_update(ALLOWED_CHAT_ID, "/saldo"))

        assert any(call[0:2] == ("POST", "/api/v1/incomes") for call in api_calls)
        assert any(call[0:2] == ("POST", "/api/v1/installments") for call in api_calls)
        assert len(tg.sent) == 3
        assert "USD 200,00" in tg.sent[0].text
        assert "6c (+20 %)" in tg.sent[1].text
        assert "Resumen de Noviembre 2026" in tg.sent[2].text
        assert "Usado: 50,9 %" in tg.sent[2].text


class TestTelegramClient:
    def test_sends_inline_keyboard_and_never_leaks_token_in_errors(self) -> None:
        captured_payloads: list[dict[str, Any]] = []

        def _ok_handler(request: httpx2.Request) -> httpx2.Response:
            captured_payloads.append(json.loads(request.content.decode()))
            return httpx2.Response(200, json={"ok": True, "result": {"message_id": 1}})

        client = TelegramClient(
            DUMMY_BOT_TOKEN,
            transport=httpx2.MockTransport(_ok_handler),
        )
        client.send_message(
            ALLOWED_CHAT_ID,
            "Elegí categoría",
            inline_keyboard=[[InlineButton(text="Comida", callback_data="cat:abc:1")]],
        )
        assert captured_payloads[0]["reply_markup"]["inline_keyboard"][0][0]["text"] == "Comida"

        def _fail_handler(request: httpx2.Request) -> httpx2.Response:
            return httpx2.Response(500, text="server error")

        failing_client = TelegramClient(
            DUMMY_BOT_TOKEN,
            transport=httpx2.MockTransport(_fail_handler),
        )
        with pytest.raises(TelegramClientError) as exc_info:
            failing_client.send_message(ALLOWED_CHAT_ID, "hola")

        assert DUMMY_BOT_TOKEN not in str(exc_info.value)
