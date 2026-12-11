"""Validate each device independently and publish only matching, intact images."""
import argparse
import hashlib
import json
import pathlib
import shutil
import struct
import subprocess
import tempfile
import zlib

DEVICES = {"phicomm_psg1208": 7872 * 1024,
           "phicomm_k2-v22.4": 7872 * 1024,
           "phicomm_k2-v22.5": 7552 * 1024}


def assemble(source, destination, fwtool, config=None):
    source, destination = pathlib.Path(source), pathlib.Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError("Publish directory must differ from the build output")
    profiles = json.loads((source / "profiles.json").read_text())
    sums = {line.split()[-1].lstrip("*"): line.split()[0]
            for line in (source / "sha256sums").read_text().splitlines() if line.strip()}
    selections = set(pathlib.Path(config).read_text().splitlines()) if config else None
    report, accepted = {}, []
    for device, limit in DEVICES.items():
        try:
            if selections is not None and f"CONFIG_TARGET_DEVICE_ramips_mt7620_DEVICE_{device}=y" not in selections:
                raise ValueError("target disabled in resolved configuration")
            profile = profiles["profiles"].get(device, {})
            entries = [entry for entry in profile.get("images", [])
                       if entry.get("type") == "sysupgrade" and entry.get("filesystem") == "squashfs"]
            if len(entries) != 1:
                raise ValueError("missing or ambiguous profile image")
            entry = entries[0]
            name = entry["name"]
            if pathlib.Path(name).name != name or not name.endswith(f"{device}-squashfs-sysupgrade.bin"):
                raise ValueError("unexpected image filename")
            path = source / name
            data = path.read_bytes()
            if not 64 <= len(data) <= limit:
                raise ValueError(f"image size {len(data)} outside partition limit {limit}")
            digest = hashlib.sha256(data).hexdigest()
            if digest != sums.get(name) or digest != entry.get("sha256"):
                raise ValueError("SHA256 differs from checksum list or profiles.json")
            magic, hcrc, _, size, _, _, dcrc = struct.unpack(">7I", data[:28])
            header = bytearray(data[:64])
            header[4:8] = bytes(4)
            if (magic != 0x27051956 or size > len(data) - 64
                    or zlib.crc32(header) & 0xffffffff != hcrc
                    or zlib.crc32(data[64:64 + size]) & 0xffffffff != dcrc):
                raise ValueError("invalid uImage header or kernel CRC")
            with tempfile.TemporaryDirectory() as directory:
                metadata = pathlib.Path(directory) / "metadata.json"
                result = subprocess.run([str(fwtool), "-i", str(metadata), str(path)],
                                        capture_output=True, text=True)
                if result.returncode:
                    raise ValueError("fwtool rejected image metadata: " + result.stderr.strip())
                metadata = json.loads(metadata.read_text())
            version = metadata["version"]
            if (version.get("board") != device or version.get("target") != "ramips/mt7620"
                    or version.get("revision") != profiles.get("version_code")
                    or version.get("version") != profiles.get("version_number")
                    or not set(metadata.get("supported_devices", [])) & set(profile.get("supported_devices", []))):
                raise ValueError("image metadata does not match device/profile/build revision")
            accepted.append(path)
            report[device] = {"status": "published", "image": name, "bytes": len(data), "sha256": digest}
            print(f"PASS {device}: {len(data)} bytes; SHA256, uImage and fwtool metadata verified")
        except (ValueError, KeyError, OSError) as error:
            report[device] = {"status": "skipped", "reason": str(error)}
            print(f"SKIP {device}: {error}")

    destination.mkdir(parents=True, exist_ok=True)
    # Do not let files from an earlier local build masquerade as new releases.
    for device in DEVICES:
        for old in destination.glob(f"*{device}-squashfs-sysupgrade.bin"):
            old.unlink()
    (destination / "build-report.json").write_text(json.dumps(report, indent=2) + "\n")
    if not accepted:
        raise ValueError("No validated firmware images; nothing will be released")
    for path in accepted:
        shutil.copy2(path, destination / path.name)
    for pattern in ("*.manifest", "*.buildinfo"):
        for path in source.glob(pattern):
            if path.name in sums and hashlib.sha256(path.read_bytes()).hexdigest() != sums[path.name]:
                raise ValueError(f"Checksum mismatch: {path.name}")
            shutil.copy2(path, destination / path.name)
    profiles["profiles"] = {device: profile for device, profile in profiles["profiles"].items()
                            if report.get(device, {}).get("status") == "published"}
    (destination / "profiles.json").write_text(json.dumps(profiles, indent=2) + "\n")
    write_checksums(destination)
    return report


def write_checksums(directory):
    files = sorted(p for p in pathlib.Path(directory).iterdir() if p.is_file() and p.name != "sha256sums")
    (pathlib.Path(directory) / "sha256sums").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("destination", type=pathlib.Path)
    parser.add_argument("--fwtool", type=pathlib.Path, default=pathlib.Path("staging_dir/host/bin/fwtool"))
    parser.add_argument("--config", type=pathlib.Path)
    args = parser.parse_args()
    try:
        assemble(args.source, args.destination, args.fwtool, args.config)
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f"{error}\n")
