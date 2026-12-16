# -*- coding: utf-8 -*-
"""SQLite-shaped DB-API wrapper over pymysql for Hub live RDS.

Translates common Hub SQL dialect bits so existing store code can talk to
MySQL with minimal call-site changes. Not a general SQLite emulator.
"""

from __future__ import annotations

import re
from types import TracebackType
from typing import Any, Iterable, Iterator, Literal, Sequence

from .store_driver import mysql_settings

_QMARK = re.compile(r"\?")
_INSERT_OR_IGNORE = re.compile(r"\bINSERT\s+OR\s+IGNORE\b", re.I)
_INSERT_OR_REPLACE = re.compile(r"\bINSERT\s+OR\s+REPLACE\b", re.I)
_ON_CONFLICT = re.compile(
    r"\bON\s+CONFLICT\s*\(([^)]+)\)\s*DO\s+UPDATE\s+SET\s+",
    re.I,
)
_EXCLUDED = re.compile(r"\bexcluded\.([A-Za-z_][A-Za-z0-9_]*)\b", re.I)
_BEGIN_IMMEDIATE = re.compile(r"^\s*BEGIN\s+IMMEDIATE\s*$", re.I)
_PRAGMA = re.compile(r"^\s*PRAGMA\s+", re.I)
_PRAGMA_TABLE_INFO = re.compile(
    r"^\s*PRAGMA\s+table_info\s*\(\s*([A-Za-z0-9_]+)\s*\)\s*$",
    re.I,
)
_FTS_TOUCH = re.compile(r"\bhub_org_kb_fts\b", re.I)


class _MysqlRow(dict):
    """dict that also supports sqlite3.Row-style index / key access."""

    __slots__ = ("_keys",)

    def __init__(self, keys: Sequence[str], values: Sequence[Any]) -> None:
        super().__init__(zip(keys, values))
        object.__setattr__(self, "_keys", list(keys))

    def keys(self) -> list[str]:  # type: ignore[override]
        return list(self._keys)

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


class _MysqlCursor:
    def __init__(self, connection: "HubMysqlConnection", raw: Any) -> None:
        self._connection = connection
        self._raw = raw
        self.lastrowid = getattr(raw, "lastrowid", None)
        self.rowcount = getattr(raw, "rowcount", -1)
        self.description = getattr(raw, "description", None)

    def _keys(self) -> list[str]:
        if not self.description:
            return []
        return [str(col[0]) for col in self.description]

    def fetchone(self) -> _MysqlRow | None:
        row = self._raw.fetchone()
        if row is None:
            return None
        keys = self._keys()
        if isinstance(row, dict):
            return _MysqlRow(list(row.keys()), list(row.values()))
        return _MysqlRow(keys, row)

    def fetchall(self) -> list[_MysqlRow]:
        rows = self._raw.fetchall()
        keys = self._keys()
        out: list[_MysqlRow] = []
        for row in rows:
            if isinstance(row, dict):
                out.append(_MysqlRow(list(row.keys()), list(row.values())))
            else:
                out.append(_MysqlRow(keys, row))
        return out

    def fetchmany(self, size: int | None = None) -> list[_MysqlRow]:
        rows = self._raw.fetchmany(size) if size is not None else self._raw.fetchmany()
        keys = self._keys()
        return [_MysqlRow(keys, row if not isinstance(row, dict) else list(row.values())) for row in rows]

    def close(self) -> None:
        self._raw.close()

    def __iter__(self) -> Iterator[_MysqlRow]:
        while True:
            row = self.fetchone()
            if row is None:
                break
            yield row


def rewrite_sql(sql: str) -> str | None:
    """Return rewritten MySQL SQL, or None to no-op the statement."""
    stripped = sql.strip()
    if not stripped:
        return None
    if _BEGIN_IMMEDIATE.match(stripped):
        return "START TRANSACTION"
    if _PRAGMA.match(stripped):
        # table_info handled specially in execute()
        return sql
    # Schema DDL is applied by rds_migrate; ignore SQLite-style CREATE/DROP.
    upper = stripped.upper()
    if upper.startswith("CREATE") or upper.startswith("DROP"):
        return None
    if _FTS_TOUCH.search(stripped) and (
        stripped.upper().startswith("INSERT")
        or stripped.upper().startswith("DELETE")
        or " MATCH " in stripped.upper()
        or "bm25(" in stripped.lower()
    ):
        # FTS5 virtual table not on RDS; callers fall back to LIKE / skip.
        return None

    out = stripped
    out = _INSERT_OR_IGNORE.sub("INSERT IGNORE", out)
    out = _INSERT_OR_REPLACE.sub("REPLACE", out)

    def _conflict_sub(match: re.Match[str]) -> str:
        return "ON DUPLICATE KEY UPDATE "

    out = _ON_CONFLICT.sub(_conflict_sub, out)
    out = _EXCLUDED.sub(r"VALUES(\1)", out)
    # SQLite json_type(doc, path) → MySQL JSON_TYPE(JSON_EXTRACT(doc, path))
    out = re.sub(
        r"\bjson_type\s*\(\s*([^,]+?)\s*,\s*('[^']*'|\"[^\"]*\")\s*\)",
        r"JSON_TYPE(JSON_EXTRACT(\1, \2))",
        out,
        flags=re.I,
    )
    # SQLite datetime('now') → MySQL UTC_TIMESTAMP()
    out = re.sub(
        r"\bdatetime\s*\(\s*'now'\s*\)",
        "UTC_TIMESTAMP()",
        out,
        flags=re.I,
    )
    # SQLite COLLATE NOCASE — tables already use utf8mb4_unicode_ci
    out = re.sub(r"\bCOLLATE\s+NOCASE\b", "", out, flags=re.I)
    # MySQL reserved word: Hub uses column name `key` widely.
    out = re.sub(r"\bhub_schema\s*\(\s*key\s*,", "hub_schema(`key`,", out, flags=re.I)
    out = re.sub(r"\bhub_settings\s*\(\s*key\s*,", "hub_settings(`key`,", out, flags=re.I)
    out = re.sub(r"\bhub_rds_meta\s*\(\s*key\s*,", "hub_rds_meta(`key`,", out, flags=re.I)
    out = re.sub(r"\bWHERE\s+key\s*=", "WHERE `key` =", out, flags=re.I)
    out = re.sub(r"\bAND\s+key\s*=", "AND `key` =", out, flags=re.I)
    # Placeholders last (avoid touching rewritten fragments oddly).
    out = _QMARK.sub("%s", out)
    return out


class HubMysqlConnection:
    """Context-managed connection mimicking sqlite3.Connection enough for Hub."""

    hub_driver = "mysql"

    def __init__(self) -> None:
        try:
            import pymysql
            from pymysql.cursors import Cursor
        except ImportError as exc:
            raise RuntimeError(
                "pymysql required for store.driver=mysql "
                "(conda activate qwenpaw && pip install pymysql)"
            ) from exc
        cfg = mysql_settings()
        self._conn = pymysql.connect(
            host=cfg["host"],
            port=cfg["port"],
            user=cfg["user"],
            password=cfg["password"],
            database=cfg["database"],
            charset=cfg["charset"],
            connect_timeout=cfg["connect_timeout"],
            autocommit=False,
            cursorclass=Cursor,
        )
        self.row_factory = None  # accepted for API parity
        self._closed = False

    def execute(
        self,
        sql: str,
        parameters: Sequence[Any] | dict[str, Any] | None = None,
    ) -> _MysqlCursor:
        stripped = sql.strip()
        m = _PRAGMA_TABLE_INFO.match(stripped)
        if m:
            table = m.group(1)
            info_sql = (
                "SELECT ORDINAL_POSITION-1 AS cid, COLUMN_NAME AS name, "
                "COLUMN_TYPE AS type, IF(IS_NULLABLE='NO',1,0) AS notnull, "
                "COLUMN_DEFAULT AS dflt_value, "
                "IF(COLUMN_KEY='PRI',1,0) AS pk "
                "FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                "ORDER BY ORDINAL_POSITION"
            )
            cur = self._conn.cursor()
            cur.execute(info_sql, (table,))
            return _MysqlCursor(self, cur)
        if _PRAGMA.match(stripped):
            cur = self._conn.cursor()
            cur.execute("SELECT 1 WHERE 0")
            return _MysqlCursor(self, cur)

        rewritten = rewrite_sql(sql)
        cur = self._conn.cursor()
        if rewritten is None:
            cur.execute("SELECT 1 WHERE 0")
            return _MysqlCursor(self, cur)
        params: Sequence[Any] | dict[str, Any] = parameters if parameters is not None else ()
        cur.execute(rewritten, params)
        return _MysqlCursor(self, cur)

    def executemany(
        self,
        sql: str,
        seq_of_parameters: Iterable[Sequence[Any]],
    ) -> _MysqlCursor:
        rewritten = rewrite_sql(sql)
        cur = self._conn.cursor()
        if rewritten is None:
            cur.execute("SELECT 1 WHERE 0")
            return _MysqlCursor(self, cur)
        cur.executemany(rewritten, list(seq_of_parameters))
        return _MysqlCursor(self, cur)

    def executescript(self, script: str) -> None:
        # Hub ensure_* schemas are SQLite DDL; on RDS schema comes from migrate.
        # Ignore CREATE/index scripts; still allow simple DML seeds if present.
        for chunk in script.split(";"):
            stmt = chunk.strip()
            if not stmt or stmt.startswith("--"):
                continue
            upper = stmt.upper()
            if upper.startswith("CREATE") or upper.startswith("DROP"):
                continue
            if upper.startswith("PRAGMA"):
                continue
            try:
                self.execute(stmt)
            except Exception:
                # Seed / dialect mismatches should not block Hub boot.
                continue

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        if not self._closed:
            self._conn.close()
            self._closed = True

    def __enter__(self) -> "HubMysqlConnection":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> Literal[False]:
        try:
            if exc_type is None:
                self.commit()
            else:
                self.rollback()
        finally:
            self.close()
        return False
