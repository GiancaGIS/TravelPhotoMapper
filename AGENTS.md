# Travel Photo Mapper

## Working in this repository

Travel Photo Mapper is a Python desktop application built with PySide6 and Qt WebEngine. Keep application code under `src/travel_photo_mapper/`. Use Python 3.11 or later with the existing virtual environment and run commands from the repository root.

- `main.py` starts Qt. `ui/main_window.py` and `ui/journey_actions.py` coordinate navigation, filters and selection.
- `models/` holds photo data. `services/` handles scanning, caching, saved trips, exports and update checks.
- `ui/album_view.py` and `services/html_album_service.py` share rendering rules in `album_layout.py`. Check both readers when changing album layout.
- Keep Italian and English messages in sync in `i18n.py`. Check both themes and high-DPI rendering for UI changes.

## Local development and tests

- On Windows, run `run_windows.bat`. On macOS or Linux, run `bash run_macos_linux.sh`. These scripts prepare the local environment and start the app.
- With the environment activated, use `python -m pip install -e .` for an editable installation and `python -m travel_photo_mapper` to launch it.
- Run `python -m unittest discover -s tests -v` for the full suite. For a focused run, use a module such as `python -m unittest tests.test_updates`. Qt WebEngine tests need a host that can start Chromium subprocesses.
- Use temporary fixtures and isolated settings in tests. Mock network requests, update checks and external applications. Report any checks that could not run.

## Data and UI invariants

- Preserve original photos. Store edits in the trip session and keep existing saved trips readable. The Qt organization identifier controls local settings and data locations.
- Keep scanning, decoding and export work off the UI thread. Discard stale asynchronous results after a selection, filter or trip change. Keep workers alive until their threads finish.
- Preserve the selection across views using original photo indices. Apply filters to exported photos and cover selection.
- Keep basemap keys in the native OS keyring. Use a mocked store in tests. Never embed credentials in settings, logs, web pages, trip sessions or exports.
- Keep album browsing offline. Honor GPS opt-out, strip EXIF from exported images and exclude private notes, tags and local paths. Escape user text in HTML and JavaScript. Load online export maps only after an explicit click.

## README and screenshots

- Review `README.md` and every embedded image before finishing each change. Keep the English text and visuals in sync with the current app in the same change.
- Check feature descriptions, control names, shortcuts, defaults, setup, release, build and privacy instructions against the implementation. Remove obsolete instructions and references to retired features.
- When a visible workflow changes, recapture the affected screenshots from the running app with English labels, isolated settings and fictional trips. Keep map attribution visible. Exclude private paths, real trip data and personal photos. Review the icon and banner when branding changes.
- Store screenshots under `images/` using stable filenames and descriptive alt text. Preview the rendered README, check relative links and image paths, and look for clipping, missing thumbnails and outdated controls. If a capture cannot be refreshed, report the gap explicitly.

## Releases and privacy

- Keep runtime and build requirements aligned with `requirements-release.lock`. Update `build_tools/decoder.py` and `THIRD_PARTY_NOTICES.md` when changing native dependencies. Verify the SHA-384 hashes of map assets against the pinned versions.
- Run `python build_tools/audit_dependencies.py` before publishing. Review native advisories, licenses and corresponding sources separately. Keep the HEIF decoder test, WebEngine check and excluded-module checks in both release builds.

- Prepare dependency sources with `build_dependency_sources.bat` and verify the ZIP with `-Verify`. Keep the source inventories under `build_tools/third_party/` aligned with release pins and the actual target binaries. Review changed Ubuntu libraries against signed source indexes, including distribution patches. Check the portable tarball with `--linux-bundle` before publishing Linux packages. Reuse an existing ZIP only after verification.
- Edit `[project].version` and `[project].authors` in `pyproject.toml` for release metadata. Keep version changes separate from unrelated work. Use `app_info.py` for runtime values. The author is public and the GitHub repository identifier is independent.
- Build Windows releases through `build_windows.bat`. Keep Windows-specific scripts, the spec and the Inno Setup 7 project under `build_tools/windows/`. Keep the shared launcher, hooks and licenses under `build_tools/`. Use `-SkipDependencies` to reuse the verified release cache offline or `-SkipInstaller` for the standalone executable. Running the spec directly bypasses staging and privacy checks.
- Build Linux packages with `build_linux.bat -Distribution Ubuntu` from Windows or `bash build_tools/linux/build_linux_installer.sh` on Linux. Use `-PrepareOnly` to populate the WSL dependency cache. Keep the virtual environment and package assembly on native Linux storage. Verify all three packages and the SHA-256 manifest in `dist/linux/`. Record the architecture and glibc requirement for releases.
- Keep the temporary build outside the checkout and user profile. Copy only required inputs. Preserve the checks for local paths in PyInstaller archives and the installer before publishing to `dist/`.
- After changes to packaging, build both Windows outputs, check version and publisher metadata, and run the privacy checks. Keep installer identity stable for upgrades.
- Exclude virtual environments, caches, personal photos, local settings, generated reports and release binaries from source changes. Use relative paths in documentation and avoid personal identifiers in logs or fixtures.
