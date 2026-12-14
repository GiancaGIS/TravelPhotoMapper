"""Portable checks for the Linux packaging helpers."""
import importlib.util
from pathlib import Path, PurePosixPath
import tarfile
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "build_tools/linux/build_linux.py"
spec = importlib.util.spec_from_file_location("build_linux", SCRIPT)
linux = importlib.util.module_from_spec(spec)
spec.loader.exec_module(linux)


class LinuxBuildTests(unittest.TestCase):
    def test_detects_mounted_profile_and_native_paths(self):
        root = PurePosixPath("/mnt/d/Users/Example Editor/Projects/TravelPhotoMapper")
        markers = linux.private_markers(root, PurePosixPath("/var/tmp/tpm-build.demo"))
        for path in (str(root), "/mnt/d/Users/Example Editor", r"D:\Users\Example Editor",
                     r"D:\\Users\\Example Editor", "/var/tmp/tpm-build.demo"):
            for codec in ("utf-8", "utf-16le"):
                self.assertIn(path.lower().encode(codec), markers)

    def test_portable_archive_uses_public_ownership(self):
        entry = tarfile.TarInfo("TravelPhotoMapper/index")
        entry.uid = entry.gid = 1001
        entry.uname = entry.gname = "local-user"
        entry.pax_headers = {"uname": "local-user"}
        actual = linux.public_owner(entry)
        self.assertEqual((actual.uid, actual.gid, actual.uname, actual.gname), (0, 0, "root", "root"))
        self.assertEqual(actual.pax_headers, {})

    def test_runtime_corruption_stops_packaging(self):
        with tempfile.TemporaryDirectory() as work:
            cache = Path(work)
            (cache / "runtime").write_bytes(b"corrupt")

            def invalid_download(args, **kwargs):
                args[args.index("-o") + 1].write_bytes(b"bad-response")

            with patch.object(linux.subprocess, "run", side_effect=invalid_download) as download:
                with self.assertRaisesRegex(RuntimeError, "SHA-256"):
                    linux.fetch(cache, "runtime", "https://example.invalid/runtime", "0" * 64)
                download.assert_called_once()
            self.assertEqual((cache / "runtime").read_bytes(), b"corrupt")

    def test_manifest_detects_changed_and_missing_files(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            sample = folder / "launcher"
            sample.write_bytes(b"first")
            before = linux.manifest(folder)
            sample.write_bytes(b"second")
            self.assertNotEqual(before, linux.manifest(folder))
            sample.unlink()
            self.assertNotEqual(before, linux.manifest(folder))

    def test_desktop_entry_matches_package_launcher(self):
        entry = linux.desktop_entry("Travel Photo Mapper")
        self.assertIn(f"\nExec={linux.PACKAGE}\n", entry)
        self.assertIn(f"\nIcon={linux.PACKAGE}\n", entry)
        self.assertIn("Terminal=false", entry)
