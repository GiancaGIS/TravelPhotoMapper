# Travel Photo Mapper dependency sources

Use this archive with the [Travel Photo Mapper project](https://github.com/GiancaGIS/TravelPhotoMapper)
at the exact tag of the binary release. The same archive can serve multiple
tags. The application source, build environment, vendor toolchains and
proprietary runtime redistributables are separate.

## Verify and identify the inputs

Check the ZIP against its adjacent SHA-256 file before extraction. From the
extracted directory run `sha256sum -c SHA256SUMS.txt` on Linux or in WSL.
Read `manifest.json` for component versions, file hashes, origin URLs and
the mapping of bundled Ubuntu library names and hashes to source packages.
See `project/THIRD_PARTY_NOTICES.md`, `project/build_tools/licenses/` and
the license and copyright files inside each upstream source distribution.
Each component retains its own terms. The Qt source tree also includes
modules that the application does not ship.

## Rebuild or replace components

1. Start with a clean copy of the project at the matching release tag.
   The files under `project/` record the packaging scripts, hooks and lock
   used for this source set. Keep the application metadata from the tag.
   Follow its README for compiler, Python and platform prerequisites.
2. Extract Qt from `sources/common/`. Build Qt Base and the required modules
   with the supplied configure and CMake scripts. Use the separate
   qtwebengine archive for Qt WebEngine and PDF, including Chromium. Build
   Shiboken and PySide from the pyside-setup archive against that Qt install.
   Follow the build instructions inside those trees. Use compatible shared
   libraries and match the architecture and Python ABI of the package.
   For custom wheels, update the corresponding entries and SHA-256 values
   in requirements-release.lock and put your wheels in
   the release cache before the offline install. On Windows, use
   `-SkipDependencies` with a fully populated cache. On Linux, see
   the locked wheel directory in build_linux_installer.sh.
3. For HEIF, copy the three archives in `sources/heif/` into the decoder
   cache (Windows uses `build/wheel-cache/`). The options, shared library
   layout and decoder test are in `build_tools/decoder.py`. For modified
   sources, preserve the expected archive layout and update SOURCES with
   the new hashes. The build compiles libde265, libheif and pillow-heif in
   that order without the x265 encoder.
4. For Ubuntu 26.04 amd64, enter the required package directory under
   `sources/ubuntu-26.04-amd64/`. Keep its files together and run
   `dpkg-source -x *.dsc` to unpack the distribution sources and patches.
   Install the package build dependencies, enter the unpacked tree and run
   `dpkg-buildpackage -b -us -uc`. Inspect debian/rules and debian/copyright.
   The portable Linux package accepts compatible replacement libraries in
   `TravelPhotoMapper/_internal/`. The Linux directory also includes the
   AppImage runtime source, its libfuse patch and the libfuse and
   squashfuse sources from its build script. Windows CPython and OpenSSL sources are in
   `sources/windows/`. Use the upstream build instructions in those trees.
5. For a new Windows executable, run `build_windows.bat -SkipInstaller`.
   For Linux, run `bash build_tools/linux/build_linux_installer.sh` in the
   target environment. Ensure modified inputs are selected during staging.
   Test the rebuilt application's map, album and HEIF decoding. Building
   from source can require additional development tools and downloads.

This inventory covers the named source packages for the reference Windows
x64 and Ubuntu amd64 builds. Check other distributions, architectures,
vendor wheel components and local modifications separately. Preserve any
additional patches and build instructions with the applicable release.
