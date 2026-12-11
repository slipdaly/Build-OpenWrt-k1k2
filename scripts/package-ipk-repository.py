"""Bundle only this build's signed IPK indexes, packages and public key."""
import argparse
import gzip
import hashlib
import pathlib
import subprocess
import zipfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("bin", type=pathlib.Path)
parser.add_argument("destination", type=pathlib.Path)
parser.add_argument("--key", type=pathlib.Path, default=pathlib.Path("key-build.pub"))
parser.add_argument("--usign", type=pathlib.Path, default=pathlib.Path("staging_dir/host/bin/usign"))
args = parser.parse_args()
packages = sorted(args.bin.rglob("*.ipk"))
if not packages or not args.key.is_file():
    parser.exit(1, "No IPK packages or missing public signing key\n")
with zipfile.ZipFile(args.destination, "w", zipfile.ZIP_DEFLATED) as archive:
    for directory in sorted({p.parent for p in packages}):
        for name in ("Packages", "Packages.gz", "Packages.sig"):
            path = directory / name
            if not path.is_file():
                parser.exit(1, f"Missing signed package index: {path}\n")
            archive.write(path, path.relative_to(args.bin))
        result = subprocess.run([str(args.usign), "-V", "-p", str(args.key),
                                 "-m", str(directory / "Packages"), "-x", str(directory / "Packages.sig")],
                                capture_output=True, text=True)
        if result.returncode:
            parser.exit(1, f"Package index signature does not match this build: {directory}\n")
        with gzip.open(directory / "Packages.gz", "rb") as compressed:
            if compressed.read() != (directory / "Packages").read_bytes():
                parser.exit(1, f"Compressed package index differs: {directory}\n")
    for package in packages:
        archive.write(package, package.relative_to(args.bin))
    archive.write(args.key, "key-build.pub")
    archive.writestr("README.txt", "Use only with the firmware from this release.\n"
        "Unpack and serve this directory over HTTP, preserving directory paths.\n"
        "Add src/gz entries for packages/mipsel_24kc/{base,luci,packages} and\n"
        "targets/ramips/mt7620/packages to /etc/opkg/customfeeds.conf.\n"
        "The firmware already trusts this build's public key. Do not mix releases.\n")
files = sorted(p for p in args.destination.parent.iterdir() if p.is_file() and p.name != "sha256sums")
(args.destination.parent / "sha256sums").write_text("".join(
    f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files))
print(f"Packaged {len(packages)} same-build IPKs and signed indexes: {args.destination}")
