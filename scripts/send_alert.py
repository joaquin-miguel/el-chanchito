"""CLI to send or simulate operational Telegram alerts.

Examples:
    uv run python scripts/send_alert.py --title "Prueba" --detail "Falla simulada" --dry-run
    uv run python scripts/send_alert.py --level info --title "Backup" --detail "OK"
"""

import argparse
import sys

from core.alerts import AlertLevel, format_alert_message, send_telegram_alert


def main(argv: list[str] | None = None) -> int:
    """Parse CLI flags and either preview (``--dry-run``) or deliver a Telegram alert."""
    parser = argparse.ArgumentParser(
        description="Envía (o simula con --dry-run) una alerta operativa por Telegram."
    )
    parser.add_argument(
        "--level",
        choices=[lvl.value.lower() for lvl in AlertLevel],
        default="error",
        help="Nivel de severidad de la alerta (info, warning, error).",
    )
    parser.add_argument("--title", required=True, help="Título breve del incidente.")
    parser.add_argument("--detail", required=True, help="Detalle del error o verificación.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Imprime el mensaje formateado sin conectarse a Telegram.",
    )
    args = parser.parse_args(argv)
    level = AlertLevel(args.level.upper())

    if args.dry_run:
        print(format_alert_message(args.title, args.detail, level=level))
        return 0

    sent = send_telegram_alert(args.title, args.detail, level=level)
    if sent:
        print("Alerta enviada por Telegram correctamente.")
        return 0
    print(
        "No se envió la alerta (revisá que TELEGRAM_BOT_TOKEN y TELEGRAM_ALLOWED_CHAT_ID "
        "estén definidos en tu .env)."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
