#!/usr/bin/env python3
"""RDS MySQL ops proxy — connect from Hub host using local/secrets/rds.env.

Uses the system ``mysql`` / ``mysqldump`` clients (already on this machine).
Does not modify Hub application code; safe for connectivity and schema ops.

Examples:
  python3 local/scripts/rds_proxy.py ping
  python3 local/scripts/rds_proxy.py status
  python3 local/scripts/rds_proxy.py databases
  python3 local/scripts/rds_proxy.py tables
  python3 local/scripts/rds_proxy.py query "SHOW TABLES"
  python3 local/scripts/rds_proxy.py ensure-db
  python3 local/scripts/rds_proxy.py exec --yes "CREATE TABLE smoke(id INT PRIMARY KEY)"
"""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ENV = ROOT / "secrets" / "rds.env"
MUTATING_PREFIXES = (
    "insert",
    "update",
    "delete",
    "replace",
    "alter",
    "drop",
    "create",
    "truncate",
    "rename",
    "grant",
    "revoke",
    "flush",
    "load",
    "call",
)


def _load_env(path: Path) -> None:
    if not path.is_file():
        raise SystemExit(
            f"missing {path}\n"
            f"  cp {path.parent / 'rds.env.example'} {path}\n"
            "  then fill RDS_HOST / RDS_USER / RDS_PASSWORD (see docs)"
        )
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _cfg() -> dict[str, str]:
    host = os.environ.get("RDS_HOST", "").strip()
    user = os.environ.get("RDS_USER", "").strip()
    password = os.environ.get("RDS_PASSWORD", "")
    port = os.environ.get("RDS_PORT", "3306").strip() or "3306"
    database = os.environ.get("RDS_DATABASE", "").strip()
    charset = os.environ.get("RDS_CHARSET", "utf8mb4").strip() or "utf8mb4"
    timeout = os.environ.get("RDS_CONNECT_TIMEOUT", "10").strip() or "10"
    if not host or not user:
        raise SystemExit("RDS_HOST and RDS_USER are required in rds.env")
    if password == "":
        raise SystemExit("RDS_PASSWORD is empty in rds.env")
    return {
        "host": host,
        "user": user,
        "password": password,
        "port": port,
        "database": database,
        "charset": charset,
        "timeout": timeout,
    }


def _mysql_base(cfg: dict[str, str], *, use_database: bool = True) -> list[str]:
    cmd = [
        "mysql",
        f"--host={cfg['host']}",
        f"--port={cfg['port']}",
        f"--user={cfg['user']}",
        f"--password={cfg['password']}",
        f"--default-character-set={cfg['charset']}",
        f"--connect-timeout={cfg['timeout']}",
        "--batch",
        "--raw",
        "--show-warnings",
    ]
    if use_database and cfg["database"]:
        cmd.append(f"--database={cfg['database']}")
    return cmd


def _run(
    args: list[str],
    *,
    sql: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    # Avoid password showing in `ps` as much as possible: still passed as argv
    # (mysql client limitation). Prefer short-lived ops; do not log argv.
    env = os.environ.copy()
    try:
        completed = subprocess.run(
            args,
            input=sql,
            text=True,
            capture_output=True,
            check=False,
            env=env,
        )
    except FileNotFoundError as exc:
        raise SystemExit(
            "mysql client not found; install mysql-client or use PATH with mysql"
        ) from exc
    if check and completed.returncode != 0:
        err = (completed.stderr or completed.stdout or "").strip()
        # Strip password echoes if any
        raise SystemExit(f"mysql failed (exit {completed.returncode}):\n{err}")
    return completed


def _print_result(completed: subprocess.CompletedProcess[str]) -> None:
    out = completed.stdout or ""
    err = completed.stderr or ""
    # mysql often prints "mysql: [Warning] Using a password on the command line..."
    warnings = [
        line
        for line in err.splitlines()
        if line.strip() and "Using a password on the command line" not in line
    ]
    if out:
        sys.stdout.write(out if out.endswith("\n") else out + "\n")
    if warnings:
        sys.stderr.write("\n".join(warnings) + "\n")


def cmd_ping(cfg: dict[str, str]) -> int:
    completed = _run(_mysql_base(cfg, use_database=False) + ["-e", "SELECT 1 AS ok;"])
    _print_result(completed)
    print(
        f"OK host={cfg['host']} port={cfg['port']} user={cfg['user']} "
        f"database={cfg['database'] or '(none)'}"
    )
    return 0


def cmd_status(cfg: dict[str, str]) -> int:
    sql = """
SELECT
  @@version AS version,
  @@hostname AS hostname,
  USER() AS session_user,
  DATABASE() AS current_database,
  @@character_set_server AS charset_server,
  @@collation_server AS collation_server;
SHOW VARIABLES WHERE Variable_name IN
  ('max_connections','innodb_buffer_pool_size','time_zone','sql_mode');
"""
    completed = _run(_mysql_base(cfg), sql=sql)
    _print_result(completed)
    return 0


def cmd_databases(cfg: dict[str, str]) -> int:
    completed = _run(
        _mysql_base(cfg, use_database=False) + ["-e", "SHOW DATABASES;"]
    )
    _print_result(completed)
    return 0


def cmd_tables(cfg: dict[str, str]) -> int:
    if not cfg["database"]:
        raise SystemExit("RDS_DATABASE is empty; set it or pass --database")
    completed = _run(_mysql_base(cfg) + ["-e", "SHOW FULL TABLES;"])
    _print_result(completed)
    return 0


def cmd_describe(cfg: dict[str, str], table: str) -> int:
    if not table:
        raise SystemExit("table name required")
    safe = table.replace("`", "")
    completed = _run(_mysql_base(cfg) + ["-e", f"SHOW CREATE TABLE `{safe}`;"])
    _print_result(completed)
    completed = _run(_mysql_base(cfg) + ["-e", f"DESCRIBE `{safe}`;"])
    _print_result(completed)
    return 0


def _looks_mutating(sql: str) -> bool:
    stripped = sql.lstrip().lstrip("(").lstrip().lower()
    return stripped.startswith(MUTATING_PREFIXES)


def cmd_query(cfg: dict[str, str], sql: str, *, allow_write: bool) -> int:
    if not sql.strip():
        raise SystemExit("SQL is empty")
    if _looks_mutating(sql) and not allow_write:
        raise SystemExit(
            "refusing mutating SQL in query mode; use: exec --yes \"...\""
        )
    completed = _run(_mysql_base(cfg), sql=sql if sql.endswith(";") else sql + ";")
    _print_result(completed)
    return 0


def cmd_exec(cfg: dict[str, str], sql: str, *, yes: bool) -> int:
    if not yes:
        raise SystemExit("refusing exec without --yes")
    if not sql.strip():
        raise SystemExit("SQL is empty")
    completed = _run(_mysql_base(cfg), sql=sql if sql.endswith(";") else sql + ";")
    _print_result(completed)
    print("OK exec")
    return 0


def cmd_ensure_db(cfg: dict[str, str]) -> int:
    db = cfg["database"]
    if not db:
        raise SystemExit("RDS_DATABASE required for ensure-db")
    safe = db.replace("`", "")
    sql = (
        f"CREATE DATABASE IF NOT EXISTS `{safe}` "
        f"DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    )
    # CREATE DATABASE cannot run while connected to a non-existing DB
    completed = _run(_mysql_base(cfg, use_database=False), sql=sql)
    _print_result(completed)
    completed = _run(
        _mysql_base(cfg, use_database=False)
        + [
            "-e",
            f"SHOW CREATE DATABASE `{safe}`; "
            f"SELECT SCHEMA_NAME, DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME "
            f"FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='{safe}';",
        ]
    )
    _print_result(completed)
    print(f"OK ensure-db database={safe}")
    return 0


def cmd_dump_schema(cfg: dict[str, str], output: Path | None) -> int:
    if not cfg["database"]:
        raise SystemExit("RDS_DATABASE required for dump-schema")
    cmd = [
        "mysqldump",
        f"--host={cfg['host']}",
        f"--port={cfg['port']}",
        f"--user={cfg['user']}",
        f"--password={cfg['password']}",
        f"--default-character-set={cfg['charset']}",
        "--no-data",
        "--routines",
        "--triggers",
        "--single-transaction",
        "--set-gtid-purged=OFF",
        cfg["database"],
    ]
    try:
        completed = subprocess.run(cmd, text=True, capture_output=True, check=False)
    except FileNotFoundError as exc:
        raise SystemExit("mysqldump not found") from exc
    if completed.returncode != 0:
        err = (completed.stderr or "").strip()
        raise SystemExit(f"mysqldump failed:\n{err}")
    text = completed.stdout or ""
    if output:
        output.write_text(text, encoding="utf-8")
        print(f"OK wrote schema → {output}")
    else:
        sys.stdout.write(text)
    return 0


def cmd_import_sql(cfg: dict[str, str], path: Path, *, yes: bool) -> int:
    if not yes:
        raise SystemExit("refusing import without --yes")
    if not path.is_file():
        raise SystemExit(f"missing SQL file: {path}")
    sql = path.read_text(encoding="utf-8")
    completed = _run(_mysql_base(cfg), sql=sql)
    _print_result(completed)
    print(f"OK imported {path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="BeeAgent RDS MySQL proxy (ops client)",
    )
    parser.add_argument(
        "--env",
        type=Path,
        default=DEFAULT_ENV,
        help=f"env file (default: {DEFAULT_ENV})",
    )
    parser.add_argument(
        "--database",
        default=None,
        help="override RDS_DATABASE for this invocation",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ping", help="SELECT 1 connectivity check")
    sub.add_parser("status", help="version / user / key variables")
    sub.add_parser("databases", help="SHOW DATABASES")
    sub.add_parser("tables", help="SHOW TABLES in RDS_DATABASE")

    p_desc = sub.add_parser("describe", help="SHOW CREATE + DESCRIBE table")
    p_desc.add_argument("table")

    p_query = sub.add_parser("query", help="run read SQL (mutating blocked)")
    p_query.add_argument("sql")
    p_query.add_argument(
        "--allow-write",
        action="store_true",
        help="allow mutating SQL in query (prefer exec --yes)",
    )

    p_exec = sub.add_parser("exec", help="run write/DDL SQL (requires --yes)")
    p_exec.add_argument("sql")
    p_exec.add_argument("--yes", action="store_true")

    sub.add_parser("ensure-db", help="CREATE DATABASE IF NOT EXISTS RDS_DATABASE")

    p_dump = sub.add_parser("dump-schema", help="mysqldump --no-data")
    p_dump.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="write to file instead of stdout",
    )

    p_imp = sub.add_parser("import-sql", help="import a .sql file (requires --yes)")
    p_imp.add_argument("path", type=Path)
    p_imp.add_argument("--yes", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _load_env(args.env)
    if args.database is not None:
        os.environ["RDS_DATABASE"] = args.database
    cfg = _cfg()

    if args.command == "ping":
        return cmd_ping(cfg)
    if args.command == "status":
        return cmd_status(cfg)
    if args.command == "databases":
        return cmd_databases(cfg)
    if args.command == "tables":
        return cmd_tables(cfg)
    if args.command == "describe":
        return cmd_describe(cfg, args.table)
    if args.command == "query":
        return cmd_query(cfg, args.sql, allow_write=args.allow_write)
    if args.command == "exec":
        return cmd_exec(cfg, args.sql, yes=args.yes)
    if args.command == "ensure-db":
        return cmd_ensure_db(cfg)
    if args.command == "dump-schema":
        return cmd_dump_schema(cfg, args.output)
    if args.command == "import-sql":
        return cmd_import_sql(cfg, args.path, yes=args.yes)
    parser.error(f"unknown command {args.command}")
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
