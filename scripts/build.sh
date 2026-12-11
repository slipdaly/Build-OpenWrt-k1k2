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
OPENWRT_DIR=/work/openwrt bash /repo/customize.sh
bash /repo/scripts/prepare-feeds.sh .
if [ ! -d feeds/packages/.git ] || [ ! -d feeds/luci/.git ] || [ "${UPDATE_FEEDS:-0}" = 1 ]; then
  ./scripts/feeds update -a
else
  ./scripts/feeds update -i
fi
./scripts/feeds install -a
cp /repo/phicomm_k1k2.config .config
make defconfig
python3 /repo/scripts/check-config.py .config
./scripts/diffconfig.sh > /work/resolved.config
if [ -d /work/downloads ]; then
  mkdir -p dl
  cp -an /work/downloads/. dl/
fi
make download -j2
make -j"${BUILD_JOBS:-2}" V=s || make -j1 V=s
python3 /repo/scripts/check-images.py bin/targets/ramips/mt7620 /work/firmware
