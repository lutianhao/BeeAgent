#!/usr/bin/env python3
"""Probe Aliyun OSS credentials from local/secrets/oss.env (no upload of secrets)."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _load_env(path: Path) -> None:
    if not path.is_file():
        raise SystemExit(f"missing {path}; copy oss.env.example → oss.env and fill AK")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    _load_env(root / "secrets" / "oss.env")
    endpoint = os.environ.get("OSS_ENDPOINT", "").rstrip("/")
    bucket = os.environ.get("OSS_BUCKET", "")
    ak = os.environ.get("OSS_ACCESS_KEY_ID", "")
    sk = os.environ.get("OSS_ACCESS_KEY_SECRET", "")
    prefix = os.environ.get("OSS_PREFIX", "beeagent/").rstrip("/") + "/"
    if not all([endpoint, bucket, ak, sk]):
        raise SystemExit("OSS_ENDPOINT/BUCKET/ACCESS_KEY_ID/SECRET required in oss.env")

    try:
        import oss2  # type: ignore
    except ImportError:
        raise SystemExit("pip install oss2  (in qwenpaw env) then retry") from None

    auth = oss2.Auth(ak, sk)
    host = endpoint.replace("https://", "").replace("http://", "")
    bucket_client = oss2.Bucket(auth, host, bucket)
    key = f"{prefix}probes/connectivity.txt"
    body = b"beeagent oss probe ok\n"
    bucket_client.put_object(key, body)
    result = bucket_client.get_object(key)
    data = result.read()
    bucket_client.delete_object(key)
    if data != body:
        raise SystemExit("round-trip mismatch")
    print(f"OK bucket={bucket} endpoint={host} wrote/read/deleted {key}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
