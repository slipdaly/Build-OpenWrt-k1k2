#!/bin/bash
set -euo pipefail
cd "${1:-openwrt}"
# All selected packages live in LEDE itself, packages or LuCI. Do not fetch
# unrelated proxy/routing/telephony application feeds for this small image.
source_file=feeds.conf.default
if [ -f feeds.conf ]; then
  source_file=feeds.conf
fi
awk '!/^src-/ || $2 == "packages" || $2 == "luci"' "$source_file" > feeds.conf.tmp
mv feeds.conf.tmp feeds.conf
