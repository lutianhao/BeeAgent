#!/usr/bin/env bash
# Install Hub reverse-proxy nginx vhost (8094 → 8100) with upload size raised.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/nginx/gangjin.conf"
DST="/etc/nginx/conf.d/gangjin.conf"

if [[ ! -f "$SRC" ]]; then
  echo "missing $SRC" >&2
  exit 1
fi

echo "Installing $SRC → $DST (needs sudo)"
sudo cp "$SRC" "$DST"
sudo nginx -t
sudo systemctl reload nginx
echo "OK: client_max_body_size=50m on :8094 → Hub :8100"
