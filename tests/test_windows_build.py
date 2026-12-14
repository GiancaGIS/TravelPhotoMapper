"""Privacy checks for the Windows release pipeline, using synthetic data only."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "build_tools/windows/build_windows.py"
spec = importlib.util.spec_from_file_location("windows_build", SCRIPT)
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


class WindowsBuildTests(unittest.TestCase):
    def test_inno_setup_7_in_default_directory_takes_precedence_over_path(self):
        with tempfile.TemporaryDirectory() as work:
            compiler = Path(work) / "Inno Setup 7" / "ISCC.exe"
            compiler.parent.mkdir()
            compiler.touch()
            result = build.subprocess.CompletedProcess([], 0, stdout=b"7.1.1\r\n")
            with patch.dict(os.environ, {"ProgramFiles": work}, clear=True), \
                 patch.object(build.shutil, "which", return_value="older/ISCC.exe"), \
                 patch.object(build.subprocess, "run", return_value=result) as probe:
                self.assertEqual(build.find_iscc(), str(compiler.resolve()))
                self.assertEqual(probe.call_args.args[0], [compiler, "--version"])

    def test_rejects_inno_setup_6_and_unknown_compilers_on_path(self):
        with tempfile.TemporaryDirectory() as work:
            compiler = Path(work) / "ISCC.exe"
            compiler.touch()
            with patch.dict(os.environ, {}, clear=True), \
                 patch.object(build.shutil, "which", return_value=str(compiler)), \
                 patch.object(build.subprocess, "run") as probe:
                for code, output in ((0, b"6.7.0"), (1, b"7.1.1"), (0, b"")):
                    probe.return_value = build.subprocess.CompletedProcess([], code, stdout=output)
                    with self.subTest(output=output), self.assertRaisesRegex(RuntimeError, "Inno Setup 7"):
                        build.find_iscc()

    def test_standalone_build_skips_compiler_detection(self):
        with tempfile.TemporaryDirectory() as work, \
             patch.dict(os.environ, {"ProgramData": work}), \
             patch.object(build.sys, "argv", ["build_windows.py", "--skip-installer", "--offline"]), \
             patch.object(build.Path, "home", return_value=Path(work) / "profile"), \
             patch.object(build, "find_iscc") as find, patch.object(build, "build") as run:
            build.main()
            find.assert_not_called()
            self.assertEqual(run.call_args.args[1:], (None, True))

    def test_detects_local_paths_without_echoing_them(self):
        checkout = Path.cwd() / "Synthetic Profile" / "repo"
        with patch.object(build, "ROOT", checkout):
            markers = build.private_markers()
        for value in (str(checkout), str(checkout).replace("\\", "\\\\"),
                      checkout.as_posix(), checkout.as_uri()):
            for encoding in ("utf-8", "utf-16le"):
                with self.subTest(encoding=encoding):
                    with self.assertRaises(RuntimeError) as error:
                        build.check_data(value.upper().encode(encoding), markers, "report")
                    self.assertNotIn("Synthetic", str(error.exception))

    def test_short_names_and_non_ascii_profile_paths_are_checked_in_context(self):
        with patch.dict(os.environ, {"USERNAME": "Zoë", "COMPUTERNAME": "PC1"}):
            markers = build.private_markers()
        for value in (r"D:\Users\ZOË\photo.jpg", r"\\PC1\share", "USERNAME=Zoë"):
            with self.assertRaises(RuntimeError):
                build.check_data(value.encode("utf-16le"), markers, "report")

    def test_staged_environment_uses_local_temp_and_cache_paths(self):
        with tempfile.TemporaryDirectory() as work:
            stage = Path(work)
            with patch.dict(os.environ, {"SystemRoot": str(stage / "Windows"),
                                         "PYTHONPATH": "private", "TOKEN": "secret"}):
                env = build.build_environment(stage)
            for key in ("TEMP", "TMP", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PYINSTALLER_CONFIG_DIR"):
                self.assertEqual(Path(env[key]).parent, stage)
            self.assertNotIn("PYTHONPATH", env)
            self.assertNotIn("TOKEN", env)

    def test_staging_excludes_unrelated_files(self):
        with tempfile.TemporaryDirectory() as work:
            stage = Path(work)
            build.stage_sources(stage)
            self.assertTrue((stage / "src/travel_photo_mapper/main.py").is_file())
            for name in ("windows/TravelPhotoMapper.spec", "windows/TravelPhotoMapper.iss", "windows/vector_splash.py",
                         "launcher.py", "hooks/hook-PySide6.QtGui.py", "licenses/Chromium.txt"):
                self.assertTrue((stage / "build_tools" / name).is_file(), name)
            self.assertFalse((stage / "build").exists())
            self.assertFalse((stage / "tests").exists())
            self.assertFalse((stage / ".git").exists())
            self.assertFalse(list(stage.rglob("*.pyc")))

    def test_installer_uses_the_staged_project_license(self):
        with tempfile.TemporaryDirectory() as work:
            stage = Path(work)
            build.stage_sources(stage)
            script = stage / build.WINDOWS / "TravelPhotoMapper.iss"
            license_path, = [line.split("=", 1)[1] for line in script.read_text(encoding="utf-8").splitlines()
                             if line.startswith("LicenseFile=")]
            license_file = script.parent / license_path.replace("\\", "/")
            self.assertEqual(license_file.resolve(), (stage / "LICENSE").resolve())
            self.assertEqual(license_file.read_bytes(), (build.ROOT / "LICENSE").read_bytes())

    @unittest.skipUnless(os.name == "nt" and importlib.util.find_spec("PyInstaller"), "Windows build only")
    def test_boot_splash_keeps_svg_and_uses_native_dpi(self):
        from build_tools.windows.vector_splash import VectorSplash, dpi_manifest

        self.assertIn("PerMonitorV2", dpi_manifest())
        with tempfile.TemporaryDirectory() as work:
            stage = Path(work)
            build.stage_sources(stage)
            splash = VectorSplash.__new__(VectorSplash)
            splash.image_file = str(stage / "src/travel_photo_mapper/assets/splash.svg")
            splash.name = str(stage / "splash.res")
            splash.title = "Demo"
            splash.caption = "Vïa [test] $value"
            splash.script_name = str(stage / "splash.tcl")
            splash.script = splash.generate_script()
            self.assertTrue(splash.script.isascii())
            self.assertNotIn("[test]", splash.script)
            self.assertIn("svg -scaletowidth", splash.script)
            splash.center = "active"
            splash.splash_requirements = {"tcl90.dll", "tcl9tk90.dll"}
            splash.tcl_lib, splash.tk_lib = sorted(splash.splash_requirements)
            splash.tcl_data_dir, splash.tk_data_dir = "_tcl_data", "_tk_data"
            splash.assemble()
            self.assertIn(Path(splash.image_file).read_bytes(), Path(splash.name).read_bytes())

    @unittest.skipUnless(importlib.util.find_spec("PyInstaller"), "requires Windows build dependencies")
    def test_detects_private_text_inside_compressed_python_module(self):
        from PyInstaller.archive.writers import CArchiveWriter, ZlibArchiveWriter

        with tempfile.TemporaryDirectory() as work:
            stage = Path(work)
            module = compile("profile = 'sample-private-identifier'", "example.py", "exec")
            pyz = stage / "PYZ.pyz"
            ZlibArchiveWriter(str(pyz), [("example", "example.py", "PYMODULE")], {"example": module})
            exe = stage / "example.exe"
            CArchiveWriter(str(exe), [("PYZ.pyz", str(pyz), False, "z")], "python.dll")
            marker = b"sample-private-identifier"
            self.assertNotIn(marker, exe.read_bytes())
            with patch.object(build, "private_markers", return_value={marker}):
                with self.assertRaisesRegex(RuntimeError, "PYZ"):
                    build.verify_release(stage, [exe])

    def test_failed_checks_preserve_previous_release(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            stage = root / "temp"
            original = root / "dist/TravelPhotoMapper.exe"
            candidate = stage / "dist/TravelPhotoMapper.exe"
            for file in (original, candidate):
                file.parent.mkdir(parents=True)
            original.write_bytes(b"old")
            candidate.write_bytes(b"new")
            with patch.object(build, "ROOT", root), patch.object(build, "stage_sources"), \
                 patch.object(build, "stage_python"), patch.object(build, "build_environment"), \
                 patch.object(build.subprocess, "run"), \
                 patch.object(build, "verify_release", side_effect=RuntimeError("private")):
                with self.assertRaisesRegex(RuntimeError, "private"):
                    build.build(stage, None)
            self.assertEqual(original.read_bytes(), b"old")
