#!/bin/bash
# Run inside an Ubuntu 22.04 container with /repo (read-only) and /work mounted.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends build-essential clang flex bison g++ \
  gawk gcc-multilib g++-multilib gettext git libncurses-dev libssl-dev \
  python3 python3-setuptools python3-pyelftools rsync swig unzip zlib1g-dev \
  file wget curl ca-certificates time xsltproc subversion patch pkg-config \
  libelf-dev device-tree-compiler zip
id builder >/dev/null 2>&1 || useradd -m -s /bin/bash builder
chown builder:builder /work
exec su -s /bin/bash builder -c 'bash /repo/scripts/build.sh'
