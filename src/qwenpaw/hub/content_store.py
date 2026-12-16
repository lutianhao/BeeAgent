# -*- coding: utf-8 -*-
"""RDS-backed filesystem content for Hub (sessions / workspace / org files).

Dual-write: keep local files for runtime speed; persist authoritative copies
in ``hub_fs_objects`` on MySQL so control-plane + content survive host loss.
"""

from __future__ import annotations

import hashlib
import logging
import mimetypes
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

logger = logging.getLogger(__name__)

KIND_SESSION = "session"
KIND_WORKSPACE = "workspace"
KIND_ORG_SKILL = "org_skill_bundle"
KIND_ORG_KB = "org_kb_file"

SKIP_DIR_NAMES = frozenset(
    {
        ".git",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        ".cache",
        ".npm",
        ".local",
        "site-packages",
        ".pytest_cache",
        "dist",
        "build",
        ".mypy_cache",
        ".tox",
        "Chromium",
        "chrome-profile",
    }
)

# Per-file cap for workspace sync (sessions/org always uploaded if under packet).
DEFAULT_MAX_WORKSPACE_FILE = int(
    os.environ.get("HUB_FS_MAX_WORKSPACE_BYTES", str(16 * 1024 * 1024))
)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def path_key(kind: str, scope_id: str, rel_path: str) -> str:
    raw = f"{kind}\0{scope_id}\0{rel_path}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def guess_content_type(name: str) -> str:
    ctype, _ = mimetypes.guess_type(name)
    return ctype or "application/octet-stream"


def infer_runtime_id(path: Path) -> str | None:
    parts = Path(path).resolve().parts
    for i, part in enumerate(parts):
        if part == "runtimes" and i + 1 < len(parts):
            return parts[i + 1]
    return None


def hub_root_from_env() -> Path:
    override = (os.environ.get("HUB_DATA_DIR") or "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / ".qwenpaw" / "hub").resolve()


def should_skip_dir(name: str) -> bool:
    return name in SKIP_DIR_NAMES


def content_store_enabled() -> bool:
    """Persist to RDS when Hub store is mysql (or HUB_FS_STORE=1)."""
    flag = (os.environ.get("HUB_FS_STORE") or "").strip().lower()
    if flag in ("0", "false", "no", "off"):
        return False
    if flag in ("1", "true", "yes", "on"):
        return True
    try:
        from .store_driver import is_mysql

        return is_mysql()
    except Exception:
        return False


class HubContentStore:
    """put/get/delete against hub_fs_objects via Hub DB connection."""

    def __init__(self, database_path: Path | None = None) -> None:
        self.database_path = database_path or (hub_root_from_env() / "control.db")

    def _connect(self) -> Any:
        from .database import connect_hub_database

        return connect_hub_database(self.database_path)

    def ensure_schema(self) -> None:
        ddl = (
            Path(__file__).resolve().parents[4]
            / "local"
            / "scripts"
            / "sql"
            / "beeagent_hub_content_mysql.sql"
        )
        # Also try relative to beeagent root via env
        candidates = [
            ddl,
            Path("/opt/beeagent/local/scripts/sql/beeagent_hub_content_mysql.sql"),
            Path(os.environ.get("BEEAGENT_ROOT", ""))
            / "local"
            / "scripts"
            / "sql"
            / "beeagent_hub_content_mysql.sql",
        ]
        sql_text = ""
        for path in candidates:
            if path.is_file():
                sql_text = path.read_text(encoding="utf-8")
                break
        if not sql_text:
            # Inline minimal DDL
            sql_text = """
CREATE TABLE IF NOT EXISTS hub_fs_objects (
  path_key CHAR(64) NOT NULL,
  kind VARCHAR(32) NOT NULL,
  scope_id VARCHAR(191) NOT NULL DEFAULT '',
  rel_path VARCHAR(1024) NOT NULL,
  content_sha256 CHAR(64) NOT NULL,
  size_bytes BIGINT NOT NULL,
  content_type VARCHAR(128) NOT NULL DEFAULT 'application/octet-stream',
  content LONGBLOB NOT NULL,
  mtime_utc VARCHAR(64) NOT NULL DEFAULT '',
  updated_at VARCHAR(64) NOT NULL,
  PRIMARY KEY (path_key),
  KEY idx_hub_fs_kind_scope (kind, scope_id),
  KEY idx_hub_fs_sha (content_sha256)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci ROW_FORMAT=DYNAMIC;
"""
        # DDL must bypass sqlite-compat rewrite (which no-ops CREATE).
        from .store_driver import mysql_settings

        import pymysql

        cfg = mysql_settings()
        raw = pymysql.connect(
            host=cfg["host"],
            port=cfg["port"],
            user=cfg["user"],
            password=cfg["password"],
            database=cfg["database"],
            charset=cfg["charset"],
            connect_timeout=cfg["connect_timeout"],
            autocommit=True,
        )
        try:
            cur = raw.cursor()
            buf: list[str] = []
            for line in sql_text.splitlines():
                if line.strip().startswith("--"):
                    continue
                buf.append(line)
                if line.strip().endswith(";"):
                    stmt = "\n".join(buf).strip().rstrip(";").strip()
                    buf = []
                    if stmt and not stmt.upper().startswith("SET "):
                        cur.execute(stmt)
            if buf:
                stmt = "\n".join(buf).strip().rstrip(";").strip()
                if stmt and not stmt.upper().startswith("SET "):
                    cur.execute(stmt)
            cur.close()
        finally:
            raw.close()

    def put(
        self,
        *,
        kind: str,
        scope_id: str,
        rel_path: str,
        data: bytes,
        content_type: str | None = None,
        mtime_utc: str = "",
    ) -> dict[str, Any]:
        rel = rel_path.replace("\\", "/").lstrip("/")
        key = path_key(kind, scope_id or "", rel)
        digest = sha256_bytes(data)
        now = utc_now()
        ctype = content_type or guess_content_type(rel)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO hub_fs_objects("
                "path_key, kind, scope_id, rel_path, content_sha256, size_bytes, "
                "content_type, content, mtime_utc, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(path_key) DO UPDATE SET "
                "content_sha256 = excluded.content_sha256, "
                "size_bytes = excluded.size_bytes, "
                "content_type = excluded.content_type, "
                "content = excluded.content, "
                "mtime_utc = excluded.mtime_utc, "
                "updated_at = excluded.updated_at",
                (
                    key,
                    kind,
                    scope_id or "",
                    rel,
                    digest,
                    len(data),
                    ctype,
                    data,
                    mtime_utc or now,
                    now,
                ),
            )
        return {
            "path_key": key,
            "kind": kind,
            "scope_id": scope_id or "",
            "rel_path": rel,
            "content_sha256": digest,
            "size_bytes": len(data),
        }

    def get(
        self,
        *,
        kind: str,
        scope_id: str,
        rel_path: str,
    ) -> bytes | None:
        rel = rel_path.replace("\\", "/").lstrip("/")
        key = path_key(kind, scope_id or "", rel)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT content FROM hub_fs_objects WHERE path_key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return None
        data = row["content"]
        if isinstance(data, memoryview):
            return data.tobytes()
        if isinstance(data, bytearray):
            return bytes(data)
        return data if isinstance(data, (bytes, type(None))) else bytes(data)

    def delete(self, *, kind: str, scope_id: str, rel_path: str) -> None:
        key = path_key(kind, scope_id or "", rel_path.replace("\\", "/").lstrip("/"))
        with self._connect() as conn:
            conn.execute("DELETE FROM hub_fs_objects WHERE path_key = ?", (key,))

    def materialize(
        self,
        *,
        kind: str,
        scope_id: str,
        rel_path: str,
        dest: Path,
    ) -> bool:
        data = self.get(kind=kind, scope_id=scope_id, rel_path=rel_path)
        if data is None:
            return False
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return True

    def put_file(
        self,
        *,
        kind: str,
        scope_id: str,
        rel_path: str,
        path: Path,
    ) -> dict[str, Any] | None:
        if not path.is_file():
            return None
        data = path.read_bytes()
        mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        return self.put(
            kind=kind,
            scope_id=scope_id,
            rel_path=rel_path,
            data=data,
            content_type=guess_content_type(path.name),
            mtime_utc=mtime,
        )

    def put_quiet(self, **kwargs: Any) -> None:
        """Best-effort put; never break Hub request path."""
        if not content_store_enabled():
            return
        try:
            self.put(**kwargs)
        except Exception as exc:
            logger.warning("hub content put failed: %s", exc)


def iter_files(root: Path, *, skip_dirs: Iterable[str] = SKIP_DIR_NAMES) -> Iterable[Path]:
    skip = set(skip_dirs)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip]
        for name in filenames:
            yield Path(dirpath) / name


def default_store(database_path: Path | None = None) -> HubContentStore:
    return HubContentStore(database_path)
