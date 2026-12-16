# -*- coding: utf-8 -*-
"""Hub control-plane store driver (sqlite | mysql).

Live traffic prefers RDS MySQL when ``store.driver: mysql`` (hub.yaml) or
``QWENPAW_HUB_STORE=mysql``. Credentials come from ``local/secrets/rds.env``
(or process env ``RDS_*``), never from YAML passwords.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

StoreDriver = Literal["sqlite", "mysql"]

_DRIVER_OVERRIDE: StoreDriver | None = None


def set_store_driver(driver: StoreDriver | None) -> None:
    """Test/startup override; clears resolve cache."""
    global _DRIVER_OVERRIDE
    _DRIVER_OVERRIDE = driver
    resolve_store_driver.cache_clear()


def _peek_hub_yaml_driver(path: Path | None) -> StoreDriver | None:
    if path is None or not path.is_file():
        return None
    try:
        import yaml
    except ImportError:
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError:
        return None
    store = data.get("store") if isinstance(data, dict) else None
    if not isinstance(store, dict):
        return None
    driver = str(store.get("driver") or "").strip().lower()
    if driver in ("sqlite", "mysql"):
        return driver  # type: ignore[return-value]
    return None


@lru_cache(maxsize=1)
def resolve_store_driver() -> StoreDriver:
    """Resolve active driver: override → env → hub.yaml → sqlite."""
    if _DRIVER_OVERRIDE in ("sqlite", "mysql"):
        return _DRIVER_OVERRIDE
    env = (os.environ.get("QWENPAW_HUB_STORE") or "").strip().lower()
    if env in ("sqlite", "mysql"):
        return env  # type: ignore[return-value]
    for candidate in (
        os.environ.get("HUB_CONFIG"),
        os.environ.get("QWENPAW_HUB_CONFIG"),
    ):
        peeked = _peek_hub_yaml_driver(Path(candidate)) if candidate else None
        if peeked:
            return peeked
    # Common deploy paths
    here = Path(__file__).resolve()
    for rel in (
        Path.cwd() / "hub.yaml",
        here.parents[3] / "hub.yaml",  # .../QwenPaw/hub.yaml when installed editable
        Path("/opt/beeagent/QwenPaw/hub.yaml"),
    ):
        peeked = _peek_hub_yaml_driver(rel)
        if peeked:
            return peeked
    return "sqlite"


def is_mysql() -> bool:
    return resolve_store_driver() == "mysql"


def load_rds_env_file() -> None:
    """Load local/secrets/rds.env into os.environ if present (setdefault)."""
    candidates = [
        Path(os.environ["BEEAGENT_ROOT"]) / "local" / "secrets" / "rds.env"
        if os.environ.get("BEEAGENT_ROOT")
        else None,
        Path("/opt/beeagent/local/secrets/rds.env"),
        Path.home() / "beeagent" / "local" / "secrets" / "rds.env",
    ]
    for path in candidates:
        if path is None or not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(
                key.strip(),
                value.strip().strip('"').strip("'"),
            )
        break


def mysql_settings() -> dict[str, Any]:
    """Connection kwargs for pymysql from RDS_* env."""
    load_rds_env_file()
    host = (os.environ.get("RDS_HOST") or "").strip()
    user = (os.environ.get("RDS_USER") or "").strip()
    password = os.environ.get("RDS_PASSWORD", "")
    port = int((os.environ.get("RDS_PORT") or "3306").strip() or "3306")
    database = (os.environ.get("RDS_DATABASE") or "beeagent_hub").strip()
    charset = (os.environ.get("RDS_CHARSET") or "utf8mb4").strip() or "utf8mb4"
    timeout = int((os.environ.get("RDS_CONNECT_TIMEOUT") or "10").strip() or "10")
    if not host or not user:
        raise RuntimeError(
            "MySQL store requires RDS_HOST and RDS_USER "
            "(see local/secrets/rds.env)"
        )
    if password == "":
        raise RuntimeError("RDS_PASSWORD is empty in environment / rds.env")
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "database": database,
        "charset": charset,
        "connect_timeout": timeout,
    }
