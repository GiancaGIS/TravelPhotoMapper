# Third-party notices for Travel Photo Mapper

The MIT license in LICENSE covers the project code. The following components
retain their own copyright and license terms. Keep this directory with any
redistributed copies. The release scripts copy the collected license texts
and additional notices into the packaged notices directory.

## Desktop application

- [Qt for Python and Shiboken](https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.12.1)
  6.12.1 and Qt 6.12.1, copyright The Qt Company Ltd and contributors.
  The release uses the LGPLv3 option for the included libraries.
  [Qt sources](https://download.qt.io/official_releases/qt/6.12/6.12.1/submodules/)
  and [third-party credits](https://doc.qt.io/qt-6/licenses-used-in-qt.html).
- [Qt WebEngine](https://doc.qt.io/qtwebengine/qtwebengine-licensing.html)
  6.140.0 includes Chromium, copyright The Chromium Authors and contributors.
  Its Qt portions are available under LGPLv3. Chromium includes separately
  licensed code, including LGPLv2.1 components. See the linked license index,
  the bundled Chromium BSD notice and the
  [WebEngine sources](https://code.qt.io/cgit/qt/qtwebengine.git/).
- [CPython](https://docs.python.org/3/license.html) is distributed under
  PSF License Version 2 and additional terms. OpenSSL 3 uses Apache-2.0.
  [Pillow](https://github.com/python-pillow/Pillow/tree/13.0.0) 13.0.0
  uses MIT-CMU. Its LICENSE includes third-party codec notices.
- The [pillow-heif source](https://pypi.org/project/pillow-heif/1.9.0/#files)
  1.9.0 uses BSD-3-Clause. These release packages build the extension from
  source with [libheif 1.23.7](https://github.com/strukturag/libheif/tree/v1.23.7)
  and [libde265 1.1.3](https://github.com/strukturag/libde265/tree/v1.1.3)
  under LGPLv3. The release build disables x265 and external codec plugins.
  Installing a prebuilt pillow-heif wheel separately can introduce GPLv2 terms.
- [PyInstaller](https://pyinstaller.org/en/stable/license.html) uses GPLv2
  or later with its bundling exception. The community runtime hooks use
  Apache-2.0. Packaging is available under Apache-2.0 or BSD-2-Clause and
  setuptools under MIT. The Linux AppImage includes the MIT-licensed
  [type2 runtime](https://github.com/AppImage/type2-runtime/tree/20251108).
  Windows may include Microsoft Visual C++ runtime redistributables.
- The Windows startup screen uses the Python Software Foundation's Tcl/Tk
  9.0.5 runtime, including zlib and LibTomMath. See the bundled tcl.txt
  and tk.txt license notices and the corresponding
  [Tcl](https://github.com/python/cpython-source-deps/tree/tcl-9.0.5.0)
  and [Tk](https://github.com/python/cpython-source-deps/tree/tk-9.0.5.0)
  source trees.

## System credential storage

- [keyring](https://pypi.org/project/keyring/) uses the MIT license, as do
  jaraco.classes, jaraco.context, jaraco.functools, more-itertools,
  Jeepney, zipp and backports.tarfile. Windows uses pywin32-ctypes under
  BSD-3-Clause.
- Linux SecretStorage and pycparser use BSD-3-Clause. Cryptography offers
  Apache-2.0 or BSD-3-Clause and cffi uses MIT-0.
- Python 3.11 builds also use importlib-metadata and lazy-importer under
  Apache-2.0. See the bundled license files for the installed components.

## Online maps

The desktop and exported maps request the following files from unpkg.
Leaflet 1.9.4 is [BSD-2-Clause](https://github.com/Leaflet/Leaflet/blob/v1.9.4/LICENSE).
Leaflet.markercluster 1.5.3 is [MIT](https://github.com/Leaflet/Leaflet.markercluster/blob/v1.5.3/MIT-LICENCE.txt).
MapLibre GL JS 5.24.1 is [BSD-3-Clause](https://github.com/maplibre/maplibre-gl-js/blob/v5.24.1/LICENSE.txt).
The MapLibre GL Leaflet adapter 0.1.4 uses ISC.
Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
under ODbL. The album also uses OpenFreeMap and OpenMapTiles.

## Replacing libraries and rebuilding

Users may modify the LGPL libraries and reverse engineer the application to
debug those modifications. Preserve these rights when redistributing.
On Linux, extract the portable package and replace the corresponding shared
libraries under `_internal` with ABI-compatible versions. For the Windows
one-file executable, rebuild from the corresponding
[project sources](https://github.com/GiancaGIS/TravelPhotoMapper) and
`requirements-release.lock`. Replace the relevant Qt wheel and its hash with
your own build, or adjust the source and hash in `build_tools/decoder.py`.
Use `build_windows.bat -SkipInstaller` or the Linux build instructions in
the README. Keep the matching sources and build scripts available alongside
each binary release. Upstream links identify the components and do not
replace the distributor's obligation to provide corresponding sources.
