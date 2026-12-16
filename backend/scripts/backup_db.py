"""PostgreSQL 18 backup and restore CLI for el-chanchito (`negocio` schema).

Usage (from `backend/`):
    uv run python scripts/backup_db.py backup
    uv run python scripts/backup_db.py backup --output-dir ../backups --keep 7
    uv run python scripts/backup_db.py restore ../backups/el_chanchito_20261215_220000_ART.dump \\
        --target-url-env RESTORE_TEST_DATABASE_URL --confirm-restore
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from contextlib import suppress
from pathlib import Path
from typing import BinaryIO

BACKEND_DIR = Path(__file__).resolve().parents[1]
BACKEND_SRC = BACKEND_DIR / "src"
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_BACKUP_DIR = REPO_ROOT / "backups"
ENV_FILE = REPO_ROOT / ".env"

if str(BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(BACKEND_SRC))

import psycopg  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from psycopg import sql  # noqa: E402
from sqlalchemy.engine import URL, make_url  # noqa: E402

from core.alerts import TelegramAlertService, sanitize_alert_detail  # noqa: E402
from core.clock import now_art  # noqa: E402
from core.db import BUSINESS_SCHEMA  # noqa: E402

POSTGRES_DOCKER_IMAGE = "postgres:18.7-alpine"
MIN_PG_CLIENT_MAJOR = 18
DEFAULT_RETENTION_COUNT = 7
DEFAULT_URL_ENV = "MIGRATIONS_DATABASE_URL"
BACKUP_FILE_PERMISSIONS = 0o600
PG_TIMEOUT_SECONDS = 300
REQUIRED_EXTENSION = "btree_gist"

_PG_VERSION_RE = re.compile(r"\b(\d+)(?:\.\d+)?\b")
_BACKUP_FILENAME_RE = re.compile(r"^el_chanchito_\d{8}_\d{6}_ART\.dump$")


class BackupError(RuntimeError):
    """Raised when a backup, verification, retention, or restore step fails."""


def _load_db_url(env_var: str) -> URL:
    """Read and validate a PostgreSQL URL from the environment."""
    raw = os.environ.get(env_var, "").strip()
    if not raw:
        raise BackupError(f"Missing environment variable '{env_var}'.")
    try:
        parsed = make_url(raw)
    except Exception as exc:
        raise BackupError(f"Invalid PostgreSQL URL in '{env_var}'.") from exc
    if not parsed.drivername.startswith("postgresql") or not parsed.database:
        raise BackupError(f"'{env_var}' must be a valid PostgreSQL URL with a database name.")
    return parsed


def _describe_url(url: URL) -> str:
    """Return a password-free `user@host:port/database` label for logs and alerts."""
    port = f":{url.port}" if url.port else ""
    return f"{url.username or 'unknown'}@{url.host or 'localhost'}{port}/{url.database}"


def _to_libpq_uri(url: URL, *, include_password: bool) -> str:
    """Render a standard `postgresql://` URI preserving all query params (e.g. Neon `options`)."""
    return URL.create(
        drivername="postgresql",
        username=url.username,
        password=url.password if include_password else None,
        host=url.host,
        port=url.port,
        database=url.database,
        query=url.query,
    ).render_as_string(hide_password=False)


def _use_native_pg_client() -> bool:
    """Return True if local `pg_dump`/`pg_restore` >= 18 exist; otherwise fallback to Docker."""
    pg_dump = shutil.which("pg_dump")
    if pg_dump is None or shutil.which("pg_restore") is None:
        return False
    try:
        res = subprocess.run([pg_dump, "--version"], capture_output=True, text=True, timeout=10)
    except OSError, subprocess.SubprocessError:
        return False
    match = _PG_VERSION_RE.search(res.stdout) if res.returncode == 0 else None
    return match is not None and int(match.group(1)) >= MIN_PG_CLIENT_MAJOR


def _run_pg_tool(
    tool_args: Sequence[str],
    *,
    password: str | None = None,
    stdin_file: BinaryIO | None = None,
    stdout_file: BinaryIO | None = None,
    docker_mounts: Sequence[str] = (),
) -> subprocess.CompletedProcess[bytes]:
    """Run pg_dump/pg_restore natively (>=18) or via `postgres:18.7-alpine` without CLI secrets."""
    proc_env = dict(os.environ)
    if password is not None:
        proc_env["PGPASSWORD"] = password

    if _use_native_pg_client():
        command = list(tool_args)
    else:
        if shutil.which("docker") is None:
            raise BackupError(
                f"Neither PostgreSQL {MIN_PG_CLIENT_MAJOR}+ tools nor Docker were found in PATH."
            )
        command = ["docker", "run", "--rm", "--network", "host"]
        if stdin_file is not None:
            command.append("-i")
        for mount in docker_mounts:
            command.extend(["-v", mount])
        # `-e PGPASSWORD` without `=value` forwards the secret via env (never visible in `ps`).
        if password is not None:
            command.extend(["-e", "PGPASSWORD"])
        command.extend([POSTGRES_DOCKER_IMAGE, *tool_args])

    try:
        return subprocess.run(
            command,
            env=proc_env,
            stdin=stdin_file,
            stdout=stdout_file if stdout_file is not None else subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=PG_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise BackupError(f"PostgreSQL client timed out after {PG_TIMEOUT_SECONDS}s.") from exc
    except OSError as exc:
        raise BackupError(f"Failed to launch PostgreSQL client ({type(exc).__name__}).") from exc


def prune_old_backups(backup_dir: Path, *, keep: int = DEFAULT_RETENTION_COUNT) -> list[Path]:
    """Keep the newest `keep` timestamped backups and delete older ones, ignoring other files."""
    if keep < 1:
        raise BackupError("Retention count (--keep) must be at least 1.")
    if not backup_dir.exists():
        return []

    dumps = sorted(
        (
            entry
            for entry in backup_dir.iterdir()
            if entry.is_file() and _BACKUP_FILENAME_RE.fullmatch(entry.name) is not None
        ),
        key=lambda path: path.name,
        reverse=True,
    )
    deleted: list[Path] = []
    for stale in dumps[keep:]:
        stale.unlink()
        deleted.append(stale)
    return deleted


def filter_toc_excluding_schema(
    toc_lines: Sequence[str],
    *,
    schema: str = BUSINESS_SCHEMA,
) -> list[str]:
    """Omit `CREATE SCHEMA <schema>` TOC entries so restore preserves `bootstrap_pg.sql` grants."""
    filtered: list[str] = []
    for line in toc_lines:
        tokens = line.strip().split()
        if not tokens or tokens[0].startswith(";"):
            continue
        is_schema_create = (
            len(tokens) >= 5
            and tokens[3] == "SCHEMA"
            and (
                tokens[4] == schema
                or (len(tokens) >= 6 and tokens[4] == "-" and tokens[5] == schema)
            )
        )
        if not is_schema_create:
            filtered.append(line)
    return filtered


def _verify_dump_archive(dump_path: Path) -> list[str]:
    """Validate dump archive integrity with `pg_restore --list` and return TOC lines."""
    if not dump_path.is_file() or dump_path.stat().st_size == 0:
        raise BackupError(f"Backup archive '{dump_path.name}' is empty.")

    with dump_path.open("rb") as fh:
        res = _run_pg_tool(["pg_restore", "--format=custom", "--list"], stdin_file=fh)
    if res.returncode != 0:
        err = res.stderr.decode("utf-8", errors="replace").strip()
        raise BackupError(f"pg_restore --list failed: {sanitize_alert_detail(err)}")

    toc = [
        line
        for line in res.stdout.decode("utf-8", errors="replace").splitlines()
        if line.strip() and not line.lstrip().startswith(";")
    ]
    if not toc:
        raise BackupError(f"Backup archive '{dump_path.name}' contains zero TOC entries.")
    return toc


def run_backup(*, output_dir: Path, keep: int, url_env: str) -> Path:
    """Dump `negocio` atomically (`0600`), verify archive, prune old copies, and alert on fail."""
    if keep < 1:
        raise BackupError("Retention count (--keep) must be at least 1.")

    parsed_url = _load_db_url(url_env)
    target_label = _describe_url(parsed_url)
    safe_uri = _to_libpq_uri(parsed_url, include_password=False)
    output_dir.mkdir(parents=True, exist_ok=True)

    final_path = output_dir / f"el_chanchito_{now_art().strftime('%Y%m%d_%H%M%S_ART')}.dump"
    tmp_path = output_dir / f".{final_path.name}.tmp"
    stage = "pg_dump"

    try:
        print(f"[INFO] Dumping schema '{BUSINESS_SCHEMA}' from {target_label}...")
        # Create temp file atomically with 0600 permissions (avoids umask 0644 TOCTOU window).
        fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, BACKUP_FILE_PERMISSIONS)
        with os.fdopen(fd, "wb") as out_fh:
            res = _run_pg_tool(
                [
                    "pg_dump",
                    "--format=custom",
                    "--compress=9",
                    "--no-owner",
                    "--no-privileges",
                    f"--schema={BUSINESS_SCHEMA}",
                    f"--dbname={safe_uri}",
                ],
                password=parsed_url.password,
                stdout_file=out_fh,
            )
        if res.returncode != 0:
            err = res.stderr.decode("utf-8", errors="replace").strip()
            raise BackupError(f"pg_dump failed: {sanitize_alert_detail(err)}")

        stage = "verify"
        toc = _verify_dump_archive(tmp_path)

        stage = "commit"
        os.replace(tmp_path, final_path)

        stage = "retention"
        removed = prune_old_backups(output_dir, keep=keep)

        size_kb = final_path.stat().st_size / 1024
        print(f"[OK] Backup created: {final_path} ({size_kb:.1f} KiB, {len(toc)} TOC entries)")
        print(f"[OK] Retention applied (keep={keep}, pruned={len(removed)})")
        return final_path
    except Exception as exc:
        with suppress(OSError):
            tmp_path.unlink(missing_ok=True)
        alert_service = TelegramAlertService.from_env(cooldown_seconds=0)
        if alert_service.is_configured:
            sent = alert_service.notify_backup_failure(
                stage=stage,
                reason=str(exc) or type(exc).__name__,
                target_label=target_label,
            )
            print(f"[INFO] Telegram failure alert {'sent' if sent else 'failed'}.", file=sys.stderr)
        raise


def _assert_empty_target_schema(conn: psycopg.Connection[tuple[object, ...]]) -> None:
    """Confirm target DB has `btree_gist`, `negocio` schema, and zero tables/views/sequences."""
    if not conn.execute(
        "SELECT 1 FROM pg_extension WHERE extname = %s", (REQUIRED_EXTENSION,)
    ).fetchone():
        raise BackupError(
            f"Extension '{REQUIRED_EXTENSION}' missing. Run backend/scripts/bootstrap_pg.sql first."
        )
    if not conn.execute(
        "SELECT 1 FROM information_schema.schemata WHERE schema_name = %s", (BUSINESS_SCHEMA,)
    ).fetchone():
        raise BackupError(
            f"Schema '{BUSINESS_SCHEMA}' missing. Run backend/scripts/bootstrap_pg.sql first."
        )

    existing = conn.execute(
        """
        SELECT table_name FROM information_schema.tables WHERE table_schema = %s
        UNION
        SELECT sequence_name FROM information_schema.sequences WHERE sequence_schema = %s
        ORDER BY 1
        """,
        (BUSINESS_SCHEMA, BUSINESS_SCHEMA),
    ).fetchall()
    if existing:
        preview = ", ".join(str(row[0]) for row in existing[:5])
        raise BackupError(
            f"Target schema '{BUSINESS_SCHEMA}' is NOT empty ({len(existing)} objects: {preview})."
        )


def _print_post_restore_summary(conn: psycopg.Connection[tuple[object, ...]]) -> None:
    """Dynamically count all restored base tables and check `v_cuotas_mensuales`."""
    tables = [
        str(row[0])
        for row in conn.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = %s AND table_type = 'BASE TABLE' ORDER BY table_name",
            (BUSINESS_SCHEMA,),
        ).fetchall()
    ]
    counts: list[str] = []
    for table in tables:
        row = conn.execute(
            sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(BUSINESS_SCHEMA, table))
        ).fetchone()
        counts.append(f"{table}={int(str(row[0])) if row else 0}")

    print("[OK] Post-restore table counts: " + (", ".join(counts) if counts else "none"))
    if conn.execute(
        "SELECT 1 FROM information_schema.views "
        "WHERE table_schema = %s AND table_name = 'v_cuotas_mensuales'",
        (BUSINESS_SCHEMA,),
    ).fetchone():
        print("[OK] View negocio.v_cuotas_mensuales restored successfully")


def run_restore(*, backup_file: Path, target_url_env: str, confirm_restore: bool) -> None:
    """Restore a verified custom-format dump atomically into an empty `negocio` schema."""
    if not confirm_restore:
        raise BackupError("Refusing to restore without --confirm-restore.")
    if not backup_file.is_file():
        raise BackupError(f"Backup file not found: {backup_file}")

    parsed_url = _load_db_url(target_url_env)
    target_label = _describe_url(parsed_url)
    full_dsn = _to_libpq_uri(parsed_url, include_password=True)
    safe_uri = _to_libpq_uri(parsed_url, include_password=False)

    filtered_toc = filter_toc_excluding_schema(_verify_dump_archive(backup_file))
    if not filtered_toc:
        raise BackupError(f"Archive '{backup_file.name}' has no restorable objects.")

    with psycopg.connect(full_dsn) as conn:
        _assert_empty_target_schema(conn)

    # Keep TOC file alongside the dump so rootless/Snap Docker mounts always stay accessible.
    toc_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=backup_file.parent.resolve(),
            prefix=".restore_toc_",
            suffix=".list",
            delete=False,
        ) as toc_fh:
            toc_fh.write("\n".join(filtered_toc) + "\n")
            toc_path = Path(toc_fh.name)
        os.chmod(toc_path, 0o644)

        native = _use_native_pg_client()
        use_list = str(toc_path) if native else "/tmp/restore.list"
        mounts = () if native else (f"{toc_path}:/tmp/restore.list:ro",)

        print(
            f"[INFO] Restoring {backup_file.name} ({len(filtered_toc)} objects) -> {target_label}"
        )
        with backup_file.open("rb") as in_fh:
            res = _run_pg_tool(
                [
                    "pg_restore",
                    "--format=custom",
                    "--no-owner",
                    "--no-privileges",
                    "--exit-on-error",
                    "--single-transaction",
                    f"--use-list={use_list}",
                    f"--dbname={safe_uri}",
                ],
                password=parsed_url.password,
                stdin_file=in_fh,
                docker_mounts=mounts,
            )
    finally:
        if toc_path is not None:
            with suppress(OSError):
                toc_path.unlink(missing_ok=True)

    if res.returncode != 0:
        err = res.stderr.decode("utf-8", errors="replace").strip()
        raise BackupError(f"pg_restore failed: {sanitize_alert_detail(err)}")

    print(f"[OK] Restore committed atomically into {target_label}")
    with psycopg.connect(full_dsn) as conn:
        _print_post_restore_summary(conn)


def build_parser() -> argparse.ArgumentParser:
    """Build CLI parser for PostgreSQL backup and restore subcommands."""
    parser = argparse.ArgumentParser(
        prog="backup_db.py",
        description="PostgreSQL 18 backup (7-copy retention) and verified restore CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    b_cmd = sub.add_parser("backup", help="Dump `negocio`, verify archive, and prune old copies.")
    b_cmd.add_argument("--output-dir", type=Path, default=DEFAULT_BACKUP_DIR)
    b_cmd.add_argument("--keep", type=int, default=DEFAULT_RETENTION_COUNT)
    b_cmd.add_argument("--url-env", type=str, default=DEFAULT_URL_ENV)

    r_cmd = sub.add_parser("restore", help="Restore a .dump into an empty `negocio` schema.")
    r_cmd.add_argument("backup_file", type=Path)
    r_cmd.add_argument("--target-url-env", type=str, default=DEFAULT_URL_ENV)
    r_cmd.add_argument("--confirm-restore", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint mapping operational errors to non-zero exit codes."""
    load_dotenv(ENV_FILE, override=False)
    args = build_parser().parse_args(argv)
    try:
        if args.command == "backup":
            run_backup(output_dir=args.output_dir, keep=args.keep, url_env=args.url_env)
        else:
            run_restore(
                backup_file=args.backup_file,
                target_url_env=args.target_url_env,
                confirm_restore=bool(args.confirm_restore),
            )
    except (BackupError, psycopg.Error, OSError) as exc:
        print(f"[FAIL] {sanitize_alert_detail(str(exc))}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
