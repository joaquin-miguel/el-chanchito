"""Central `/api/v1` router aggregator assembling public and protected module routers."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from modules.analytics.router import analytics_router
from modules.auth.dependencies import require_authenticated_owner
from modules.auth.router import protected_auth_router, public_auth_router
from modules.budgets.router import budgets_router
from modules.categories.router import categories_router
from modules.fixed_expenses.router import fixed_expenses_router
from modules.installments.router import installments_router
from modules.movements.router import movements_router
from modules.payment_methods.router import payment_methods_router
from modules.rates.router import rates_router
from modules.settings.router import settings_router
from modules.telegram.router import telegram_router
from modules.trips.router import trips_router

API_V1_PREFIX = "/api/v1"


def build_api_v1_router() -> APIRouter:
    """Assemble all v1 routes, keeping the centralized Bearer guard on protected modules."""
    v1_router = APIRouter(prefix=API_V1_PREFIX)

    # Public auth endpoints (`/login`, `/refresh`, `/logout`) stay outside the Bearer guard.
    v1_router.include_router(public_auth_router)

    # Telegram webhook authenticates with `X-Telegram-Bot-Api-Secret-Token` instead of user JWT.
    v1_router.include_router(telegram_router)

    # Single centralized authentication guard applied once to every protected `/api/v1` module.
    protected_router = APIRouter(dependencies=[Depends(require_authenticated_owner)])
    protected_router.include_router(analytics_router)
    protected_router.include_router(protected_auth_router)
    protected_router.include_router(budgets_router)
    protected_router.include_router(categories_router)
    protected_router.include_router(fixed_expenses_router)
    protected_router.include_router(installments_router)
    protected_router.include_router(movements_router)
    protected_router.include_router(payment_methods_router)
    protected_router.include_router(rates_router)
    protected_router.include_router(settings_router)
    protected_router.include_router(trips_router)
    v1_router.include_router(protected_router)

    return v1_router
