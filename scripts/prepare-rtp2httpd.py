"""Build the latest upstream stable release and record its exact source hash."""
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


def resolve_release(settings):
    repository = settings["repository"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Invalid upstream repository")
    channel = settings.get("release", "latest")
    if channel != "latest":
        raise ValueError("Only the latest stable release channel is supported")
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repository}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "K1K2-firmware-builder"})
    with urllib.request.urlopen(request, timeout=60) as response:
        release = json.load(response)
    tag = release.get("tag_name", "")
    match = re.fullmatch(r"v?(\d+\.\d+\.\d+)", tag)
    if not match or release.get("draft") or release.get("prerelease"):
        raise ValueError(f"Unexpected upstream stable release: {tag}")
    return repository, match[1], tag, release


def prepare(tree, settings):
    repository, version, tag, release = resolve_release(settings)
    tree = pathlib.Path(tree).resolve()
    archive = tree / "dl" / f"rtp2httpd-v{version}.tar.gz"
    archive.parent.mkdir(parents=True, exist_ok=True)
    (tree / "package").mkdir(parents=True, exist_ok=True)
    url = f"https://codeload.github.com/{repository}/tar.gz/{tag}"
    # Resolve latest once, then use this exact downloaded archive for both
    # packaging and compilation. Its hash is the build's source lock, not an
    # independently published authenticity signature.
    with tempfile.NamedTemporaryFile(dir=archive.parent, delete=False) as download:
        temporary = pathlib.Path(download.name)
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                shutil.copyfileobj(response, download)
            download.flush()
            digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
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
                makefile, count = re.subn(r"(?m)^PKG_SOURCE_URL:=.*$", f"PKG_SOURCE_URL:={url}?", makefile)
                if count != 1:
                    raise ValueError("Unexpected upstream source URL recipe")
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
    provenance = {"repository": repository, "version": version, "tag": tag,
                  "release_id": release.get("id"), "published_at": release.get("published_at"),
                  "source_url": url, "sha256": digest}
    (tree / "rtp2httpd.buildinfo").write_text(json.dumps(provenance, indent=2) + "\n")
    print(f"Prepared latest stable rtp2httpd {version}; source SHA256: {digest}")
    return provenance


if __name__ == "__main__":
    repo = pathlib.Path(__file__).resolve().parent.parent
    settings = json.loads((repo / "config/rtp2httpd.json").read_text())
    prepare(sys.argv[1], settings)
