import hashlib
from io import BytesIO
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from build_tools.third_party import build_dependency_sources as sources


class DependencySourcesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "dist"
        self.path = self.root / "dependency-sources/example.tar.gz"
        self.path.parent.mkdir()
        self.path.write_bytes(b"source")
        self.item = {"sha256": sources.file_hash(self.path), "urls": ["https://example.test/a"]}
        self.files = {"sources/common/example.tar.gz": self.item}
        self.local = {"BUILD_INSTRUCTIONS.md": b"Build instructions\n"}

    def make(self, **options):
        return sources.build(self.output, self.root, self.files, self.local, **options)

    def test_release_inventory_and_lock(self):
        packages = json.loads((sources.HERE / "sources.json").read_bytes())
        ubuntu = json.loads((sources.HERE / f"{sources.UBUNTU}.json").read_bytes())
        pins = sources.release_pins()
        sources.check_pins(packages, pins)
        files = sources.source_files(packages, ubuntu)
        local = sources.inventory(packages, ubuntu, pins, files)
        sources.plan(files, local)
        self.assertIn("project/build_tools/decoder.py", local)
        self.assertIn("project/build_tools/licenses/LGPL-3.0-only.txt", local)
        self.assertNotIn(str(sources.ROOT).encode(), b"".join(local.values()))
        self.assertIn("libssl.so.3", ubuntu["openssl"]["libraries"])
        self.assertEqual(len([k for k in files if k.startswith("sources/heif/")]), 3)
        for key in ("pyside6-webengine", "pillow", "shiboken6", "unreviewed"):
            with self.assertRaises(ValueError):
                sources.check_pins(packages, {**pins, key: "999"})

    def test_reproducible_zip_and_verified_reuse_without_cache(self):
        original = self.make(offline=True)
        other = sources.build(self.root / "second", self.root, self.files, self.local, offline=True)
        self.assertEqual(original.read_bytes(), other.read_bytes())
        modified = original.stat().st_mtime_ns
        with ZipFile(original) as archive:
            self.assertEqual(set(archive.namelist()), {*self.files, *self.local, "SHA256SUMS.txt"})
        self.path.unlink()
        with patch.object(sources, "fetch", side_effect=AssertionError):
            self.assertEqual(original, self.make())
            self.make(verify_only=True)
        self.assertEqual(original.stat().st_mtime_ns, modified)
        self.local["BUILD_INSTRUCTIONS.md"] += b"New recipe"
        self.assertNotEqual(original.name, sources.plan(self.files, self.local)[0])

    def test_bad_cache_or_download_cannot_publish(self):
        self.path.write_bytes(b"old")
        with patch("urllib.request.urlopen", return_value=BytesIO(b"wrong")) as request:
            with self.assertRaisesRegex(ValueError, "corrupt cached"):
                self.make(offline=True)
            request.assert_not_called()
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                self.make()
        self.assertEqual(self.path.read_bytes(), b"old")
        self.assertFalse(self.output.exists())

    def test_mirror_retry_and_tampered_zip(self):
        self.item["urls"].append("https://example.test/b")
        self.path.unlink()
        with patch("urllib.request.urlopen", side_effect=[OSError(), BytesIO(b"source")]):
            target = self.make()
        checksum = target.with_suffix(".zip.sha256")
        checksum.write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.make(verify_only=True)
        with ZipFile(target, "a") as archive:
            archive.writestr("private.txt", b"unlisted")
        with self.assertRaisesRegex(ValueError, "ZIP members"):
            self.make()

    def test_no_writes_when_verifying_missing_output(self):
        with self.assertRaises(FileNotFoundError):
            self.make(verify_only=True)
        self.assertFalse(self.output.exists())
        with self.assertRaises(ValueError):
            sources.plan({"sources/../unsafe": self.item}, {})

    def test_linux_inventory_rejects_replaced_and_unlisted_libraries(self):
        path = self.root / "test.tar.gz"
        with tarfile.open(path, "w:gz") as archive:
            info = tarfile.TarInfo("TravelPhotoMapper/_internal/libdemo.so.1")
            info.size = 3
            archive.addfile(info, BytesIO(b"abc"))
        expected = {"libdemo.so.1": hashlib.sha256(b"abc").hexdigest()}
        sources.check_linux(path, {"demo": {"libraries": expected}})
        sources.check_linux(path, {}, expected)
        with self.assertRaisesRegex(ValueError, "cffi"):
            sources.check_linux(path, {}, {"libdemo.so.1": "wrong"})
        for values in ({}, {"libdemo.so.1": "wrong"}):
            with self.assertRaisesRegex(ValueError, "libdemo.so.1"):
                sources.check_linux(path, {"demo": {"libraries": values}})

    def test_missing_ubuntu_patch_is_detected(self):
        path = self.root / "sources.zip"
        with ZipFile(path, "w") as archive:
            archive.writestr(f"sources/{sources.UBUNTU}/demo/demo.dsc",
                             "Source: demo\nVersion: 1\nChecksums-Sha256:\n " + "a" * 64 + " 1 fix.tar.xz\n")
        files = {"demo.dsc": "b" * 64}
        with ZipFile(path) as archive:
            ubuntu = {"demo": {"files": files, "version": "1"}}
            with self.assertRaisesRegex(ValueError, "demo.dsc"):
                sources.check_descriptors(archive, ubuntu)
            files["fix.tar.xz"] = "a" * 64
            sources.check_descriptors(archive, ubuntu)
