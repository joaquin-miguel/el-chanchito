"""Telegram bot adapter for el-chanchito (quick capture and read-only balance checks).

Strictly decoupled: the bot never imports SQLAlchemy or services directly; every
movement creation and monthly summary lookup goes through the FastAPI backend.
Editing and deleting movements are intentionally excluded from the bot (web UI only).
"""
