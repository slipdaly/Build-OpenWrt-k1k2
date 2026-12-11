"""Exercise release validation and optional-device fallback without compilation."""
import hashlib
import gzip
import importlib.util
import io
import json
import os
import pathlib
import shutil
import struct
import subprocess
import tempfile
import tarfile
import unittest
from unittest import mock
import zlib

REPO = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("assembly", REPO / "scripts/assemble-firmware.py")
assembly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembly)


class Images(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = pathlib.Path(self.temporary.name)
        self.source, self.output = self.root / "source", self.root / "output"
        self.source.mkdir()
        self.fwtool = os.environ.get("FWTOOL", shutil.which("fwtool"))
        if not self.fwtool:
            self.skipTest("Set FWTOOL to an existing OpenWrt host fwtool")
        self.profiles = {"target": "ramips/mt7620", "version_code": "r-test", "version_number": "test", "profiles": {}}
        for device in assembly.DEVICES:
            self.image(device)
        self.index()

    def image(self, device, board=None):
        data = b"kernel fixture" * 8
        values = (0x27051956, 0, 0, len(data), 0, 0, zlib.crc32(data), 5, 5, 2, 3, b"test")
        header = bytearray(struct.pack(">7I4B32s", *values))
        struct.pack_into(">I", header, 4, zlib.crc32(header))
        name = f"openwrt-ramips-mt7620-{device}-squashfs-sysupgrade.bin"
        path = self.source / name
        path.write_bytes(header + data + b"rootfs fixture")
        metadata = self.root / "metadata.json"
        metadata.write_text(json.dumps({"metadata_version": "1.1", "supported_devices": [device],
            "version": {"board": board or device, "target": "ramips/mt7620", "version": "test", "revision": "r-test"}}))
        subprocess.run([self.fwtool, "-I", str(metadata), str(path)], check=True)
        self.profiles["profiles"][device] = {"supported_devices": [device], "images": [{
            "name": name, "type": "sysupgrade", "filesystem": "squashfs", "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}]}
        return path

    def index(self):
        (self.source / "profiles.json").write_text(json.dumps(self.profiles))
        (self.source / "openwrt.manifest").write_text("kernel - test\n")
        assembly.write_checksums(self.source)

    def assemble(self):
        return assembly.assemble(self.source, self.output, self.fwtool)

    def test_valid_images_and_skip_missing_optional(self):
        self.assemble()
        optional = "phicomm_k2-v22.5"
        (self.source / self.profiles["profiles"][optional]["images"][0]["name"]).unlink()
        report = self.assemble()
        self.assertEqual(report[optional]["status"], "skipped")
        self.assertEqual(len(list(self.output.glob("*.bin"))), 2)
        self.assertNotIn(optional, json.loads((self.output / "profiles.json").read_text())["profiles"])

    def test_wrong_board_rejected_even_with_matching_checksums(self):
        self.image("phicomm_k2-v22.5", board="phicomm_k2-v22.4")
        self.index()
        report = self.assemble()
        self.assertEqual(report["phicomm_k2-v22.5"]["status"], "skipped")
        self.assertIn("metadata", report["phicomm_k2-v22.5"]["reason"])

    def test_kernel_corruption_rejected_even_with_matching_checksums(self):
        device = "phicomm_k2-v22.5"
        entry = self.profiles["profiles"][device]["images"][0]
        path = self.source / entry["name"]
        data = bytearray(path.read_bytes())
        data[70] ^= 1
        path.write_bytes(data)
        entry["sha256"] = hashlib.sha256(data).hexdigest()
        self.index()
        self.assertIn("CRC", self.assemble()[device]["reason"])

    def test_tampered_or_all_missing_images_fail(self):
        for path in self.source.glob("*.bin"):
            path.write_bytes(b"not firmware" * 20)
        with self.assertRaisesRegex(ValueError, "No validated"):
            self.assemble()
        self.assertEqual(list(self.output.glob("*.bin")), [])

    def test_oversized_optional_skipped(self):
        device = "phicomm_k2-v22.5"
        entry = self.profiles["profiles"][device]["images"][0]
        path = self.source / entry["name"]
        with path.open("ab") as stream:
            stream.truncate(assembly.DEVICES[device] + 1)
        self.assertIn("partition", self.assemble()[device]["reason"])


class BuildFallback(unittest.TestCase):
    def run_build(self, common_failure=False):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "scripts").mkdir()
            (root / "bin/targets/ramips/mt7620").mkdir(parents=True)
            (root / "rtp2httpd.buildinfo").write_text('{"version": "test"}\n')
            shutil.copy2(REPO / "scripts/build-firmware.sh", root / "scripts/build-firmware.sh")
            (root / ".config").write_text("CONFIG_TARGET_DEVICE_ramips_mt7620_DEVICE_phicomm_k2-v22.5=y\n")
            for name in ("check-config.py", "assemble-firmware.py"):
                (root / "scripts" / name).write_text("print('fixture validation')\n")
            (root / "scripts/diffconfig.sh").write_text("#!/bin/sh\ncat .config\n")
            (root / "scripts/diffconfig.sh").chmod(0o755)
            make = root / "make"
            make.write_text("#!/bin/sh\n[ \"$1\" = defconfig ] && exit 0\n"
                "[ \"$COMMON_FAILURE\" = 1 ] && exit 2\n"
                "grep -q '^CONFIG_TARGET_DEVICE_.*phicomm_k2-v22.5=y$' .config && exit 2\nexit 0\n")
            make.chmod(0o755)
            result = subprocess.run(["bash", "scripts/build-firmware.sh"], cwd=root,
                env={**os.environ, "PATH": str(root) + os.pathsep + os.environ["PATH"],
                     "COMMON_FAILURE": str(int(common_failure))}, capture_output=True, text=True)
            return result, (root / ".config").read_text()

    def test_optional_failure_allows_remaining_targets(self):
        result, config = self.run_build()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("v22.5 is not set", config)

    def test_shared_failure_still_fails(self):
        result, _ = self.run_build(common_failure=True)
        self.assertNotEqual(result.returncode, 0)


class PackageSources(unittest.TestCase):
    def test_defaults_disable_public_feeds_and_keep_signatures(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "opkg").mkdir()
            feeds = root / "opkg/distfeeds.conf"
            feeds.write_text("src/gz openwrt_core https://example.invalid/packages\n")
            (root / "opkg.conf").write_text("dest root /\n")
            hook = (REPO / "files/etc/uci-defaults/zz-k1k2-package-sources").read_text().replace("/etc/", str(root) + "/")
            for _ in range(2):
                subprocess.run(["sh"], input=hook, text=True, check=True)
            self.assertTrue(feeds.read_text().startswith("# Disabled:"))
            self.assertEqual((root / "opkg.conf").read_text().count("option check_signature"), 1)

    def test_repository_exports_public_key_and_rejects_bad_signatures(self):
        usign = os.environ.get("USIGN", shutil.which("usign"))
        if not usign:
            self.skipTest("Set USIGN to an OpenWrt host usign")
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            source = root / "bin/packages/mipsel_24kc/base"
            source.mkdir(parents=True)
            (source / "test.ipk").write_bytes(b"fixture")
            (source / "Packages").write_bytes(b"Package: test\nVersion: 1\n")
            with gzip.open(source / "Packages.gz", "wb") as index:
                index.write((source / "Packages").read_bytes())
            private, public = root / "private.key", root / "key-build.pub"
            subprocess.run([usign, "-G", "-s", str(private), "-p", str(public)], check=True)
            subprocess.run([usign, "-S", "-s", str(private), "-m", str(source / "Packages"),
                            "-x", str(source / "Packages.sig")], check=True)
            output = root / "release"
            output.mkdir()
            command = ["python3", str(REPO / "scripts/package-ipk-repository.py"), str(root / "bin"),
                       str(output / "ipk-repository.zip"), "--key", str(public), "--usign", usign]
            subprocess.run(command, check=True, capture_output=True)
            import zipfile
            with zipfile.ZipFile(output / "ipk-repository.zip") as archive:
                self.assertIn("key-build.pub", archive.namelist())
                self.assertFalse(any("private" in name for name in archive.namelist()))
            (source / "Packages.sig").write_bytes(b"bad signature")
            failed = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("signature", failed.stderr)


class LatestRelease(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("upstream", REPO / "scripts/prepare-rtp2httpd.py")
        self.upstream = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.upstream)

    @staticmethod
    def archive(version):
        output = io.BytesIO()
        files = {
            "rtp2httpd/Makefile.versioned": "RELEASE_VERSION:=0.0.0\nPKG_HASH:=old\nPKG_SOURCE_URL:=https://example.invalid/old?\nCMAKE_OPTIONS += -DENABLE_AGGRESSIVE_OPT=ON\n",
            "luci-app-rtp2httpd/Makefile.versioned": "RELEASE_VERSION:=0.0.0\n",
            "rtp2httpd/files/rtp2httpd.init": "#!/bin/sh\n",
            "rtp2httpd/files/rtp2httpd.conf": "# option workers '1'\n# option maxclients '5'\n# option buffer_pool_max_size '16384'\n",
            "luci-app-rtp2httpd/htdocs/luci-static/resources/view/rtp2httpd.js": "fixture\n",
        }
        with tarfile.open(fileobj=output, mode="w:gz") as archive:
            for name, content in files.items():
                data = content.encode()
                member = tarfile.TarInfo(f"rtp2httpd-{version}/openwrt-support/{name}")
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
        return output.getvalue()

    def test_follows_new_release_and_records_exact_archive(self):
        settings = {"repository": "stackia/rtp2httpd", "release": "latest"}
        with tempfile.TemporaryDirectory() as directory:
            for version in ("1.2.3", "1.2.4"):
                archive = self.archive(version)
                release = {"id": 1, "tag_name": "v" + version, "draft": False, "prerelease": False}
                with mock.patch.object(self.upstream.urllib.request, "urlopen", side_effect=[
                        io.BytesIO(json.dumps(release).encode()), io.BytesIO(archive)]) as network:
                    provenance = self.upstream.prepare(directory, settings)
                self.assertTrue(network.call_args_list[0].args[0].full_url.endswith("/releases/latest"))
                self.assertTrue(network.call_args_list[1].args[0].endswith("/v" + version))
                self.assertEqual(provenance["version"], version)
                self.assertEqual(provenance["sha256"], hashlib.sha256(archive).hexdigest())
                makefile = (pathlib.Path(directory) / "package/rtp2httpd/Makefile").read_text()
                self.assertIn("RELEASE_VERSION:=" + version, makefile)
                self.assertIn("PKG_HASH:=" + provenance["sha256"], makefile)
                self.assertEqual(json.loads((pathlib.Path(directory) / "rtp2httpd.buildinfo").read_text()), provenance)

    def test_rejects_prerelease(self):
        release = {"tag_name": "v1.2.4-rc1", "draft": False, "prerelease": True}
        with mock.patch.object(self.upstream.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(release).encode())):
            with self.assertRaisesRegex(ValueError, "stable release"):
                self.upstream.resolve_release({"repository": "stackia/rtp2httpd", "release": "latest"})


if __name__ == "__main__":
    unittest.main()
