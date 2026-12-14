"""Build the HEIF reader in the anonymous release workspace, without x265."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

SOURCES = {
    "libde265": ("1.1.3", "189baa08fd6d2dd34db099de411bd6b2e6bd5eb88e81236a3d0fa3826b9715c4"),
    "libheif": ("1.23.7", "90e389caad285ca4946461d56d1c115e56bcbb5141d9038050282af91064fbc7"),
    "pillow_heif": ("1.9.0", "8a13d15106c9dbbd66a65966edee2ee0de3950c18dc3ea42912442cda803ea4c"),
}


def fetch(cache, filename, url, expected, offline=False):
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / filename
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
        return target
    if offline:
        raise RuntimeError(f"Missing or corrupt cached file: {filename}")
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        download = Path(tmp) / filename
        with urllib.request.urlopen(url, timeout=120) as response, download.open("wb") as stream:
            shutil.copyfileobj(response, stream)
        if hashlib.sha256(download.read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"Incorrect SHA-256 for {filename}")
        download.replace(target)
    return target


def sources(cache, offline=False):
    archives = {}
    for name, (version, digest) in SOURCES.items():
        filename = f"{name}-{version}.tar.gz"
        url = (f"https://files.pythonhosted.org/packages/source/p/pillow-heif/{filename}"
               if name == "pillow_heif" else
               f"https://codeload.github.com/strukturag/{name}/tar.gz/refs/tags/v{version}")
        archives[name] = fetch(cache, filename, url, digest, offline)
    return archives


def build(cache, stage, offline=False):
    import cmake

    generator = []
    if os.name == "nt":
        from setuptools._distutils.compilers.C.msvc import _get_vc_env
        os.environ.update(_get_vc_env("x64"))
        os.environ["DISTUTILS_USE_SDK"] = "1"
        ninja = Path(sys.executable).parent / "Scripts/ninja.exe"
        generator = ["-G", "Ninja", f"-DCMAKE_MAKE_PROGRAM={ninja}"]
    prefix = stage / "native"
    cmake_exe = Path(cmake.CMAKE_BIN_DIR) / ("cmake.exe" if os.name == "nt" else "cmake")
    with tempfile.TemporaryDirectory(dir=stage) as tmp:
        work = Path(tmp)
        for name, archive in sources(cache, offline).items():
            with tarfile.open(archive) as source:
                source.extractall(work, filter="data")
        options = {
            # ENABLE_DECODER controls the standalone dec265 command, not the shared library.
            "libde265": ["ENABLE_SDL", "ENABLE_DECODER", "ENABLE_ENCODER"],
            "libheif": ["ENABLE_PLUGIN_LOADING", "WITH_X265", "WITH_X264", "WITH_OpenH264_DECODER",
                        "WITH_AOM_DECODER", "WITH_AOM_ENCODER", "WITH_LIBSHARPYUV",
                        "WITH_EXAMPLES", "WITH_GDK_PIXBUF", "BUILD_DOCUMENTATION"],
        }
        for name, disabled in options.items():
            src = work / f"{name}-{SOURCES[name][0]}"
            out = work / f"{name}-build"
            subprocess.run([cmake_exe, "-S", src, "-B", out, "-DCMAKE_BUILD_TYPE=Release",
                            f"-DCMAKE_INSTALL_PREFIX={prefix}", f"-DCMAKE_PREFIX_PATH={prefix}",
                            "-DCMAKE_INSTALL_LIBDIR=lib", "-DCMAKE_INSTALL_RPATH=$ORIGIN",
                            *generator,
                            "-DBUILD_TESTING=OFF", "-DBUILD_SHARED_LIBS=ON",
                            *[f"-D{flag}=OFF" for flag in disabled]], check=True)
            subprocess.run([cmake_exe, "--build", out, "--parallel", "6", "--config", "Release",
                            "--target", "install"], check=True)
        binding = work / f"pillow_heif-{SOURCES['pillow_heif'][0]}"
        env = dict(os.environ, CFLAGS="-g0", LIBHEIF_ROOT=str(prefix), MSYS2_PREFIX=str(prefix))
        if os.name == "nt":
            lib = prefix / "lib"
            if (lib / "heif.lib").exists():
                shutil.copyfile(lib / "heif.lib", lib / "libheif.lib")
        subprocess.run([sys.executable, "setup.py", "build_ext", "--inplace"], cwd=binding, env=env, check=True)
        target = stage / "decoder"
        target.mkdir()
        shutil.copytree(binding / "pillow_heif", target / "pillow_heif",
                        ignore=shutil.ignore_patterns("*.c", "*.h", "__pycache__"))
        for extension in binding.glob("_pillow_heif.*"):
            shutil.copyfile(extension, target / extension.name)
        if os.name == "nt":
            for dll in (prefix / "bin").glob("*.dll"):
                shutil.copyfile(dll, target / dll.name)
        else:
            for soname in ("libheif.so.1", "libde265.so.0"):
                shutil.copyfile(prefix / "lib" / soname, target / soname)
        for name, (version, _) in SOURCES.items():
            license_path = work / f"{name}-{version}" / ("LICENSE.txt" if name == "pillow_heif" else "COPYING")
            shutil.copyfile(license_path, target / f"{name}-LICENSE.txt")
        sample = binding / "tests/images/heif_other/L_xmp_latin1.heic"
        verify(target, sample)


def verify(target, sample):
    env = dict(os.environ, LD_LIBRARY_PATH=str(target))
    subprocess.run([sys.executable, "-c", """
import sys
from PIL import Image
import pillow_heif
info = pillow_heif.libheif_info()
print(info, flush=True)
if info['libheif'] != sys.argv[2] or sys.argv[3] not in info['decoders']['libde265'] or info['HEIF']:
    raise RuntimeError('Unexpected HEIF decoder or encoder')
pillow_heif.register_heif_opener()
with Image.open(sys.argv[1]) as image:
    image.load()
""", sample, SOURCES["libheif"][0], SOURCES["libde265"][0]], cwd=target, env=env, check=True)


if __name__ == "__main__":
    cache_dir = Path(sys.argv[1]).resolve()
    if sys.argv[2] == "prepare":
        sources(cache_dir)
    else:
        build(cache_dir, Path.cwd(), offline=sys.argv[2] == "offline")
