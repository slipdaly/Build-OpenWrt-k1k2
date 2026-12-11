"""Require every supported image, and preserve manifests beside the firmware."""
import pathlib
import shutil
import sys

source, destination = map(pathlib.Path, sys.argv[1:])
devices = {"phicomm_psg1208": 7872 * 1024,
           "phicomm_k2-v22.4": 7872 * 1024,
           "phicomm_k2-v22.5": 7552 * 1024}
images = []
for device, limit in devices.items():
    matches = list(source.glob(f"*{device}-squashfs-sysupgrade.bin"))
    if len(matches) != 1:
        sys.exit(f"Missing or ambiguous image for {device}; check build.log for size errors")
    image = matches[0]
    if not image.is_file() or image.stat().st_size == 0:
        sys.exit(f"Empty image: {image}")
    # OpenWrt's check-size runs before metadata is appended. The image build
    # remains authoritative; report the complete file size here.
    print(f"{image.name}: {image.stat().st_size} bytes (partition {limit} bytes)")
    images.append(image)
destination.mkdir(parents=True, exist_ok=True)
for image in images:
    shutil.copy2(image, destination / image.name)
for pattern in ["*.manifest", "*.buildinfo", "profiles.json", "sha256sums"]:
    for extra in source.glob(pattern):
        shutil.copy2(extra, destination / extra.name)
