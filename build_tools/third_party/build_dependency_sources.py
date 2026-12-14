"""Prepare and verify the shared Windows x64 and Ubuntu amd64 source archive."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tarfile
import tempfile
import tomllib
import urllib.request
from zipfile import BadZipFile, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from build_tools.audit_dependencies import release_pins
from build_tools.decoder import SOURCES
from build_tools.linux.build_linux import RUNTIME_RELEASE

UBUNTU = "ubuntu-26.04-amd64"
MIRRORS = ("https://archive.ubuntu.com/ubuntu",
           "https://snapshot.ubuntu.com/ubuntu/20261129T120000Z",
           "https://snapshot.ubuntu.com/ubuntu/20261212T120000Z")
RECIPES = (
    "LICENSE", "THIRD_PARTY_NOTICES.md", "requirements-release.lock",
    "requirements.txt", "requirements-build.txt", "build_linux.bat", "build_windows.bat",
    "build_tools/decoder.py", "build_tools/release.py", "build_tools/check_runtime.py",
    "build_tools/launcher.py", "build_tools/hooks/hook-PySide6.QtGui.py",
    "build_tools/hooks/hook-PySide6.QtQml.py", "build_tools/linux/build_linux.py",
    "build_tools/linux/build_linux_installer.bat", "build_tools/linux/build_linux_installer.sh",
    "build_tools/linux/build_linux_installer_wsl.ps1", "build_tools/windows/build_windows.py",
    "build_tools/windows/build_windows_installer.bat", "build_tools/windows/TravelPhotoMapper.spec",
    "build_tools/windows/TravelPhotoMapper.iss", "build_tools/windows/vector_splash.py",
    "build_tools/licenses/Chromium.txt", "build_tools/licenses/OpenSSL.txt",
    "build_tools/licenses/GPL-3.0-only.txt", "build_tools/licenses/LGPL-2.1-only.txt",
    "build_tools/licenses/LGPL-3.0-only.txt",
)


def sha256(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def file_hash(path):
    with path.open("rb") as stream:
        return sha256(stream)


def check_pins(packages, pins):
    qt = packages["qt"]["version"]
    engine = packages["qtwebengine"]
    if packages["pyside6"]["version"] != qt or packages["type2-runtime"]["version"] != RUNTIME_RELEASE:
        raise ValueError("Review Qt, PySide and AppImage source versions")
    expected = {name: item["version"] for name, item in packages.items()
                if name not in ("qt", "qtwebengine", "type2-runtime", "openssl", "python",
                                "fuse", "squashfuse", "tcl", "tk")}
    expected.update(dict.fromkeys(("pyside6-essentials", "pyside6-addons", "shiboken6"), qt))
    expected.update(dict.fromkeys(("pyside6-webengine", "pyside6-pdf"),
                                  qt + "." + engine["version"].split(".")[1]))
    expected["pillow-heif"] = SOURCES["pillow_heif"][0]
    # CMake and Ninja are build tools only.
    if expected != {k: v for k, v in pins.items() if k not in ("cmake", "ninja")}:
        raise ValueError("Review sources.json against requirements-release.lock")
    win = (ROOT / "build_tools/windows/build_windows.py").read_text(encoding="utf-8")
    if f'python.{packages["python"]["version"]}.nupkg' not in win:
        raise ValueError("Review Windows Python and OpenSSL sources")


def source_files(packages, ubuntu):
    files = {}

    def add(directory, filename, digest, urls):
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+~-]*", filename):
            raise ValueError(f"Unsafe filename: {filename}")
        if not re.fullmatch("[0-9a-f]{64}", digest) or not all(url.startswith("https://") for url in urls):
            raise ValueError(f"Invalid source metadata for {filename}")
        key = f"sources/{directory}/{filename}"
        if key in files:
            raise ValueError(f"Duplicate source: {key}")
        files[key] = {"sha256": digest, "urls": urls}

    for item in packages.values():
        if item["platform"] not in ("common", "linux", "windows") or item["version"] not in item["filename"]:
            raise ValueError(f"Review source package: {item['filename']}")
        add(item["platform"], item["filename"], item["sha256"], [item["url"]])
    for name, (version, digest) in SOURCES.items():
        filename = f"{name}-{version}.tar.gz"
        url = (f"https://files.pythonhosted.org/packages/source/p/pillow-heif/{filename}"
               if name == "pillow_heif" else
               f"https://codeload.github.com/strukturag/{name}/tar.gz/refs/tags/v{version}")
        add("heif", filename, digest, [url])
    for name, item in ubuntu.items():
        if not item["libraries"] or sum(f.endswith(".dsc") for f in item["files"]) != 1:
            raise ValueError(f"Incomplete Ubuntu source package: {name}")
        for filename, digest in item["files"].items():
            add(f"{UBUNTU}/{name}", filename, digest,
                [f"{mirror}/{item['path']}/{filename}" for mirror in MIRRORS])
    return files


def check_descriptors(archive, ubuntu):
    """Match the full set of Ubuntu source parts against each pinned descriptor."""
    for name, item in ubuntu.items():
        descriptor = next(f for f in item["files"] if f.endswith(".dsc"))
        data = archive.read(f"sources/{UBUNTU}/{name}/{descriptor}").decode("utf-8")
        parts = {f: sha for sha, f in re.findall(r"^ ([0-9a-f]{64}) +[0-9]+ +(\S+)$", data, re.M)}
        if (f"Source: {name}\n" not in data or f"Version: {item['version']}\n" not in data
                or parts != {f: sha for f, sha in item["files"].items() if f != descriptor}):
            raise ValueError(f"Source package does not match {descriptor}")


def check_linux(bundle, ubuntu, extensions=None):
    expected = {lib: digest for item in ubuntu.values() for lib, digest in item["libraries"].items()}
    found = {}
    with tarfile.open(bundle, "r|gz") as archive:
        for entry in archive:
            path = PurePosixPath(entry.name)
            if not entry.isfile() or path.parent != PurePosixPath("TravelPhotoMapper/_internal"):
                continue
            if ".so" not in path.name or path.name in ("libheif.so.1", "libde265.so.0"):
                continue
            if path.name.startswith("_pillow_heif."):
                continue
            with archive.extractfile(entry) as stream:
                found[path.name] = sha256(stream)
    if extensions:
        # The keyring stack ships one native cffi module from a locked PyPI wheel.
        matches = found.keys() & extensions.keys()
        if len(matches) != 1 or any(found.pop(name) != extensions[name] for name in matches):
            raise ValueError("Missing or modified Linux cffi extension")
    changed = sorted(k for k in expected.keys() | found.keys() if expected.get(k) != found.get(k))
    if changed:
        raise ValueError("Refresh the Ubuntu source inventory for " + ", ".join(changed))
    print(f"Matched {len(found)} Ubuntu libraries in {bundle.name}", flush=True)


def fetch(path, item, offline):
    if path.is_file() and file_hash(path) == item["sha256"]:
        return
    if offline:
        raise ValueError(f"Missing or corrupt cached file: {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    print("Downloading", path.name, flush=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        download = Path(tmp) / path.name
        for url in item["urls"]:
            try:
                with urllib.request.urlopen(url, timeout=120) as response, download.open("wb") as out:
                    shutil.copyfileobj(response, out, 1024 * 1024)
            except OSError as exc:
                if url == item["urls"][-1]:
                    raise OSError(f"Download failed for {path.name}: {exc}") from exc
                continue
            if file_hash(download) != item["sha256"]:
                raise ValueError(f"Incorrect SHA-256 for {path.name}")
            download.replace(path)
            return


def inventory(packages, ubuntu, pins, files):
    manifest = {"packages": packages, UBUNTU: ubuntu, "release_pins": pins,
                "heif": {name: version for name, (version, _) in SOURCES.items()}, "files": files}
    local = {"manifest.json": (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode(),
             "BUILD_INSTRUCTIONS.md": (HERE / "BUILD_INSTRUCTIONS.md").read_bytes()}
    for name in RECIPES:
        local["project/" + name] = (ROOT / name).read_bytes()
    return {name: data.replace(b"\r\n", b"\n") for name, data in local.items()}


def plan(files, local):
    hashes = {name: item["sha256"] for name, item in files.items()}
    for name in [*hashes, *local]:
        if not re.fullmatch(r"[A-Za-z0-9_.+~-]+(?:/[A-Za-z0-9_.+~-]+)*", name) or ".." in name.split("/"):
            raise ValueError(f"Unsafe archive path: {name}")
    hashes.update({name: hashlib.sha256(data).hexdigest() for name, data in local.items()})
    sums = "".join(f"{hashes[name]}  {name}\n" for name in sorted(hashes)).encode()
    identifier = hashlib.sha256(sums).hexdigest()
    hashes["SHA256SUMS.txt"] = identifier
    return f"TravelPhotoMapper-ThirdPartySources-{identifier[:16]}.zip", hashes, sums


def verify(path, hashes):
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != sorted(hashes):
            raise ValueError("Unexpected or missing ZIP members")
        if "manifest.json" in hashes:
            check_descriptors(archive, json.loads(archive.read("manifest.json"))[UBUNTU])
        for name, expected in hashes.items():
            with archive.open(name) as stream:
                if sha256(stream) != expected:
                    raise ValueError(f"Incorrect archived SHA-256 for {name}")


def build(output, cache, files, local, offline=False, verify_only=False):
    name, hashes, sums = plan(files, local)
    target = output / name
    checksum = target.with_suffix(".zip.sha256")
    if target.exists() or verify_only:
        verify(target, hashes)
        if checksum.read_bytes() != f"{file_hash(target)}  {name}\n".encode():
            raise ValueError("Incorrect ZIP checksum file")
        print("Verified existing archive", name)
        return target

    inputs = {}
    for key, item in sorted(files.items()):
        folder = "wheel-cache" if key.startswith("sources/heif/") else "dependency-sources"
        inputs[key] = cache / folder / PurePosixPath(key).name
        fetch(inputs[key], item, offline)

    output.mkdir(parents=True, exist_ok=True)
    print("Writing", name, flush=True)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        staging = Path(tmp) / name
        contents = {**local, "SHA256SUMS.txt": sums}
        with ZipFile(staging, "w") as archive:
            for key in sorted(hashes):
                info = ZipInfo(key)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                if key in contents:
                    archive.writestr(info, contents[key])
                else:
                    with inputs[key].open("rb") as source, archive.open(info, "w") as out:
                        shutil.copyfileobj(source, out, 1024 * 1024)
        verify(staging, hashes)
        sidecar = Path(tmp) / checksum.name
        sidecar.write_bytes(f"{file_hash(staging)}  {name}\n".encode())
        sidecar.replace(checksum)
        staging.replace(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", "-Offline", action="store_true", help="Never download missing inputs")
    mode.add_argument("--verify", "-Verify", action="store_true", help="Only check the ZIP and its checksum")
    parser.add_argument("--linux-bundle", type=Path, help="Require a specific portable Linux tar.gz")
    args = parser.parse_args()
    packages = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    ubuntu = json.loads((HERE / f"{UBUNTU}.json").read_text(encoding="utf-8"))
    pins = release_pins()
    check_pins(packages, pins)
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    bundle = ROOT / f"dist/linux/TravelPhotoMapper-{version}-linux-x86_64.tar.gz"
    if args.linux_bundle or bundle.exists():
        check_linux(args.linux_bundle or bundle, ubuntu, packages["cffi"]["linux_x86_64_extensions"])
    else:
        print("No current Linux tarball found. Ubuntu library comparison skipped.")
    files = source_files(packages, ubuntu)
    local = inventory(packages, ubuntu, pins, files)
    target = build(ROOT / "dist/sources", ROOT / "build", files, local, args.offline, args.verify)
    print(f"{target.relative_to(ROOT)} ({target.stat().st_size:,} bytes)")
    print(target.with_suffix(".zip.sha256").read_text(encoding="ascii").strip())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, BadZipFile, tarfile.TarError) as error:
        sys.exit(f"Source archive error: {error}")
