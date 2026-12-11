#!/bin/bash
# Run from the OpenWrt tree. Shared failures still fail the job; an optional
# K2 v22.5 failure gets one build attempt with that target disabled.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
JOBS="${BUILD_JOBS:-2}"

build() {
  make -j"$1" V=s 2>&1 | tee -a build.log
}

if ! build "$JOBS"; then
  if [ "$JOBS" = 1 ] || ! build 1; then
    if ! grep -q '^CONFIG_TARGET_DEVICE_ramips_mt7620_DEVICE_phicomm_k2-v22.5=y$' .config; then
      exit 1
    fi
    echo 'Retrying K1/K2 v22.4 with optional K2 v22.5 target disabled.' | tee -a build.log
    cp .config config.all-devices
    sed -i 's/^CONFIG_TARGET_DEVICE_ramips_mt7620_DEVICE_phicomm_k2-v22.5=y$/# CONFIG_TARGET_DEVICE_ramips_mt7620_DEVICE_phicomm_k2-v22.5 is not set/' .config
    make defconfig 2>&1 | tee -a build.log
    python3 "$SCRIPT_DIR/check-config.py" .config
    build 1
  fi
fi
cp rtp2httpd.buildinfo bin/targets/ramips/mt7620/rtp2httpd.buildinfo
python3 "$SCRIPT_DIR/assemble-firmware.py" bin/targets/ramips/mt7620 artifactphicomm --config .config
./scripts/diffconfig.sh > resolved.config
