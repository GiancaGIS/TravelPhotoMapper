# Travel Photo Mapper

<p align="center">
  <img src="src/travel_photo_mapper/assets/travel_photo_mapper.png" width="112" alt="Travel Photo Mapper icon">
</p>

**Travel Photo Mapper** turns a folder of photos into a map and a day-by-day
travel journal. Explore your route, add missing locations and share a portable
album. The app keeps your original photos unchanged.

[GitHub releases](https://github.com/GiancaGIS/TravelPhotoMapper/releases/latest) ·
[Run from source](#quick-start) · [Build for Windows](#build-the-windows-installer) ·
[Build for Linux](#build-for-linux-with-wsl)

![A camera and travel prints beside a route on a paper map](images/travel-photo-mapper-banner.png)

## Start a trip

Choose **New trip** on **Home** or drop a photo folder onto the window.
The app scans subfolders for JPEG, PNG, TIFF, HEIC and HEIF files. It reads
capture times, GPS coordinates, altitude, camera, lens and image dimensions
when available. You can switch between English and Italian and choose the
system, light or dark theme from the toolbar.

**Home** shows up to 12 recent trips. Search by trip name or folder to find
older trips. Select a card to reopen it, or use **Manage trips** to see
the full list. The screenshots below use fictional trips and sample images.

![Home with six saved trips, photo covers, dates and a search field](images/travel-photo-mapper-home.png)

## Explore the map

Select a photo in **Gallery** to locate it on the map. Click a marker to see
a preview with its time and coordinates, then click the preview to open the
original. Nearby markers form clusters. **Route** draws a teal line between
the visible photo locations in time order. Straight lines between shots
approximate the journey. [Import a GPX track](#importing-a-gpx-track) to see
the recorded path.

![Map with the OpenStreetMap selector, a vineyard photo, markers, route and collapsed timeline](images/travel-photo-mapper-overview.png)

- **Timeline** starts collapsed. Open the tab below the map to zoom, pan or
  play through the photos at your chosen speed. Closing the tab pauses playback
  and preserves the selection and zoom.
- **Details** toggles the side panel. Mark a **Favorite**, choose **Use as cover**
  or open **Tags and location** to add tags, a private note or coordinates.
  **Pick on map** lets you select a position and confirm it in the editor.
  Choose **Original** in the editor to undo a location change.
- Search filenames, tags and notes. Filter by day, estimated stage, GPS
  availability or favorites. The selection and filters follow you between
  **Map**, **Album** and **Statistics**.
- **Statistics** groups the filtered photos by day, hour, camera and lens.
  Distances between photos use straight lines. GPX metrics cover the full track.
- **Export** saves the filtered photo locations as GeoJSON or GPX. You can also
  [share an HTML album](#shareable-html-albums) including photos without GPS.

### Choose a basemap

Open the **OpenStreetMap** menu next to **Route** to change the desktop
map. Your markers, route, GPX track and zoom stay in place. During zoom,
the map keeps available tiles on screen while the next level loads.

| Map | What you need |
| --- | --- |
| OpenStreetMap | No key. This is the default at startup. |
| Google Maps | A Google Cloud key with [Map Tiles API and billing enabled](https://developers.google.com/maps/documentation/tile/usage-and-billing). This option displays the road map. |
| Esri · Streets, Night or Outdoor | An ArcGIS key with [Static Basemap Tiles](https://developers.arcgis.com/documentation/mapping-and-location-services/mapping/basemaps/introduction-static-basemap-tiles-service/) access. |
| Esri · Satellite | An ArcGIS key with access to [World Imagery](https://developers.arcgis.com/rest/basemap-styles/service-data/). |

Select a provider to use its saved key or enter a new one. Open **API keys…**
in the same menu to replace a key, or clear its field to delete it. Choose
**Apply** to confirm. Keys are masked and saved separately in your operating
system's credential store. The app always starts with OpenStreetMap and
accesses the keyring only when you choose a provider or manage keys.

![API keys dialog with separate Google Maps and Esri fields and system keyring instructions](images/travel-photo-mapper-api-keys.png)

Windows uses Credential Manager, macOS uses Keychain and Linux needs a
Secret Service provider on the user session bus, such as GNOME Keyring.
If the keyring is unavailable, you can still use a key for the session.
A warning means the previous key may still be stored. Unlock the keyring
and choose **Apply** again to retry the change. The app never writes keys
to settings, saved trips or exported albums.

If a provider rejects a key, the map returns to OpenStreetMap. Check your
permissions, quotas and potential costs before enabling a provider. The
selected provider stays active across trips until you change it or quit.

## Browse the album

**Album** opens an offline journal inside the app. Each day has a heading
and a photo count. Use **Jump to day** on multi-day trips. The journal and
exported albums use the selected trip cover if it passes the filters.
Otherwise they use the first visible photo.

![Album in dark mode with a panoramic cover, Jump to day menu and photos grouped by date](images/travel-photo-mapper-album.png)

Click a photo to enlarge it, use the arrow keys to browse and press **Esc**
to return. The reader loads thumbnails as you scroll and preloads neighboring
previews up to 3840 pixels on the long edge.

Choose **Open original** or double-click a photo in the map gallery to open
the desktop viewer. Zoom with the wheel or **+** and **−**, drag to pan,
press **0** to fit the image, **1** for actual pixels or **F** for full screen.

## Saved trips

Choose **Trips > Save trip** to name your session. Your first edit or GPX
import also saves an unnamed trip under its folder name. The app remembers
the selected photo, cover, favorites, edits, filters, route visibility,
timeline position, zoom and playback speed. Saved sessions update when you
return Home, switch folders or close the app.

Use **Trips > Saved trips** to reopen, rename or remove a trip. Reopening
rescans the source folder and uses cached metadata for unchanged photos.
The gallery restores the saved selection while the map frames the filtered
photo locations and any GPX track. Select a different photo to zoom in.
If the folder moved, select its new location when prompted. Photo selections
and edits use relative paths within the trip. Removing a saved trip leaves
the source photos and caches intact. Trips saved in 1.1 remain readable.

## Importing a GPX track

Open a photo folder and choose **GPX track > Import GPX track** or drop a GPX
file (up to 32 MB, with track segments). The purple line shows the imported
track. The optional teal line connects photos in chronological order. Importing
a new track replaces the current one. The trip stores a copy of the track data.

Choose **Match photos without GPS** and enter the camera's offset from UTC in
minutes (for example 120 for UTC+2). Check the number of matches before confirming.
Matching considers the entire trip and only photos with an EXIF capture time and
no existing position. Track timestamps without an offset are treated as UTC.
Positions are estimated between adjacent timed fixes up to five minutes apart
within one segment. Removing the track keeps confirmed photo positions.
GPX and GeoJSON export continue to use the filtered photo locations.

## Shareable HTML albums

1. Set the desired filters in the gallery.
2. Choose **Export > HTML album**, enter a title, and choose a destination folder.
3. Choose whether to include GPS coordinates and a map, then export.
4. Share the entire generated `album-...` subfolder, or zip it for transfer.
5. The recipient extracts the folder if needed and opens `index.html` in a
   modern browser. The gallery works offline without an app or server.

The album includes all filtered photos. The viewer supports previous and next
buttons, arrow keys and **Esc**. When GPS is enabled and at least one photo
has coordinates, the cover links to a map below the gallery. Select **Load the map**
to download Leaflet, MapLibre and [OpenFreeMap](https://openfreemap.org/quick_start/)
vector tiles based on OpenStreetMap data. The map requires WebGL and an
internet connection. Select a marker to open its photo.

**Before sharing**, review the selected photos and GPS setting. Exported
positions include manual edits and GPX matches. Disabling GPS removes
coordinates and hides the map. Filenames and capture dates remain visible.
Private notes, tags, original paths and EXIF metadata are omitted.

The export creates oriented JPEG copies up to 3840 pixels on the long edge
and thumbnails up to 480 × 360 pixels. Each export uses a fresh folder.
Export again to update a previously shared album with the current layout,
viewer and map loader.

## Quick Start

The startup screen renders a local [vector landscape](src/travel_photo_mapper/assets/splash.svg)
at your display's resolution. It appears during Windows EXE extraction as well
as when running from source and closes when the main window opens.

![Startup screen with a mountain lake, a dotted route and the app version](images/travel-photo-mapper-splash.png)

Use Python 3.11–3.14. Recreate any older Python 3.10 virtual environment
with a supported interpreter. Close the app before upgrading. The platform
launchers check installed runtime versions against [requirements.txt](requirements.txt)
and install missing or outdated packages. To upgrade manually, run
`python -m pip install -e .` followed by
`python build_tools/check_runtime.py --repair-qt` in the project environment.

### Windows

```bat
run_windows.bat
```

The script creates `.venv`, installs the runtime dependencies when necessary,
and launches the application.

### macOS and Linux

```bash
chmod +x run_macos_linux.sh
./run_macos_linux.sh
```

### Manual Setup

```bash
python -m venv .venv
```

Activate the environment for your shell and run the following commands.

```bash
python -m pip install --upgrade pip
python -m pip install -e .
python -m travel_photo_mapper
```

The editable installation makes the package in `src/` available to the
application and tests. Source changes take effect without reinstalling. You can
also launch the installed application with `travel-photo-mapper`.

### VS Code

Open the repository root with the Python Debugger extension installed.
Choose **Travel Photo Mapper** in Run and Debug and press F5. The second profile
launches the unittest suite. Both profiles add `src` to the import path.
On Windows they use the project's `.venv` created by `run_windows.bat`.
On macOS and Linux select the project interpreter in VS Code.

## Check for Updates

At each startup, the app checks for updates in the background. It queries the
public `GiancaGIS/TravelPhotoMapper` repository using GitHub's
official [latest release REST endpoint](https://docs.github.com/en/rest/releases/releases#get-the-latest-release).

```text
GET https://api.github.com/repos/GiancaGIS/TravelPhotoMapper/releases/latest
```

The check runs asynchronously and compares the published release tag with the
installed app version. Tags use Semantic Versioning, for example `1.2.0` or
`v1.2.0`. Version `1.10.0` compares newer than `1.9.0`. Only published stable releases
are considered. Git tags without an associated GitHub release are excluded.
An installed development version newer than the published release is kept.

When an update is available, a toast in the bottom-right corner shows the
installed version and the new release tag. It follows the active theme and stays
visible as you switch views. Select **Open release on GitHub** to read the
release notes and download the setup. Close the toast with **×** or let it
dismiss after 15 seconds. Hovering over it or focusing a button gives you
extra time. The notification appears again at the next startup while a
newer version remains available.
Up-to-date results and connection failures are silent.
The check requires no GitHub account or token. Requests use the API version
`2026-03-10`, a 12-second transfer timeout, and ETag conditional requests for
repeated checks during the same session. GitHub rate limits suspend further
requests according to its retry headers.


## Build the Windows Installer

Edit only `version` and `authors` under `[project]` in `pyproject.toml` for a new
release. Use a three-part version such as `MAJOR.MINOR.PATCH` and a `name` for
each author. Restart the app to see both values in the tooltip over the app name. Rebuild
to update the bundled app, Windows file properties and installer filename.
The installer reads the version and publisher from the executable it packages.

The root launcher forwards all options to
[`build_tools/windows/build_windows_installer.bat`](build_tools/windows/build_windows_installer.bat).
That folder also contains the Python build script, PyInstaller spec and
[Inno Setup project](build_tools/windows/TravelPhotoMapper.iss).

Prepare the project environment with `run_windows.bat`. Install Visual Studio
Build Tools with the **Desktop development with C++** workload and Windows SDK,
plus [Inno Setup 7](https://jrsoftware.org/isdl.php) for the installer. The
build checks the compiler version in the standard installation folders and
on `PATH`. Run the following command from the repository root to create both
the executable and the installer.

```bat
build_windows.bat
```

The build writes both files under `dist/`.

```text
dist\TravelPhotoMapper.exe
dist\installer\TravelPhotoMapper-Setup-<version>.exe
```

The setup wizard supports two installation modes:

- **Current user:** installs under the user's local Programs directory in
  `AppData` and does not require administrator privileges.
- **All users:** installs under `Program Files` and requests elevation through
  Windows UAC.

In the interactive Windows installer, review the [MIT License](LICENSE) and
select **I accept the agreement** to enable **Next**. The controls follow the
installer language. The original license text is in English.

![Windows setup showing the MIT License and Next disabled until acceptance](images/travel-photo-mapper-license.png)

For unattended deployments, select the mode with `/CURRENTUSER` or `/ALLUSERS`.

To build only the standalone executable without Inno Setup, skip the installer.

```bat
build_windows.bat -SkipInstaller
```

The first build downloads CPython 3.14.11 x64 from NuGet, its matching Tcl/Tk
component from python.org, the pinned wheels and HEIF sources. Windows Installer
extracts Tcl/Tk into the temporary build folder for the splash screen shown
during EXE extraction. The build verifies SHA-256 digests and caches inputs under
`build/wheel-cache/`. To rebuild without downloading dependencies, use the
following command after a successful online build.

```bat
build_windows.bat -SkipDependencies
```

Both switches can be combined.

### Build privacy

Run the batch file to build the release. It stages the application, Python
and dependencies under a unique `%ProgramData%\TPM-*` directory. This needs
write access there and enough free space for the temporary copy. PyInstaller
and Inno Setup run from this directory with temporary profile and cache paths.
The directory is removed on normal completion and on handled build errors.

Before copying outputs to `dist/`, the build checks local path markers in
PyInstaller reports, binaries, unpacked Python modules and the standard library
archive. The installer stores the already compressed executable unchanged so
the build can verify its contents byte for byte. A failed check stops publication.
Only distribute the newly built EXE and installer. Old reports under `build/`
may contain absolute paths from previous builds.

The release includes the public version and author from `pyproject.toml`.
The checks target local build identifiers. Third-party binaries can retain
their vendors' debug paths. Review release inputs for secrets separately.

## Build for Linux with WSL

On Windows, run the launcher from PowerShell in the repository root. It uses
the WSL distribution named `Ubuntu` by default, even if another distribution
is selected in Windows.

```powershell
.\build_linux.bat
```

Use `wsl.exe --list --verbose` to find the exact distribution name.
To prepare the dependency cache first, then build with a specific distribution,
run the following commands.

```powershell
.\build_linux.bat -Distribution Ubuntu -PrepareOnly
.\build_linux.bat -Distribution Ubuntu
```

The same entry point is available as `build_tools\linux\build_linux_installer.bat`.
On native Linux, run `bash build_tools/linux/build_linux_installer.sh` as a
regular user. The shell script accepts `--prepare-only` and uses `python3`
unless you set `TPM_LINUX_PYTHON` to another Linux interpreter.

### Linux prerequisites

Use WSL 2 with a glibc-based distribution, Python 3.11–3.14 with venv and
a shared Python library, and the system libraries required by Qt WebEngine.
On Ubuntu 26.04, the following command installs the main prerequisites.
Run it inside Ubuntu if needed. The build itself uses no sudo or Docker.

```bash
sudo apt install python3-venv python3-dev build-essential binutils curl dpkg rsync squashfs-tools util-linux \
  libgl1 libegl1 libx11-xcb1 libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4 \
  libxcb-keysyms1 libxcb-render-util0 libxcb-xkb1 libnss3 libnspr4 libgbm1 \
  libasound2t64 libdbus-1-3 libfontconfig1 libxcomposite1 libxdamage1 libxrandr2 \
  libxtst6 libxfixes3 libdrm2
```

The first run downloads the locked wheels, HEIF sources and pinned
[AppImage runtime](https://github.com/AppImage/type2-runtime/releases/tag/20251108).
It verifies download hashes and caches the inputs under
`~/.cache/travel-photo-mapper/linux` or the equivalent XDG cache directory.
Each build uses a fresh Linux virtual environment under `/var/tmp` and leaves
the Windows `.venv` untouched. Logs go to `build/linux-wsl-prepare.log` and
`build/linux-wsl-build.log`.

### Linux packages

The build uses the version and public author in `pyproject.toml`, scans the
frozen files for private build paths, and tests the offline album in Qt
WebEngine. It verifies the extracted packages before copying them to
`dist/linux/`. For a build on x86-64, expect these files.

| File | How to use it on Linux |
| --- | --- |
| `travel-photo-mapper_<version>_amd64.deb` | Install with `sudo apt install ./travel-photo-mapper_<version>_amd64.deb`. Launch from the desktop menu or run `travel-photo-mapper`. |
| `TravelPhotoMapper-<version>-linux-x86_64.AppImage` | Make it executable with `chmod +x` and run it. Set `APPIMAGE_EXTRACT_AND_RUN=1` if FUSE is unavailable. |
| `TravelPhotoMapper-<version>-linux-x86_64.tar.gz` | Extract the whole directory and run `./TravelPhotoMapper/TravelPhotoMapper`. |
| `TravelPhotoMapper-<version>-linux-x86_64-SHA256SUMS.txt` | Run `sha256sum -c` with this file from the directory containing all three packages. |

Replace `<version>` with the actual release version. The build targets the
distribution's CPU architecture. All formats depend on compatible system
libraries. The tested Ubuntu 26.04 x86-64 build requires glibc 2.43 or newer.
For older targets, build and test in a compatible WSL distribution.

## Local Data and Privacy

Travel Photo Mapper never writes metadata into the original photos. The SQLite
catalog and generated thumbnails are stored in the per-user application data
directory returned by Qt's `QStandardPaths.AppDataLocation`.

Cached entries are validated using the file path, size, and modification time,
so unchanged photos do not need to be analyzed again.

Named trip sessions are stored separately in `saved_trips.sqlite` in the same
application data directory. They reference the source photos rather than copying
them. The source folder must remain available to reopen a trip.

## Network Access

The desktop map loads Leaflet and its marker-clustering plugin from
`unpkg.com` and starts with tiles from `tile.openstreetmap.org`. Tile requests
reveal the area in view and your IP address to the provider. When you
[choose a basemap](#choose-a-basemap), the app sends the corresponding key
over HTTPS to Google or Esri. Google receives the map bounds, zoom, language
and system region for the road map and its attribution. See the
[Google Maps terms](https://www.google.com/help/terms_maps/),
[Google privacy policy](https://policies.google.com/privacy) and
[Esri privacy statement](https://www.esri.com/en-us/privacy/overview).

Photo scanning, metadata extraction,
thumbnail generation, caching, filtering, and the photo viewer operate locally.
Exported HTML albums only access the network after the recipient clicks
**Load the map**. The photo gallery and viewer remain local.
Album maps load their libraries from `unpkg.com` and their basemap from
`tiles.openfreemap.org`. Loading errors restore the map button so you can retry.
The update checker contacts `api.github.com` once at each application startup.
It sends the app name and version in its User-Agent header. Photo files, paths,
and saved trips stay on the computer. The result can open the release page on
`github.com` in your browser when you click the toast's release button.

## Dependency security

Release builds install [locked wheels](requirements-release.lock) with pip hash
verification. They compile pillow-heif, libheif and libde265 from
[verified sources](build_tools/decoder.py) and test HEIC decoding without
the x265 encoder. Ordinary development installs can still use the upstream
pillow-heif wheel. Avoid redistributing a development environment.

The build checks the packaged Qt modules, WebEngine patch level and notices.
The desktop map and new HTML exports verify SHA-384 hashes before loading
remote scripts or styles. Re-export older albums to use the updated map code.

Run `python build_tools/audit_dependencies.py` to check the pinned Python and
npm versions against OSV and verify the remote assets. This requires internet
access. [GitHub Actions](.github/workflows/dependency-audit.yml) runs the same
audit on pushes, pull requests, weekly and on demand. Check native libraries
and operating system security updates separately before publishing.

## Dependency source archive

After building the release packages, use Python 3.11 or later to prepare
one source ZIP for Windows x64 and Ubuntu 26.04 amd64. Run from Windows
or use `python3 build_tools/third_party/build_dependency_sources.py` on Linux.

```powershell
.\build_dependency_sources.bat
.\build_dependency_sources.bat -Offline
.\build_dependency_sources.bat -Verify
```

The first command downloads missing source files and verifies their SHA-256
hashes. Allow about 4 GiB for the cache and ZIP together. The second command
uses only local inputs. The third checks the existing ZIP, every entry and
the sidecar checksum without downloading or writing files. On Linux use
`--offline` or `--verify`. The caches are `build/dependency-sources/` and
`build/wheel-cache/`.

The tool compares the top-level Ubuntu shared libraries in the current
portable x86-64 package with the [Ubuntu inventory](build_tools/third_party/ubuntu-26.04-amd64.json).
Without that package it reports a skipped comparison. Pass
`--linux-bundle <path-to-tar.gz>` to require this check. Review the
[upstream versions and hashes](build_tools/third_party/sources.json) and
the Ubuntu inventory whenever the dependencies or build host change.

Publish `dist/sources/TravelPhotoMapper-ThirdPartySources-<id>.zip` and its
`.zip.sha256` file alongside the release, or link directly to the same
hosted files from each matching release. Keep the matching application
source tag available. This command never uploads files. The ID depends on
the sources, manifests, license files and build instructions. A version
bump alone reuses the verified archive. If verification fails, set the
damaged pair aside before rebuilding.

The ZIP contains Qt, PySide, Shiboken, WebEngine with Chromium, the HEIF
decoder stack, Ubuntu source packages and patches, and other listed inputs.
See the [rebuild instructions](build_tools/third_party/BUILD_INSTRUCTIONS.md).
Before publication, review bundled components and licenses separately,
including GNU Readline (GPL-3.0-or-later) in the reference Linux build.
Recheck vendor wheels, local patches and any other target platform.

## Project Structure

```text
src/travel_photo_mapper/ Application package
  __main__.py            Module entry point (python -m travel_photo_mapper)
  main.py                Qt application startup
  app_info.py            Application identity and release metadata loader
  i18n.py                Italian and English translations
  models/                Photo data model
  services/              Scanning, EXIF, cache, thumbnails, trips, and exports
  ui/                    Windows, map, timeline, and photo viewer
  assets/                Application icons and vector startup artwork
pyproject.toml           Version, authors, package metadata and launcher
images/                  README banner and screenshots
build_tools/             Shared launcher, HEIF decoder, hooks, licenses and checks
build_tools/windows/     Windows build scripts, PyInstaller spec and Inno Setup 7 project
build_tools/linux/       WSL launcher and Linux packaging
build_tools/third_party/ Source archive builder, inventories and rebuild instructions
tests/                   Unit and UI logic tests
```

## Tests

After the editable installation, run the suite from the project root.

```bash
python -m unittest discover -s tests -v
```

The test suite covers translations, EXIF parsing, persistent caching, trip-stage
generation, filtered exports, map interactions, timeline behavior, original
image loading, and scan cancellation.
It also covers saved-trip persistence and restoration, HTML album portability,
metadata removal, GPS opt-out, export cancellation, and offline HTML interactions
using Qt WebEngine. Renderer tests require an environment that can launch Qt's
Chromium subprocess.
Update tests cover version comparisons, the API request, conditional requests,
rate limits, network failures, cancellation, startup checks, and update toasts without
depending on live GitHub responses. The suite also checks README images and
Windows and Linux packaging safeguards.


## License

Travel Photo Mapper's own code is distributed under the [MIT License](LICENSE).
See [third-party notices](THIRD_PARTY_NOTICES.md) for the licenses and source
links of the bundled components. Provide the [corresponding sources](#dependency-source-archive) with
each release. The Windows installer places the notices in `notices/`. Linux
packages include them in `_internal/notices/`. To extract them from the
standalone Windows executable, choose a new destination directory. Set
`PYINSTALLER_SUPPRESS_SPLASH_SCREEN=1` in the environment to hide the startup
screen during command-line checks and license extraction.

```powershell
.\TravelPhotoMapper.exe --licenses .\TravelPhotoMapper-licenses
```

## Disclaimer

The software is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
