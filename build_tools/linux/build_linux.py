"""Create three Linux packages from one PyInstaller bundle on a Linux filesystem."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

APP = "TravelPhotoMapper"
PACKAGE = "travel-photo-mapper"
ICON = "travel_photo_mapper.png"
RUNTIME_RELEASE = "20251108"
RUNTIME_SHA256 = {
    "x86_64": "2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d",
    "aarch64": "00cbdfcf917cc6c0ff6d3347d59e0ca1f7f45a6df1a428a0d6d8a78664d87444",
}
ARCH = {"x86_64": "amd64", "aarch64": "arm64"}


def digest(path):
    with path.open("rb") as stream:
        checksum = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
        return checksum.hexdigest()


def fetch(cache, filename, url, expected):
    target = cache / filename
    if not target.is_file() or digest(target) != expected:
        print("Downloading", filename, flush=True)
        with tempfile.TemporaryDirectory(dir=cache) as work:
            download = Path(work) / filename
            subprocess.run(["curl", "-fsSL", "--proto", "=https", "--retry", "2",
                            "--max-time", "120", "-o", download, url], check=True)
            if digest(download) != expected:
                raise RuntimeError(f"Incorrect SHA-256 for {filename}")
            download.replace(target)
    return target


def runtime_files(cache, machine):
    name = f"runtime-{machine}"
    runtime = fetch(cache, f"{RUNTIME_RELEASE}-{name}",
                    f"https://github.com/AppImage/type2-runtime/releases/download/{RUNTIME_RELEASE}/{name}",
                    RUNTIME_SHA256[machine])
    license_file = fetch(cache, f"{RUNTIME_RELEASE}-LICENSE",
                         f"https://raw.githubusercontent.com/AppImage/type2-runtime/{RUNTIME_RELEASE}/LICENSE",
                         "aa154fc9070614bbe7921f89db11efd1dba7a1f3a41685958110e2230f9c0ca1")
    return runtime, license_file


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def openssl_update(cache):
    # Ubuntu backports fixes without changing the OpenSSL version string.
    if platform.machine() != "x86_64" or not shutil.which("dpkg-query"):
        return
    version = subprocess.run(["dpkg-query", "-W", "-f=${Version}", "libssl3t64"],
                             capture_output=True, text=True).stdout
    if not version.startswith("3.5.5-1ubuntu3.") or int(version.rsplit(".", 1)[1]) >= 8:
        return
    from decoder import fetch as download
    filename = "libssl3t64_3.5.5-1ubuntu3.8_amd64.deb"
    deb = download(cache, filename, "https://archive.ubuntu.com/ubuntu/pool/main/o/openssl/" + filename,
                   "db84746b7efdaf19e9466578366e27c7510ba38cebaa44221fe3d270bbe6d67e")
    run("dpkg-deb", "--extract", deb, "openssl")
    lib = Path("openssl/usr/lib/x86_64-linux-gnu").resolve()
    os.environ["LD_LIBRARY_PATH"] = str(lib) + os.pathsep + os.environ["LD_LIBRARY_PATH"]


def freeze():
    from release import notices
    notices(Path.cwd())
    # Keep private project settings and comments out of the frozen application.
    sys.path.insert(0, str(Path("src").resolve()))
    from travel_photo_mapper.app_info import APP_AUTHOR, APP_NAME, APP_VERSION

    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", APP_VERSION):
        raise ValueError("Linux releases need a MAJOR.MINOR.PATCH version in pyproject.toml")
    if not APP_AUTHOR.strip() or any(c in APP_AUTHOR for c in "\n\r"):
        raise ValueError("A single-line public author is required in pyproject.toml")
    public = Path("public")
    public.mkdir()
    (public / "pyproject.toml").write_text(
        f"[project]\nversion = {json.dumps(APP_VERSION)}\n"
        f"authors = [{{ name = {json.dumps(APP_AUTHOR, ensure_ascii=False)} }}]\n",
        encoding="utf-8",
    )
    print("Freezing", APP_NAME, APP_VERSION, flush=True)
    run(sys.executable, "-m", "PyInstaller", "--log-level=WARN", "--onedir", "--name", APP,
        "--paths", "src", "--add-data", f"src/travel_photo_mapper/assets/{ICON}:assets",
        "--add-data", "src/travel_photo_mapper/assets/splash.svg:assets",
        "--add-data", "public/pyproject.toml:.", "--add-data", "LICENSE:.",
        "--additional-hooks-dir", "build_tools/hooks", "--paths", "decoder",
        "--add-binary", "decoder/libheif.so.1:.", "--add-binary", "decoder/libde265.so.0:.",
        "--add-data", "notices:notices", "--noupx", "launcher.py")
    return Path("dist").resolve() / APP, APP_NAME, APP_VERSION, APP_AUTHOR


def smoke(exe, expected):
    print("Checking", exe.name, flush=True)
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as home:
        env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=home, XDG_CACHE_HOME=home,
                   XDG_DATA_HOME=home, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                   QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu", APPIMAGE_EXTRACT_AND_RUN="1")
        env.pop("LD_LIBRARY_PATH", None)
        result = subprocess.check_output([exe, "--smoke-test"], text=True, timeout=90, env=env)
        if expected not in result.splitlines():
            raise RuntimeError("Unexpected packaged metadata or failed Qt WebEngine check")


def private_markers(root, stage):
    locations = {str(root), str(stage), str(Path.home())}
    windows = re.match(r"^/mnt/([a-z])(/users/[^/]+)(?:/|$)", str(root), re.I)
    if windows:
        locations.update((windows[0].rstrip("/"), windows[1] + ":" + windows[2]))
    values = {value.replace("/", sep) for value in locations for sep in ("/", "\\", "\\\\")}
    return {value.lower().encode(codec) for value in values for codec in ("utf-8", "utf-16le")}


def check_bundle(bundle, markers):
    from PyInstaller.archive.readers import CArchiveReader

    def scan(data):
        lower = data.lower()
        if any(marker in lower for marker in markers):
            raise RuntimeError("Private build path detected in Linux bundle")

    print("Checking paths in Linux bundle and Python archives", flush=True)
    for path in bundle.rglob("*"):
        scan(path.relative_to(bundle).as_posix().encode())
        if path.is_symlink():
            if path.readlink().is_absolute() or not path.resolve(strict=True).is_relative_to(bundle):
                raise RuntimeError("External bundle link")
        elif path.is_file():
            if path.name in {"direct_url.json", ".env"}:
                raise RuntimeError("Private metadata found in bundle")
            scan(path.read_bytes())
            if path.suffix == ".zip":
                with zipfile.ZipFile(path) as archive:
                    for member in archive.namelist():
                        scan(archive.read(member))
    archive = CArchiveReader(str(bundle / APP))
    for member, entry in archive.toc.items():
        if entry[-1] == "z":
            modules = archive.open_embedded_archive(member)
            for module in modules.toc:
                scan(modules.extract(module, raw=True) or b"")
        else:
            scan(archive.extract(member))


def public_owner(item):
    item.uid = item.gid = 0
    item.uname = item.gname = "root"
    item.pax_headers = {}
    return item


def desktop_entry(name):
    return (f"[Desktop Entry]\nType=Application\nName={name}\nExec={PACKAGE}\nIcon={PACKAGE}\n"
            "Terminal=false\nCategories=Graphics;Photography;Viewer;\n")


def launcher(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\nset -eu\n" + content + '\n', encoding="utf-8")
    path.chmod(0o755)


def make_deb(bundle, output, name, version, author, arch):
    print("Building Debian package", flush=True)
    deb = Path("deb")
    target = deb / "opt" / PACKAGE
    shutil.copytree(bundle, target, symlinks=True)
    launcher(deb / "usr/bin" / PACKAGE, f'exec "/opt/{PACKAGE}/{APP}" "$@"')
    share = deb / "usr/share"
    for folder in ("applications", "pixmaps", f"doc/{PACKAGE}"):
        (share / folder).mkdir(parents=True)
    (share / "applications" / f"{PACKAGE}.desktop").write_text(desktop_entry(name), encoding="utf-8")
    shutil.copyfile(bundle / "_internal/assets" / ICON, share / "pixmaps" / f"{PACKAGE}.png")
    shutil.copyfile("LICENSE", share / "doc" / PACKAGE / "copyright")
    control = deb / "DEBIAN/control"
    control.parent.mkdir()
    glibc = os.confstr("CS_GNU_LIBC_VERSION").split()[1]
    control.write_text(
        f"Package: {PACKAGE}\nVersion: {version}\nArchitecture: {arch}\nMaintainer: {author}\n"
        "Section: graphics\nPriority: optional\n"
        f"Depends: libc6 (>= {glibc}), libstdc++6, libgl1, libegl1, libx11-xcb1, libxcb-cursor0, "
        "libxkbcommon-x11-0, libxcb-icccm4, libxcb-keysyms1, libxcb-render-util0, libxcb-xkb1, "
        "libnss3, libnspr4, libgbm1, libasound2t64 | libasound2, libdbus-1-3, libfontconfig1, "
        "libxcomposite1, libxdamage1, libxrandr2, libxtst6, libxfixes3, libdrm2\n"
        f"Description: {name}\n Explore photos by location and date, and share offline albums.\n",
        encoding="utf-8",
    )
    package = output / f"{PACKAGE}_{version}_{arch}.deb"
    run("dpkg-deb", "--root-owner-group", "-Zzstd", "-z5", "--build", deb, package)
    run("dpkg-deb", "--extract", package, "deb-check")
    return Path("deb-check/opt") / PACKAGE


def make_appimage(bundle, output, name, stem, runtime, notice):
    print("Building AppImage", flush=True)
    appdir = Path("AppDir")
    target = appdir / "usr/lib" / PACKAGE
    shutil.copytree(bundle, target, symlinks=True)
    launcher(appdir / "AppRun", 'dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\n'
             f'exec "$dir/usr/lib/{PACKAGE}/{APP}" "$@"')
    (appdir / f"{PACKAGE}.desktop").write_text(desktop_entry(name), encoding="utf-8")
    shutil.copyfile(bundle / "_internal/assets" / ICON, appdir / f"{PACKAGE}.png")
    (appdir / ".DirIcon").symlink_to(f"{PACKAGE}.png")
    shutil.copyfile(notice, appdir / "LICENSE-AppImage")
    payload = Path("payload.squashfs")
    run("mksquashfs", appdir, payload, "-noappend", "-all-root", "-no-xattrs",
        "-no-progress", "-processors", "4", "-comp", "zstd", "-quiet")
    image = output / f"{stem}.AppImage"
    with image.open("xb") as dest:
        for path in (runtime, payload):
            with path.open("rb") as source:
                shutil.copyfileobj(source, dest)
    image.chmod(0o755)
    run("unsquashfs", "-no-progress", "-quiet", "-processors", "4", "-offset",
        str(runtime.stat().st_size), "-d", "appimage-check", image)
    return image, Path("appimage-check/usr/lib") / PACKAGE


def manifest(tree):
    return {p.relative_to(tree): (p.readlink() if p.is_symlink() else digest(p))
            for p in tree.rglob("*") if p.is_symlink() or p.is_file()}


def assemble(root, bundle, name, version, author, machine, runtime, notice, expected):
    stem = f"{APP}-{version}-linux-{machine}"
    output = Path("artifacts").resolve()
    output.mkdir()
    original = manifest(bundle)
    deb_tree = make_deb(bundle, output, name, version, author, ARCH[machine])
    if manifest(deb_tree) != original:
        raise RuntimeError("Debian package verification failed")
    smoke(deb_tree.resolve() / APP, expected)
    image, image_tree = make_appimage(bundle, output, name, stem, runtime, notice)
    if manifest(image_tree) != original:
        raise RuntimeError("AppImage verification failed")
    smoke(image, expected)
    print("Building portable archive", flush=True)
    portable = output / f"{stem}.tar.gz"
    with tarfile.open(portable, "w:gz", compresslevel=3) as archive:
        archive.add(bundle, arcname=APP, filter=public_owner)
    with tarfile.open(portable) as archive:
        for member in archive:
            if member.uid or member.gid or member.uname != "root" or member.gname != "root":
                raise RuntimeError("Unexpected archive owner")
        archive.extractall("tar-check", filter="data")
    portable_tree = Path("tar-check").resolve() / APP
    if manifest(portable_tree) != original:
        raise RuntimeError("Portable archive verification failed")
    smoke(portable_tree / APP, expected)
    checksums = {file.name: digest(file) for file in sorted(output.iterdir())}
    sums = output / f"{stem}-SHA256SUMS.txt"
    sums.write_text("".join(f"{sha}  {file}\n" for file, sha in checksums.items()), encoding="ascii")
    dest = root / "dist/linux"
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        for file in output.iterdir():
            staged = Path(tmp) / file.name
            shutil.copyfile(file, staged)
            if file != sums and digest(staged) != checksums[file.name]:
                raise RuntimeError("Copy verification failed")
            staged.chmod(file.stat().st_mode & 0o777)
        for filename in [*checksums, sums.name]:
            (Path(tmp) / filename).replace(dest / filename)
            print(f"dist/linux/{filename}")


def build(root, cache, mode):
    machine = platform.machine()
    if machine not in ARCH:
        raise RuntimeError(f"Unsupported Linux architecture: {machine}")
    runtime, notice = runtime_files(cache, machine)
    openssl_update(cache)
    if mode == "prepare":
        print("Linux build prerequisites ready.")
        return
    stage = Path.cwd()
    if not stage.name.startswith("tpm-build.") or stage.parent != Path("/var/tmp"):
        raise RuntimeError("Use build_linux_installer.sh to create an isolated workspace")
    markers = private_markers(root, stage)
    os.environ.update(HOME=str(stage), TMPDIR=str(stage), PYINSTALLER_CONFIG_DIR=str(stage / "config"),
                      XDG_CACHE_HOME=str(stage / "cache"), USER="builder", LOGNAME="builder")
    bundle, name, version, author = freeze()
    from release import check_files
    check_files(p.relative_to(bundle) for p in bundle.rglob("*"))
    if Path("openssl").exists():
        for library in ("libssl.so.3", "libcrypto.so.3"):
            updated = Path("openssl/usr/lib/x86_64-linux-gnu") / library
            shutil.copyfile(updated, bundle / "_internal" / library)
    expected = f"{name} {version} | {author}"
    smoke(bundle / APP, expected)
    check_bundle(bundle, markers)
    assemble(root, bundle, name, version, author, machine, runtime, notice, expected)


if __name__ == "__main__":
    source, cache_dir, mode = sys.argv[1:]
    build(Path(source), Path(cache_dir), mode)
