"""Stage and verify Windows releases away from the developer's profile."""
import argparse
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
APP = "TravelPhotoMapper"
WINDOWS = Path("build_tools/windows")
sys.path.insert(0, str(ROOT / "build_tools"))
import decoder
from release import check_files


def find_iscc():
    candidates = []
    for variable in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if directory := os.environ.get(variable):
            base = Path(directory)
            if variable == "LOCALAPPDATA":
                base /= "Programs"
            candidates.append(base / "Inno Setup 7" / "ISCC.exe")
    if compiler := shutil.which("ISCC.exe"):
        candidates.append(Path(compiler))

    for path in dict.fromkeys(candidates):
        if not path.is_file():
            continue
        try:
            result = subprocess.run([path, "--version"], capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            continue
        version = result.stdout.strip()
        if result.returncode == 0 and version.startswith(b"7."):
            print(f"Inno Setup {version.decode('ascii', errors='replace')}", flush=True)
            return str(path.resolve())
    raise RuntimeError("Per creare il setup serve Inno Setup 7. Installarlo oppure usare -SkipInstaller.")


def stage_sources(stage):
    package = Path("src/travel_photo_mapper")
    for folder in ("hooks", "licenses"):
        shutil.copytree(ROOT / "build_tools" / folder, stage / "build_tools" / folder,
                        ignore=shutil.ignore_patterns("__pycache__"))
    for relative in (Path("pyproject.toml"), Path("LICENSE"), Path("THIRD_PARTY_NOTICES.md"),
                     Path("build_tools/decoder.py"), Path("build_tools/release.py"),
                     Path("build_tools/launcher.py"), Path("requirements-release.lock"),
                     WINDOWS / "vector_splash.py", WINDOWS / f"{APP}.spec", WINDOWS / f"{APP}.iss",
                     package / "assets/travel_photo_mapper.png", package / "assets/splash.svg",
                     package / "assets/travel_photo_mapper.ico"):
        (stage / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, stage / relative)
    for source in (ROOT / package).rglob("*.py"):
        if "__pycache__" not in source.parts:
            target = stage / source.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


def stage_splash_runtime(stage, runtime, cache, offline):
    # The NuGet runtime omits Tk. Extract the matching PSF payload without installing it.
    msi = decoder.fetch(cache, "tcltk-3.14.11-amd64.msi",
                        "https://www.python.org/ftp/python/3.14.11/amd64/tcltk.msi",
                        "43dfb016abb21ba6882098159152cf09d7a6cf5039126fc39384b262f71d6cfe", offline)
    extracted = stage / "splash-runtime"
    subprocess.run([Path(os.environ["SystemRoot"]) / "System32/msiexec.exe",
                    "/a", msi, "/qn", f"TARGETDIR={extracted}"], check=True)
    shutil.copytree(extracted / "Lib/tkinter", runtime / "Lib/tkinter")
    shutil.copytree(extracted / "DLLs", runtime / "DLLs", dirs_exist_ok=True)
    for name in ("tcl", "tk"):
        with zipfile.ZipFile(extracted / f"tcl/lib{name}9.0.5.zip") as archive:
            license_text = archive.read(f"{name}_library/license.terms")
        (stage / f"build_tools/licenses/{name}.txt").write_bytes(license_text)


def stage_python(stage, offline=False):
    # Install into a clean, pinned interpreter instead of freezing a developer venv.
    cache = ROOT / "build/wheel-cache"
    name = "python.3.14.11.nupkg"
    package = decoder.fetch(cache, name,
                            "https://api.nuget.org/v3-flatcontainer/python/3.14.11/" + name,
                            "8a4fa1ea5416120d30b6488ac4757cd0ccca3f132e3b7da22d696ccad30090ae", offline)
    with zipfile.ZipFile(package) as archive:
        archive.extractall(stage, members=[f for f in archive.namelist() if f.startswith("tools/")])
    runtime = stage / "python"
    (stage / "tools").rename(runtime)
    stage_splash_runtime(stage, runtime, cache, offline)
    python = runtime / "python.exe"
    lock = stage / "requirements-release.lock"
    if not offline:
        subprocess.run([python, "-m", "pip", "download", "--disable-pip-version-check",
                        "--only-binary=:all:", "--require-hashes", "-r", lock, "-d", cache],
                       cwd=stage, check=True)
    subprocess.run([python, "-m", "pip", "install", "--no-index", "--no-compile", "--no-warn-script-location",
                    "--find-links", cache, "--require-hashes", "-r", lock], cwd=stage, check=True)
    decoder.sources(cache, offline)
    return python


def build_environment(stage):
    env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR", "ComSpec", "PATHEXT",
           "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "SYSTEMDRIVE", "PROCESSOR_ARCHITECTURE")
           if key in os.environ}
    windows = Path(env["SystemRoot"])
    env["PATH"] = os.pathsep.join(map(str, (stage / "python", windows / "System32", windows)))
    env.update(USERNAME="builder", COMPUTERNAME="BUILD", PYTHONNOUSERSITE="1", PYTHONUTF8="1")
    for key in ("TEMP", "TMP", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PYINSTALLER_CONFIG_DIR"):
        folder = stage / key.lower()
        folder.mkdir(exist_ok=True)
        env[key] = str(folder)
    return env


def private_markers():
    # Search native paths, URLs, escaped Python paths and Windows resource strings.
    values = set()
    for path in (ROOT, Path.home(), Path(sys.prefix), Path(sys.base_prefix), Path(tempfile.gettempdir())):
        path = path.resolve()
        if path.parent != path:
            values.update((str(path), str(path).replace("\\", "\\\\"), path.as_posix(), path.as_uri()))
    for key in ("USERNAME", "COMPUTERNAME"):
        identity = os.environ.get(key, "")
        if not identity:
            continue
        # Short names frequently occur in binary data. Check those in context.
        values.update((f"\\Users\\{identity}\\", f"/Users/{identity}/", f"\\\\{identity}\\",
                       f"{key}={identity}"))
        if len(identity) >= 5:
            values.add(identity)
    return {variant.encode(encoding).lower() for value in values
            for variant in (value, value.lower(), value.upper())
            for encoding in ("utf-8", "utf-16le")}


def check_data(data, markers, label):
    lowered = data.lower()
    if any(marker in lowered for marker in markers):
        raise RuntimeError(f"Possibile dato locale in {label}. Distribuzione interrotta.")


def verify_release(stage, outputs):
    # Use the verified build tools even when the launcher venv has only runtime dependencies.
    sys.path.insert(0, str(stage / "python/Lib/site-packages"))
    from PyInstaller.archive.readers import CArchiveReader

    print("Verifica dei percorsi e degli archivi...", flush=True)
    markers = private_markers()
    for file in (stage / "build").rglob("*"):
        if file.suffix in {".toc", ".txt", ".html", ".toml", ".conf"}:
            check_data(file.read_bytes(), markers, file.suffix)
    exe = outputs[0]
    check_data(exe.read_bytes(), markers, "EXE")
    archive = CArchiveReader(str(exe))
    for name, entry in archive.toc.items():
        check_data(name.encode(), markers, "nome file")
        if entry[-1] == "z":
            modules = archive.open_embedded_archive(name)
            for module in modules.toc:
                check_data(module.encode(), markers, "nome modulo")
                check_data(modules.extract(module, raw=True) or b"", markers, "PYZ")
        else:
            data = archive.extract(name)
            check_data(data, markers, "PyInstaller")
            if name.endswith(".zip"):
                with zipfile.ZipFile(io.BytesIO(data)) as files:
                    for member in files.namelist():
                        check_data(member.encode(), markers, "nome file ZIP")
                        check_data(files.read(member), markers, "ZIP")
    check_files(archive.toc)
    for setup in outputs[1:]:
        data = setup.read_bytes()
        check_data(data, markers, "Inno Setup")
        if exe.read_bytes() not in data:
            raise RuntimeError("Il setup non contiene una copia verificabile dell'eseguibile.")


def build(stage, compiler, offline=False):
    stage_sources(stage)
    python = stage_python(stage, offline)
    env = build_environment(stage)
    subprocess.run([python, "build_tools/decoder.py", ROOT / "build/wheel-cache", "offline"],
                   cwd=stage, env=env, check=True)
    subprocess.run([python, "-m", "PyInstaller", "--noconfirm", "--clean",
                    WINDOWS / f"{APP}.spec"], cwd=stage, env=env, check=True)
    dist = stage / "dist"
    exe = dist / f"{APP}.exe"
    outputs = [exe]
    subprocess.run([exe, "--smoke-test"], cwd=stage, check=True, timeout=100,
                   env=dict(env, QT_QPA_PLATFORM="offscreen", PYINSTALLER_SUPPRESS_SPLASH_SCREEN="1",
                            QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu"))
    if compiler:
        subprocess.run([compiler, WINDOWS / f"{APP}.iss"], cwd=stage, env=env, check=True)
        setup, = (dist / "installer").glob(f"{APP}-Setup-*.exe")
        outputs.append(setup)
    verify_release(stage, outputs)
    for source in outputs:
        target = ROOT / source.relative_to(stage)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        print(f"Creato {target.relative_to(ROOT)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-installer", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    compiler = None if args.skip_installer else find_iscc()
    parent = Path(os.environ["ProgramData"]).resolve()
    if parent.is_relative_to(Path.home().resolve()) or parent.is_relative_to(ROOT):
        raise RuntimeError("ProgramData deve essere esterno al profilo e al progetto.")
    with tempfile.TemporaryDirectory(prefix="TPM-", dir=parent) as work:
        build(Path(work), compiler, args.offline)


if __name__ == "__main__":
    main()
