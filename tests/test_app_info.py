import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from travel_photo_mapper import app_info


class ReleaseMetadataTests(unittest.TestCase):
    def test_project_metadata_matches_runtime(self):
        project_file = Path(__file__).resolve().parents[1] / "pyproject.toml"
        with project_file.open("rb") as stream:
            project = app_info.tomllib.load(stream)["project"]
        self.assertEqual(app_info.APP_VERSION, project["version"])
        self.assertEqual(app_info.APP_AUTHOR, ", ".join(a["name"] for a in project["authors"]))

    def test_source_and_frozen_app_use_their_own_toml(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "src/travel_photo_mapper/app_info.py"
            script.parent.mkdir(parents=True)
            script.write_bytes(Path(app_info.__file__).read_bytes())
            (root / "pyproject.toml").write_text(
                '[project]\nversion = "3.4.5"\nauthors = [{name = "André"}]', encoding="utf-8"
            )
            checkout = runpy.run_path(str(script))
            self.assertEqual((checkout["APP_VERSION"], checkout["APP_AUTHOR"]), ("3.4.5", "André"))

            bundle = root / "bundle"
            bundle.mkdir()
            (bundle / "pyproject.toml").write_text(
                '[project]\nversion = "7.8.9"\nauthors = [{name = "A"}, {name = "B"}]', encoding="utf-8"
            )
            with patch.object(sys, "_MEIPASS", str(bundle), create=True):
                frozen = runpy.run_path(str(script))
            self.assertEqual((frozen["APP_VERSION"], frozen["APP_AUTHOR"]), ("7.8.9", "A, B"))
