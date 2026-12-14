# Changelog

## 2.0.0

- Render the startup landscape and camera pin from SVG at the display's
  resolution, including during Windows EXE extraction.

- Ask users to accept the MIT License in the interactive Windows installer.

- Store Google Maps and Esri API keys in the operating system keyring.
  Warn when changes can only be kept in the current session.

- Keep loaded tiles visible during map zooms. Add Google Maps and four Esri
  basemaps with separate API keys and provider attribution.

- Keep the route and markers in view when switching saved trips, including
  trips with a selected photo, filters or a GPX track.

- Add a reusable dependency source ZIP for Windows x64 and Ubuntu amd64
  with verified archives, distribution patches, build scripts and checksums.

- Move Windows packaging to `build_tools/windows/` and require Inno Setup 7
  for installer builds. Keep the existing root launcher and options.
- Require Python 3.11 or later and update Pillow, HEIF decoding and Qt WebEngine.
- Verify online map scripts and styles by hash and update MapLibre GL JS.
- Lock release dependencies, audit them with GitHub Actions, build the HEIF
  decoder without x265 and exclude unused Qt plugins. Ship third-party notices.

- Build Debian, AppImage and portable Linux packages from Windows through WSL,
  with offline album checks and a SHA-256 manifest.
- Move the desktop app and test suite to PySide6.
- Add a searchable trip dashboard with responsive cards, rounded covers and
  background image loading. Search and preview covers in the trip manager.
- Open originals directly from compact map cards with sharper previews.
  Adapt the details preview to the display scale.
- Share a panoramic cover, daily photo counts and day navigation between
  the built-in album and HTML exports. Respect filters when choosing a cover.
- Keep scan and export workers alive through cleanup to prevent intermittent
  crashes when switching folders or finishing exports.
- Remove the heatmap overlay and its external Leaflet plugin.
- Start each trip with the timeline collapsed. Use the Timeline tab below
  the map to show or hide playback and zoom controls.
- Consolidate photo browsing into Album. Keep the linked list and details on
  the map, shared filters and three theme options.
- Keep album rows stable while scrolling and reuse recently viewed thumbnails.
- Decode larger images before displaying them and preload adjacent photos.
  New HTML exports support a long edge of up to 3840 pixels.
- Open originals from the album with smooth zoom and pixel-accurate 1:1 viewing.
- Browse a day-by-day HTML album in the app with offline image loading and
  keyboard navigation. Keep portable HTML generation in the Export menu.
- Improve dark mode contrast for buttons, menus, playback and viewer icons.
- Show a theme-aware update notification with the installed version, the new
  release tag and a direct link to GitHub.
- Store favorites, tags, notes and reversible GPS edits in local trip sessions.
  Reopen existing 1.1 sessions and search across filenames, tags and notes.
- Import GPX tracks, view separate segments, and match missing GPS positions
  to EXIF times with a configurable UTC offset and confirmation.
- Add filtered charts for dates, hours, cameras and lenses plus track metrics.
- Decode previews in the background, prioritize visible photos, downsample
  JPEGs early and refresh old EXIF metadata caches once.
- Add VS Code debug profiles for the application and test suite.

## 1.1.0

- Fix local HTML album maps blocked by the standard OSM tile policy by using
  OpenFreeMap vector maps with visible attribution. Restore the map button on
  loading failures and remove the restrictive referrer policy.
- Check for newer stable releases at startup using the official GitHub Releases
  REST API. Show a nonmodal toast with the available version and a release link,
  with numeric version comparison, conditional requests, timeouts, and rate-limit
  handling. Keep up-to-date results and network errors silent.
- Organize application code and bundled icons under `src/travel_photo_mapper`,
  with an installable package and a `python -m travel_photo_mapper` entry point.
- Save named trips and restore their folder, filters, selected photo, timeline
  view, map overlays, and playback speed. Saved sessions update when switching
  folders or closing the application.
- Reopen, rename, remove, and reconnect saved trips whose source folders moved.
- Export the filtered selection to a portable HTML album with optimized JPEGs,
  responsive gallery, keyboard photo navigation, and optional online map.
- Choose whether to include GPS coordinates. Album image copies omit EXIF
  metadata and the generated page omits original filesystem paths.
- Export albums in the background with progress, cancellation, and cleanup on
  failure, preserving existing exports and original images.
- Provide Italian and English text for all new controls and exported albums.
