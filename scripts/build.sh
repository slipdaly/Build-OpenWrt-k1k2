#!/bin/bash
set -euo pipefail
cd /work
echo running > /work/build.exit
trap 'echo "$?" > /work/build.exit' EXIT
exec > >(tee -a /work/build.log) 2>&1
if [ ! -d openwrt ]; then
  git -c http.lowSpeedTime=120 -c http.lowSpeedLimit=1024 clone --depth 1 https://github.com/coolsnowwolf/lede.git openwrt
fi
cd openwrt
bash /repo/scripts/prepare-feeds.sh .
if [ ! -d feeds/packages/.git ] || [ ! -d feeds/luci/.git ] || [ "${UPDATE_FEEDS:-0}" = 1 ]; then
  ./scripts/feeds update -a
else
  ./scripts/feeds update -i
fi
./scripts/feeds install -a
OPENWRT_DIR=/work/openwrt bash /repo/customize.sh
cp /repo/phicomm_k1k2.config .config
make defconfig
python3 /repo/scripts/check-config.py .config
./scripts/diffconfig.sh > /work/resolved.config
if [ -d /work/downloads ]; then
  mkdir -p dl
  cp -an /work/downloads/. dl/
fi
make download -j2
bash /repo/scripts/build-firmware.sh
FWTOOL="$PWD/staging_dir/host/bin/fwtool" USIGN="$PWD/staging_dir/host/bin/usign" \
  python3 -m unittest discover -s /repo/tests -v
python3 /repo/scripts/package-ipk-repository.py bin artifactphicomm/ipk-repository.zip
mkdir -p /work/firmware
cp -a artifactphicomm/. /work/firmware/
