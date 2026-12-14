"""Offline tests for the dependency audit and packaging policy."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from build_tools import audit_dependencies as audit
from build_tools.decoder import fetch
from build_tools.release import check_files


class DependencyAuditTests(unittest.TestCase):
    def test_inventory_includes_all_frontends_and_source_decoder(self):
        packages = audit.inventory()
        self.assertIn(("npm", "maplibre-gl", "5.24.1"), packages)
        self.assertIn(("PyPI", "pillow-heif", "1.9.0"), packages)
        self.assertIn(("PyPI", "pyside6-webengine", "6.12.1.140"), packages)
        self.assertEqual(len(audit.map_assets()), 8)

    def test_osv_fails_on_findings_and_incomplete_results(self):
        packages = [("PyPI", "example", "1.0")]
        for records, expected in (([{}], 0), ([{"vulns": [{"id": "test"}]}], 1)):
            data = io.BytesIO(json.dumps({"results": records}).encode())
            with patch.object(audit.urllib.request, "urlopen", return_value=data), patch("builtins.print"):
                self.assertEqual(audit.audit(packages), expected)
        with patch.object(audit.urllib.request, "urlopen", return_value=io.BytesIO(b'{"results":[]}')):
            with self.assertRaises(ValueError):
                audit.audit(packages)

    def test_decoder_cache_rejects_unverified_sources(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            (folder / "test").write_bytes(b"bad")
            with self.assertRaises(RuntimeError):
                fetch(folder, "test", "https://example.invalid", "0" * 64, offline=True)

    def test_packaging_rejects_encoders_qml_and_missing_notices(self):
        files = ["notices/THIRD_PARTY_NOTICES.md", "notices/LGPL-3.0-only.txt",
                 "notices/GPL-3.0-only.txt", "notices/pillow_heif-LICENSE.txt",
                 "notices/Chromium.txt", "notices/libheif-LICENSE.txt", "notices/libde265-LICENSE.txt",
                 "Qt6WebEngineCore.dll", "heif.dll", "libde265.dll"]
        check_files(files)
        for extra in ("libx265-217.dll", "libs/libx265.so.1", "PySide6\\Qt6Graphs.dll",
                      "Qt/lib/libQt6Quick3DUtils.so.6", "PySide6/qml/plugin", "qtvirtualkeyboard.dll"):
            with self.subTest(extra=extra), self.assertRaises(RuntimeError):
                check_files(files + [extra])
        with self.assertRaises(RuntimeError):
            check_files(files[1:])
