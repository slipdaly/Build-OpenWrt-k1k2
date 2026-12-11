#!/bin/bash
set -euo pipefail

OPENWRT_DIR="${OPENWRT_DIR:-openwrt}"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

# Select only the basic system plus our explicit packages. Do not inherit
# LEDE's growing collection of applications intended for primary routers.
TARGET_FILE="${OPENWRT_DIR}/target/linux/ramips/mt7620/target.mk"
if ! grep -q '^FEATURES+=low_mem small_flash$' "$TARGET_FILE"; then
  printf '\nFEATURES+=low_mem small_flash\n' >> "$TARGET_FILE"
fi
if ! grep -q '^DEVICE_TYPE:=basic$' "$TARGET_FILE"; then
  printf '\nDEVICE_TYPE:=basic\n' >> "$TARGET_FILE"
fi
# scan.mk watches the target Makefile, not included subtarget target.mk files.
# Refresh its timestamp so an existing checkout also regenerates metadata.
if [ "$TARGET_FILE" -nt "${OPENWRT_DIR}/target/linux/ramips/Makefile" ]; then
  touch "${OPENWRT_DIR}/target/linux/ramips/Makefile"
fi

# Keep upstream LEDE initialization, without pulling in its legacy Lua UI.
# The current LuCI pages already have their own zh_Hans translations.
python3 - "${OPENWRT_DIR}/package/lean/default-settings/Makefile" <<'PY'
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
original = path.read_text()
updated = original.replace("+luci-compat", "")
updated = updated.replace("+@LUCI_LANG_zh-cn", "").replace("+@LUCI_LANG_en", "")
updated = "".join(line for line in updated.splitlines(keepends=True)
                  if "/usr/lib/lua/luci/i18n" not in line)
if updated != original:
    path.write_text(updated)
PY

# Original author's versioned OpenWrt packages, with pinned source hashes.
for package in rtp2httpd luci-app-rtp2httpd; do
  # feeds install -a may already have installed another version. Remove only
  # its generated symlink, so the explicit local package is authoritative.
  for link in "${OPENWRT_DIR}"/package/feeds/*/"${package}"; do
    if [ -L "$link" ]; then
      unlink "$link"
    fi
  done
  destination="${OPENWRT_DIR}/package/${package}"
  mkdir -p "$destination"
  cp -a "${SCRIPT_DIR}/packages/${package}/." "$destination/"
done
