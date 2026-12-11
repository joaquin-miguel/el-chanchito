"""CLI to initialize the single owner account or rotate its password without public signup.

Usage (from `backend/`):
    uv run python scripts/create_owner.py --username joaquin
    uv run python scripts/create_owner.py --rotate-password
"""

from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Sequence
from pathlib import Path

BACKEND_SRC = Path(__file__).resolve().parents[1] / "src"
if str(BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(BACKEND_SRC))

from sqlalchemy.exc import SQLAlchemyError  # noqa: E402

from core.db import get_session_factory  # noqa: E402
from core.errors import DomainError  # noqa: E402
from modules.auth.service import (  # noqa: E402
    MIN_PASSWORD_LENGTH,
    create_owner,
    rotate_owner_password,
)


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser for owner creation and password rotation."""
    parser = argparse.ArgumentParser(
        prog="create_owner.py",
        description="Initialize the single owner account or rotate the existing owner password.",
    )
    parser.add_argument(
        "--username",
        type=str,
        default=None,
        help="Owner username (required when creating; optional safety check when rotating).",
    )
    parser.add_argument(
        "--rotate-password",
        action="store_true",
        help="Rotate the password of the existing owner and revoke all active refresh sessions.",
    )
    return parser


def prompt_username(provided: str | None) -> str:
    """Return the provided username or prompt interactively when omitted."""
    if provided is not None and provided.strip():
        return provided
    return input("Owner username: ")


def prompt_confirmed_password(*, prompt_label: str) -> str:
    """Prompt securely for a password twice using getpass (never passed via CLI args)."""
    first = getpass.getpass(f"{prompt_label} (min {MIN_PASSWORD_LENGTH} chars): ")
    second = getpass.getpass("Confirm password: ")
    if first != second:
        raise ValueError("Passwords do not match.")
    return first


def run_cli(argv: Sequence[str] | None = None) -> int:
    """Execute the create or rotate-password workflow via `modules.auth.service`."""
    args = build_parser().parse_args(argv)
    session_factory = get_session_factory()

    if args.rotate_password:
        new_password = prompt_confirmed_password(prompt_label="New owner password")
        with session_factory() as session:
            result = rotate_owner_password(
                session,
                new_password=new_password,
                username=args.username,
            )
        print(
            f"[OK] Password rotated for owner '{result.owner.username}'. "
            f"Revoked {result.revoked_sessions} active session(s)."
        )
        return 0

    username = prompt_username(args.username)
    password = prompt_confirmed_password(prompt_label="Owner password")
    with session_factory() as session:
        owner = create_owner(session, username=username, plain_password=password)

    print(
        f"[OK] Created single owner account '{owner.username}' "
        f"(id_owner_account={owner.id_owner_account})."
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint translating domain and operational errors into clean exit codes."""
    try:
        return run_cli(argv)
    except (DomainError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"[FAIL] Database error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt, EOFError:
        print("\nAborted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
