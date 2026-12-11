# -*- coding: utf-8 -*-
"""Hub runtime feature flags (env-gated rollbacks / gradual cutovers)."""

from __future__ import annotations

import os


def _env_bool(name: str, default: bool = True) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    if not raw:
        return default
    if raw in {"0", "false", "no", "off", "n"}:
        return False
    if raw in {"1", "true", "yes", "on", "y"}:
        return True
    return default


def org_scoped_admin_enabled() -> bool:
    """When True (default), manage/RBAC require org membership / org-admin.

    Set ``HUB_ORG_SCOPED_ADMIN=0`` to fall back to pre-migration behaviour:
    global ``org_skill:manage`` without org intersection checks.
    """
    return _env_bool("HUB_ORG_SCOPED_ADMIN", default=True)
