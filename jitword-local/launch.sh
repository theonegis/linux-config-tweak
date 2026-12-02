#!/usr/bin/env bash
set -euo pipefail

url=http://127.0.0.1:1234/
systemctl --user start jitword-local.service
for browser in google-chrome-stable google-chrome chromium chromium-browser microsoft-edge-stable; do
  if command -v "$browser" >/dev/null 2>&1; then
    exec "$browser" --class=jitword-local --app="$url"
  fi
done
exec xdg-open "$url"
