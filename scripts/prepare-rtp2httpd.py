"""Fetch upstream packaging from a verified release; keep no vendor copy here."""
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.request

repo = pathlib.Path(__file__).resolve().parent.parent
settings = json.loads((repo / "config/rtp2httpd.json").read_text())
version, digest = settings["version"], settings["sha256"]
if not re.fullmatch(r"\d+\.\d+\.\d+", version):
    sys.exit("Invalid rtp2httpd release version")
tree = pathlib.Path(sys.argv[1]).resolve()
archive = tree / "dl" / f"rtp2httpd-v{version}.tar.gz"
archive.parent.mkdir(parents=True, exist_ok=True)


def verified(path):
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest


if not verified(archive):
    url = f"https://codeload.github.com/stackia/rtp2httpd/tar.gz/v{version}"
    with tempfile.NamedTemporaryFile(dir=archive.parent, delete=False) as download:
        temporary = pathlib.Path(download.name)
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                shutil.copyfileobj(response, download)
            download.flush()
            if not verified(temporary):
                raise ValueError("rtp2httpd release SHA256 mismatch")
            os.replace(temporary, archive)
        finally:
            temporary.unlink(missing_ok=True)

with tempfile.TemporaryDirectory(dir=tree / "package") as directory:
    stage = pathlib.Path(directory)
    with tarfile.open(archive) as source:
        prefix = f"rtp2httpd-{version}/openwrt-support/"
        for member in source:
            if not member.name.startswith(prefix):
                continue
            relative = pathlib.PurePosixPath(member.name[len(prefix):])
            if ".." in relative.parts or relative.is_absolute() or not member.isfile():
                continue
            if not relative.parts or relative.parts[0] not in ("rtp2httpd", "luci-app-rtp2httpd"):
                continue
            if relative.name == "Makefile":
                continue
            if relative.name == "Makefile.versioned":
                relative = relative.with_name("Makefile")
            target = stage.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.extractfile(member) as content:
                target.write_bytes(content.read())

    for package in ("rtp2httpd", "luci-app-rtp2httpd"):
        path = stage / package / "Makefile"
        makefile = path.read_text()
        # Release tags can still carry the previous release's versioned recipe.
        makefile, count = re.subn(r"(?m)^RELEASE_VERSION:=.*$", f"RELEASE_VERSION:={version}", makefile)
        if count != 1:
            raise ValueError(f"Unexpected upstream version recipe: {package}")
        if package == "rtp2httpd":
            makefile, count = re.subn(r"(?m)^PKG_HASH:=.*$", f"PKG_HASH:={digest}", makefile)
            if count != 1 or "-DENABLE_AGGRESSIVE_OPT=ON" not in makefile:
                raise ValueError("Unexpected upstream program recipe")
            makefile = makefile.replace("-DENABLE_AGGRESSIVE_OPT=ON",
                "-DCMAKE_BUILD_TYPE=MinSizeRel \\\n\t-DENABLE_AGGRESSIVE_OPT=OFF \\\n\t-DCMAKE_EXE_LINKER_FLAGS=-Wl,--gc-sections")
        path.write_text(makefile)

    config = stage / "rtp2httpd/files/rtp2httpd.conf"
    content = config.read_text()
    for option, value in (("workers", 1), ("maxclients", 5), ("buffer_pool_max_size", 4096)):
        content, count = re.subn(rf"(?m)^\s*# option {option} '[^']*'", f"\toption {option} '{value}'", content)
        if count != 1:
            raise ValueError(f"Upstream default option changed: {option}")
    config.write_text(content)

    for required in ("rtp2httpd/files/rtp2httpd.init", "rtp2httpd/files/rtp2httpd.conf",
                     "luci-app-rtp2httpd/htdocs/luci-static/resources/view/rtp2httpd.js"):
        if not (stage / required).is_file():
            raise ValueError(f"Missing upstream package file: {required}")
    for package in ("rtp2httpd", "luci-app-rtp2httpd"):
        for link in (tree / "package/feeds").glob(f"*/{package}"):
            if link.is_symlink():
                link.unlink()
        destination = tree / "package" / package
        if destination.is_symlink():
            raise ValueError(f"Unexpected package symlink: {destination}")
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(stage / package, destination)
print(f"Prepared upstream rtp2httpd {version}; source SHA256 verified.")
