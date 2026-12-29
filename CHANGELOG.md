# Changelog

## 0.71.5

- **Color label works in the Details list again**, now as a highlighter behind the name (files and sequences; folders keep it on their icon). The background of the Color filters is visible there too.
- **Notes on files and folders**: right click › Notes, below Color label. To render, Rendered, Re-render, WIP, For review, Sent, Fix, CBB, OK, Final, Hold, Old; several at once, on one item or on the whole selection. They show as gray outlined pills in the list and on the thumbnails. New note… adds one; Edit notes… renames, sorts and deletes. The files are not touched, and notes follow them when they are renamed or moved from the app.

## 0.71.4

- **Show render time**: right click on a sequence, below «Show frames as separate files». Total time and average per frame, with the slowest and fastest frames; nothing is calculated until you click it. It uses the render time stored in the EXRs when they have it, otherwise the dates of the files. Long pauses are left out and shown apart, and it says so when several machines rendered or when the dates look like those of a copy.

## 0.71.3

- **Task on workspace pins**: right click › Task (Plate, References, Matchmove, Roto, Model, FX, Comp…). The pin shows it in short, in gray, next to the status; the full name is in the tooltip. The list and the short names are edited in Settings › Pipeline.

## 0.71.2

- Folders where at least half of the files are videos open in Large icons, like folders with images or sequences already did. A folder where you chose a view keeps it.

## 0.71.1

- **Folders with thousands of files no longer freeze the window.** Sorting is done once, over the whole list, and the selection is read by ranges. With 10,000 files (test machine): open 6.3 s → 0.3 s, sort by size 1.8 s → 0.1 s, select all 9.6 s → 0.15 s.
- **Safe copy and move.** Every file is written under a temporary name and takes its real name only when it is complete. Cancelling, or losing the network, while replacing a file no longer deletes or damages the one that was already there.
- **Undo (Ctrl+Z)** for rename (sequences too), change extension, move, copy and new folder; also in the right-click menu. It never overwrites: what can't go back is left where it is and listed. Copies edited afterwards are kept. Replaced and permanently deleted files can't be undone; Ctrl+Z after Del offers to open the Recycle Bin. The history (50 steps) lasts until the app is closed.
- **Several files copied at once** (4; Settings › General): faster with sequences on a NAS or an SSD. A local hard disk still copies one at a time, and so do files over 256 MB. The progress window shows the speed.
- **Verified copy**: right click › Paste and verify, or always (Settings › General). Reads each copy back and compares it (SHA-256) before giving it its name; a move only removes the original after that.
- **Create for review** (right click): **MP4 video** from a sequence — frame rate, range, size, quality, name and frame number — with the same colors as the previews; missing frames hold the previous one and say so in red. **Contact sheet** (JPG / PNG) from a sequence, a video or several items.
- A rename that fails halfway puts every file back to its original name.
- Closing the app during a copy asks first.

## 0.70.8

- **Version badge**: in the grid, files and sequences with a version in their name (`v1`, `v01`, `v001`…) show it at the bottom right of the thumbnail. Comparisons show both (`v001 vs v002`); with several versions in the name, the last one. While scrubbing, the percentage or frame number moves to its left.

## 0.70.7

- **Lighting tasks get a `lightrig` folder**: the default 3D template (and Settings › Pipeline ▸ Load example) now creates `8_lighting/1_projects/textures, hdri, lightrig, import, refs, cache`. Light Rig in the 3ds Max Studio Toolbar keeps each shot's lighting setup there, so it stays with the shot.
- **New task folders** in the default 3D template and the example (tasks themselves unchanged): `1_matchmove` footage, scan, undistort, import · `2_model` textures, import, refs · `3_retopo` none · `4_rigging` import · `5_shaders` textures, refs · `6_animation` cache, import · `7_fx` textures, cache · `8_lighting` textures, hdri, lightrig, import, refs, cache.
- A pipeline you already set up keeps its folders and only gets `lightrig` added once to every task with *light* in its name (after `hdri`). Nothing else changes, and you can remove it in Settings › Pipeline.

## 0.70.6

- Delete confirmations (Del on a network drive and Shift+Del, delete permanently) now have **Delete** preselected, so Enter deletes right away. Esc still cancels.

## 0.70.5

- Folders and files are now hidden exactly like in Windows' File Explorer (with «Hidden items» off): only what is marked **Hidden**. A folder that is only marked «System» (common in copies from backups, other drives or a NAS) and names starting with a dot (`.nuke`, `.git`) or `$` are shown now — before they were missing from the list and the folder tree.
- An item that can't be read (no permission, broken link, cloud file not downloaded) is listed anyway instead of silently disappearing.
- NAS and system leftovers (`@eaDir`, `#recycle`, `$RECYCLE.BIN`, `System Volume Information`, `desktop.ini`, `Thumbs.db`) stay hidden as before; «Hidden items» shows them.
- New **Settings › General › Hidden items**: what is hidden while «Hidden items» is off — items marked Hidden by Windows (on), items marked System (off), names starting with a dot (off) and an **Always hide** list of names or patterns (`*`, `?`) that starts with the NAS leftovers above. Turning on System and dot brings back the old behaviour; add `_old` or `*.tmp` to hide your own. It applies to the list, the folder tree and Hover Box.

## 0.70.4

- The factory departments now have the same task folders as Load example: 1_matchmove textures, import, footage · 6_animation cache · 8_lighting textures, hdri, import, refs, cache (also what the **Defaults** button puts back).
- An install already in use keeps the departments and plates folder it had: they are written into its settings once.

## 0.70.3

- Settings › Pipeline ▸ **Load example** now fills the whole page with a ready-made studio setup: root `T:`, prefix `VFX-`, Sequence `[0-9]*` / not `3D, SOURCE, FOOTAGE, AUDIO, RENDER`, Shots `{project}_*` / not `_*`, departments 3D · DMP · Comp with their tasks and folders, plates `_input`, references `_input/refs` and the dropdown options. The same setup as the Studio Toolbars' Load example.
- New installs put the plates straight in `_input` (no `plates` subfolder) and have no references folder; settings already saved keep theirs.

## 0.70.2

- Pipeline: nothing is filtered by default — no project prefix (every folder in the root is a project) and every Sequence / Episode and Shot folder listed — so a studio with another layout always sees all its folders. The old defaults (`VFX-`, `[0-9]*`, `3D, SOURCE, FOOTAGE, AUDIO, RENDER`, `{project}_*`) are now grey examples in the empty fields, and **Load example** (Settings ▸ Pipeline) fills them in one click. Settings already saved keep their values (VFX Explorer saves every setting, so an existing install doesn't change). Same defaults as the Studio Toolbars.
- With no prefix, the project of a path is the folder right under the root; `$RECYCLE.BIN`, `System Volume Information` and `.` folders are never projects.

## 0.70.1

- HEIC / HEIF thumbnails are much faster: the app now reads the small preview the file already carries (iPhones and most cameras store a 320 px one) instead of decoding the full 12 MP photo. About 0.01 s per thumbnail instead of ~1 s. Files without that preview are still decoded in full, as before.
- Full-size HEIC decoding (preview, hover, viewer) uses more CPU threads: iPhone photos are stored as 512 px tiles that are decoded in parallel.
- Status bar laid out like Windows: item count │ selection │ on the left, with gray dividers. The selection reads «1 item selected  2.7 MB» / «10 items selected  24.2 MB» (no size when folders are selected), and the file name is no longer repeated there. Counts use singular when there is one («1 folder»).

## 0.70.0

- HEIC / HEIF photos (iPhone and other phones) now have thumbnails, a preview in Details and the hover enlarge, and open in the VFX Library viewer. They are shown upright, using the photo's orientation.
- They don't need the HEIF / HEVC extensions from the Microsoft Store (they also work on Windows LTSC): the app includes pi-heif, with libheif and the libde265 decoder. Their licenses are in the `licenses` folder.
- The decoder loads with the first HEIC, so it adds nothing to startup.
- New file type filter: HEIF / HEIC.

## 0.69.3

- The address bar now keeps folder names whole and puts earlier folders in a clickable ellipsis menu when space runs out.
- The horizontal Pipeline bar makes better use of the space inside each field so Seq / Ep and Dept stay readable in narrower windows.

## 0.69.2

- Fixed a crash in Hover Box when a folder refresh or sort invalidated the item under the pointer before the delayed preview opened.

## 0.69.1

- Fixed cut and paste in grouped views and kept automatic refresh from bringing back stale network folder listings.
- File transfers show progress during preparation and count items for same-drive moves. Large sequences send fewer UI updates.
- WinRAR, 7-Zip and Bandizip now use their native progress windows. VFX Explorer refreshes the affected folders when the process exits.

## 0.69.0

- File Explorer Workspace Pins: right click › Status and › % done, under the folder color.
- Statuses: Not started, Waiting, In progress, Review, Retake, On hold, Approved and Delivered, each with its own color.
- % done goes in steps of 0 / 25 / 50 / 75 / 100. Approved and Delivered set 100 % by themselves.
- The pin shows the status as a small label and the progress as a thin bar under its name. A pin without them looks as before. They are saved in the workspace.
- Paste on network folders (NAS): what you paste or move shows up right away. Windows keeps the listing of a network folder for a few seconds, so the new files could take up to 10 s to appear. The app now checks only the pasted names one by one. Nothing else is read again and there is no extra polling.

## 0.68.1

- Details view: selection rectangle like Windows 11. Dragging from the name (or from rows already selected) moves the files; dragging from the rest of a row or from the empty area draws a visible rectangle and selects the rows it covers. It scrolls by itself at the edges, and Ctrl adds to the selection.
- Details view: clicking the empty area deselects; double click anywhere on a row opens it.

## 0.68.0

- Pipeline works with any studio's naming. Sequence / Episode lists every folder inside the project and Shot lists every folder inside the sequence/episode (`EP01`, `SQ010`, `shot 01`, `SH010`…). Before, sequences had to start with a number and shots with `PROJECT_`.
- Settings › Pipeline has new Sequence / Episode and Shots sections. «Only folders like» narrows each list with comma-separated patterns (`*`, `?`, `[0-9]`, `{project}`) and is empty by default, so every folder is listed. «Not sequences» and «Not shots» hide folders by name or pattern. New defaults hide folders starting with `_`. To keep the previous Wanka behavior, use `[0-9]*` for sequences and `{project}_*` for shots.
- Opening a pipeline dropdown now re-reads its folder, so a folder you just created, renamed or deleted shows up right away without switching project. Your current selection stays.
- The dropdown is labeled «Seq / Ep» (and «Seq / Episode» in the left pane).

## 0.67.5

- Faster cold startup: prioritizes OpenBLAS and other native NumPy/OpenImageIO libraries in a background, read-only prefetch; no antivirus exclusions required.
- Reduces work before the first usable window, including deferred PDF/hover initialization and redundant workspace/config writes. Image decoding and NAS safeguards remain available.
- DirectWrite is the default for new configurations; GDI remains selectable and existing saved preferences are respected. Advanced shows the font engine selection for the current session.
- Settings stays within the monitor's usable area, with scrolling for oversized pages on smaller displays.
- Windows startup, NAS, image decoding and portable-update regression tests passed on the release candidate.

## 0.67.4-startup-beta13

- Includes the approved 0.67.4 application icon (no other functional changes from stable).
- Keep priority prefetch and use DirectWrite (Qt default) for new configurations; existing saved GDI preferences remain respected. Advanced shows the startup selection separately from the next-start preference, including environment overrides.
- Settings opens centered on the parent window and is constrained to the monitor's available area. Oversized pages scroll on smaller screens while the footer remains accessible.
- Added geometry and font-selection regression checks. No changes to NAS, image decoding or thumbnail logic.

## 0.67.4

- Refined app logo: larger folder silhouette aligned with Windows Explorer, raised tab shoulder, rounded filled play and thinner strokes matching 3D Lite Fast. Same geometry for the window, taskbar and executable (16–256 px); no functional changes.

## 0.67.3

- App logo: the gold frame is now a folder (tab at the top left, rounded corners) and the cross is a filled gold play. Cyan viewer corners and transparent background as before. Same drawing for the window, the taskbar and `VFXExplorer.exe` (16–256 px).

## 0.67.2-startup-beta12

- Experimental branch from beta11. Native-library prefetch now offers priority (OpenBLAS, NumPy core, OpenImageIO/EXR first), legacy (exact beta11 order), selective (only those candidate libraries) and off. All libraries remain packaged and imported normally; no change to thumbnail, NAS, decoding or UI code.
- `--startup-prefetch=priority|legacy|selective|off` selects the strategy; the old `--startup-no-prefetch` still works. Default is priority for this experiment. Logs show the plan size and first file.
- CI measures all four modes with GDI plus priority/selective with DirectWrite. Real antivirus and cold-boot tests still required before choosing defaults.

## 0.67.2-startup-beta11

- Experimental branch from beta10: `--startup-no-prefetch` disables only the background read of native libraries for A/B tests. Default startup still prefetches, with no changes to imports, UI, NAS or image decoding.
- `--startup-timing` records per-file prefetch stat/open/read times, size, status and any pending operation without waiting for the thread. `--startup-measure` records the mode and uptime without a profiler. These times are not exclusive antivirus or DLL-loader times.
- Windows CI exercises both modes and compares unprofiled warm startup; real cold antivirus A/B remains pending.

## 0.67.2-startup-beta10

- Same startup work as beta9, updated with main: new app logo (01B).
- Settings › Advanced › Text rendering: GDI (default, faster cold start) or DirectWrite (Qt's default). Takes effect on the next start.

## 0.67.2-startup-beta9

- Cold start: Windows GDI font engine (passed to Qt as an argument, not inherited by ffmpeg or other programs). With Qt's default DirectWrite the first font lookup after a reboot cost ~0.4 s. VFX_FONT_ENGINE=directwrite goes back to it.
- The Consolas style of the library viewer counter and the text preview is applied the first time they are shown, so the font is not loaded at startup (~0.2 s cold).
- startup.log shows which font engine was used.

## 0.67.2-startup-beta8

- Back to the system Consolas for monospaced text (beta7 reverted): the bundled Cascadia Mono only moved a one-time ~0.4 s Windows font-system cost to the UI font lookup instead of removing it.

## 0.67.2-startup-beta7

- (Reverted in beta8.) Bundled Cascadia Mono instead of the system Consolas.

## 0.67.2-startup-beta6

- Cold start: the monospaced font (Consolas, used by the library viewer label, hover and console) is loaded right after the UI font, while the background thread is still reading the NumPy/OpenImageIO libraries, instead of while building the VFX Library page (~0.4 s on a cold boot). Own line in startup.log.

## 0.67.2-startup-beta5

- Cold start: the VFX Library filter bar used two characters that Segoe UI does not have (fullwidth «＋» and «✕»), which made Qt search other system fonts while building the window (0.24–0.38 s on a cold boot). Now «+» and «× Clear». --startup-timing logs any startup-window character outside the UI font, and Windows CI fails if there is one.

## 0.67.2-startup-beta4

- Cold start: a background thread reads the NumPy/OpenImageIO native libraries from disk while Qt, the app and the fonts start, so their import no longer waits on the disk/antivirus. Read-only; nothing is loaded early.
- The UI font (and its bold/small metrics) is resolved right after QApplication, overlapping that read, instead of during the theme and the first widgets.
- --startup-timing also logs what the prefetch read.

## 0.67.2-startup-beta3

- Diagnostics only: startup.log splits the theme step (style, font lookup, font, palette, stylesheet); --startup-timing profiles from QApplication to first paint (cumulative and self time) and logs system uptime to confirm a cold boot. No behavior change.

## 0.67.2-startup-beta2

- Startup: pick the UI font by asking only for the 5 candidate families instead of loading the whole system font list (QFontDatabase.families() was ~0.4 s on a machine with many fonts). Same font as before; CI checks it against the full list.

## 0.67.2-startup-beta

- Experimental startup branch based on 0.67.1. Load PDFium on first PDF, skip unchanged workspace config writes, and profile Qt stack construction.
- Restore saved tabs without an unnecessary initial folder load; remove duplicate sidebar refresh; instantiate hover preview UI on first enabled mouse move.
- Keep NumPy/OpenImageIO eager and preserve current theme, icon, updater, thumbnail scheduling, NAS handling and layouts.
- CI on this branch adds an unprofiled A/B startup run against the v0.67.1 release on the same runner (warm caches, not a cold boot).
- Cold Windows A/B validation pending. No release from this branch.

## 0.67.1

- New app icon: two folders, the front one with a blue viewfinder and a play button, the back one with the blue drawer peeking out under a soft shadow. Same drawing for the window, the taskbar and `VFXExplorer.exe`.
- `scripts/make_app_icon.py` regenerates `assets/icon.ico` (16–256 px, each size drawn on its own) and `assets/icon.png` from the code.

## 0.67.0

- Auto update: "Check for updates…" and "Check for updates automatically" (off by default) in the ••• menu.
- The window shows the installed and available versions, the download size and the release notes, with Update & Restart / Later.
- The automatic check runs 15 s after opening, at most once a day, in its own thread. With no internet nothing happens.
- The ZIP is downloaded to `VFXExplorer_data\update`. Its size and SHA-256 are checked, and every entry is validated (no path traversal, links or unexpected files) before anything is touched.
- VFX Explorer closes and the new version replaces only the package (`VFXExplorer.exe`, `_internal`, `bin`, `licenses`, `README.md`). `VFXExplorer_data` and any other file in the folder stay as they are.
- The previous version is kept in `VFXExplorer_data\update\previous`. If a file is locked, the copy fails or the new version doesn't start, the previous version is put back.
- A workspace saved without its layout no longer stops the window from opening.
- Versions before 0.67.0 don't have the updater: update to 0.67.0 by hand once, and the next versions can be installed from the app.

## 0.66.2

- Quick access and Workspace Pins (File Explorer and VFX Library): only the entry of the current folder stays selected, in both directions.
- VFX Library Workspace Pins: the arrow keys move through the pins again.
- Clicking the empty area of Quick access or Workspace Pins makes the selected entry dimmer.
- File Explorer trees: renaming a folder, or the name shown for a Quick access entry or pin, is done on the text itself (F2 or right click), like Quick access. No dialog.

## 0.66.1

- Image viewer: PhotoLiteFast is also found in a folder next to VFX Explorer's folder (for example `Portable\VFXExplorer` and `Portable\PhotoLiteFast`), not only inside it. VFX Explorer's own folder still comes first.

## 0.66.0

- File Explorer folder trees: Rename… (right click or F2) renames the folder. A pane that was inside it follows it to the new name.
- Windows-style tree: F2 on a Quick access entry or a Workspace Pin changes the name shown there (like Rename here…).
- VFX Library Workspace Pins: the pin you click stays selected, so F2 renames it.

## 0.65.9

- The folder trees on the left update when you create, delete or rename a folder (also from another program, once the folder is listed again). This applies to the File Explorer tree, the Windows-style tree, Mini tree, Bonsai and the VFX Library tree. It doesn't read the disk again.

## 0.65.8

- Middle click on Quick access, Workspace Pins or a folder tree opens that folder in a new tab. In the VFX Library it opens in the pane below the viewer. On a file pin it opens the file's folder.

## 0.65.7

- Pipeline dropdowns work again from This PC and any folder outside the pipeline: the project list was cleared before it finished loading.

## 0.65.6

- Fixed the app closing while searching with the filter pills on (VFX Library and File Explorer): a search thread could be released while it was still finishing.
- Searching with row numbers on no longer freezes the window for seconds: the list header style was rebuilt for every batch of results.
- At the end of a search the results are sorted once instead of twice.
- No error on closing the app while thumbnails are still loading.

## 0.65.5

- Status bar: shows only the file name (the full path is in the tooltip), with a divider, in a narrower space like before.

## 0.65.4

- Status bar: more room for the path, a gap before the icon size slider, and the shortened path no longer shows a letter cut in half (Windows display scaling).

## 0.65.3

- Status bar: a long path or message is shortened with «…» (full text in the tooltip) instead of overlapping the icon size slider and the view buttons.

## 0.65.2

- VFX Library on the NAS: if reading a folder fails while the NAS wakes up, the viewer no longer retries the folder preview from the window. New test with a NAS that takes 3–30 s to answer and quick folder changes.

## 0.65.1

- VFX Library on the NAS: picking a folder or a 3D file no longer freezes the window while the NAS wakes up. The preview image of the folder is looked up in the background.
- freeze.log: a single watcher, which now records every thread even when the freeze comes from a native library.

## 0.65.0

- File extensions are hidden in Name, like Windows (the Type column shows the type). Renaming with F2 keeps the extension. Option in Settings › General; turned off, it works as before.
- Right click on files or sequences › Change extension…, for one or several items (every frame of a sequence).
- This PC: right click on a drive › Add to the VFX Library (or View in VFX Library).
- This PC: right click on a drive › Use as the pipeline drive… moves the pipeline root to that drive and keeps the rest of the path.
- The pipeline dropdowns read the NAS in the background: navigating while the NAS disks wake up no longer freezes the window.
- If the window stops responding for more than 3 seconds, `VFXExplorer_data/freeze.log` records where, to find the cause.

## 0.64.1

- Dual pane: Ctrl+T, Ctrl+W, F5, Alt+← / →, Ctrl+C / X / V, Del, F2 and the other pane shortcuts work again (with two panes open none of them fired). They act on the active pane, also with the focus in the tree.
- Settings › Pipeline: taller departments box (the tasks no longer get cut) and the layout below no longer jumps when you pick another department.
- Name rules and Color filters: the pattern text is no longer cut, the colors are small squares and the drag handle is clearer.
- Settings › Shortcuts: added Home / End / Page Up / Page Down; the view buttons show Ctrl+Shift+1 / 2.

## 0.64.0

- Settings › Pipeline: the plates Input folder is a path inside the shot and can have subfolders (`_input`, `_input/plates`…).
- New Reference folder, optional and also with subfolders. ＋ creates it with the plates and it shows in the shot menu.
- Pipeline dropdowns: choose how department and task names look (as the folder, UPPERCASE, Capitalized, lowercase), and whether the `00_` / `01_` prefixes are hidden.
- The departments box in Settings › Pipeline is shorter.
- The Default workspace starts with Manual colors. New option in Settings › Colors to keep its colors even with «Reset to zero on startup».
- Name rules and Color filters have a visual editor (pattern dropdown, color picker, on/off, drag to reorder), with a switch to the text mode.

## 0.63.1

- VFX Library file pane: Home goes to the first file and Page Up / Page Down work, also with a search or filter on.
- The player shortcuts (Space, comma, period, Home) only act on the Library file list and the player; Space now plays/pauses from the list.
- Quick access and Workspace Pins: Home / End go to the first / last entry.
- Folder trees: Home goes to the root and End to the last folder.
- The portable ZIP includes a `licenses` folder with the licenses of Qt, OpenImageIO, NumPy, PDFium, Python and FFmpeg.
- Every build uses the same tested library versions and the same FFmpeg build.

## 0.63.0

- Fast NAS line merged into main: the speed of 0.61.3 with the NAS protections.
- EXR/HDR on a remote NAS are decoded in separate processes, so a sleeping NAS no longer freezes the window.
- Mapped drives that point to this same PC are read directly from the disk.
- Cached thumbnails load without touching the NAS; after a fast scroll, the thumbnails on screen load first.
- VFX Library tree folders that fail while the NAS wakes up retry by themselves.
- New crash.log in VFXExplorer_data for unexpected closes.
- The type filter no longer changes when Home / End / Page Up / Page Down are pressed on it.

## 0.61.6-fast-beta (focused follow-up to 0.61.5-fast-beta)

- Thumbnail queue: bind each pull task to its generation, and check that generation under the same queue lock used to cancel pending jobs. A stale runnable cannot consume a new folder's request. Retain newest-screen-first priority, one-stage loading, and the existing worker counts.
- Decoder prewarm: classify roots on the background thread, deduplicate roots, and skip local SMB hosts and unknown mappings. No share/file verification is performed for prewarm; actual decoding still verifies file identity and falls back to isolation when needed.
- Library tree: coalesce retry timers per path, invalidate old tickets on success/reload/removal, clear abandoned retry state, and mark successful listings as loaded. Retain 2/4/8/16/30-second backoff and the eight-retry limit.
- Add regression coverage to the existing CI test suite. No changes to cache format, decoder transport, viewer, layout, or stress-test thresholds. Windows EXE and physical NAS validation remain pending for this revision.

## 0.61.5-fast-beta (review of 0.61.4-fast-beta)

- Thumbnails: newest screen first. Each thumbnail thread takes, when it starts, the most recently requested thumbnail of its queue; requests painted together keep their order (top to bottom), and a pending thumbnail that scrolls back into view moves to the front. After a fast scroll, the thumbnails on screen no longer wait for every row that went past: with 40 ms network reads, the screen at the bottom fills in ~0.5 s instead of ~4.3 s (0.61.3) / ~5.1 s (0.62.6), with the same total throughput. Still one task per thumbnail (no cache stage), no duplicate decodes.
- When a VFX Library root or an open tab is on a network drive, one network EXR/HDR decoder process starts in the background 2.5 s after launch, so the first EXR folder on the NAS doesn't wait for it. All local: nothing starts.
- VFX Library tree (bug also in 0.61.3): a folder whose listing failed while the NAS was waking up was shown as empty or stayed on «loading…» forever (the listing signal could not carry the failure). A failed listing is now a failure, not an empty folder, and retries by itself (2, 4, 8… up to 30 s); listings find their folder as the tree shows it (fix from 0.62.5).
- NAS stress test (`--nas-stress`, from the 0.62 beta) in the Windows build, required: 3 seeds with a real mapped SMB drive plus one run with a real window. Each test in the build now stops it on failure (pwsh only checked the last one).

## 0.61.4-fast-beta (experimental, based on 0.61.3)

- Restore the original single-stage thumbnail path, using the existing v2 disk cache; known network file and sequence stamps can hit the cache without stat on the source.
- One thumbnail queue per logical network root, with the original configured worker count (default 4); local files retain the original pool. Native remote OIIO misses run in persistent processes (preview cap 16, 4 by default), with shared-memory float transfer. Verified SMB loopback reads use the local path without changing logical identities.
- Network directory navigation enters the original scan worker without a blocking root check; file-like path checks are asynchronous. Preserve the last listing on a failed same-folder refresh, and the last known online state during probes. Use explicit queued Qt delivery for generic async callbacks.
- Preserve crash.log, add cache/worker tests and packaged native-decoder selftest. No SQLite directory cache, cache-only pool, new scan scheduler or changes to display resolution/layout.
- Requires real Windows/NAS A/B tests. Not a guarantee against all freezes; remaining synchronous actions and in-flight scans are outside this focused experiment.

## 0.61.3
- Fix: in the VFX Library, clicking the empty space of the top tab row made Details show the file selected in a File Explorer tab. That space now only moves the window; Details keeps showing the library selection.

## 0.61.2
- Fix (since 0.60.1): on start, the VFX Library tree on a NAS could lose its expand arrows and could not be opened. A folder listing that arrives twice no longer marks the folder as empty.

## 0.61.1
- Folders dragged from the VFX Library tree are offered as copy or link, so Quick access and the Workspace Pins always take them (with the lock on too).

## 0.61.0
- VFX Library tree: new lock button next to Auto collapse and Sort, on by default. While locked, nothing can be dropped on the tree and folders dragged out of it are always copied, never moved (Shift included). Unlock it to drop or move folders there; for reorganizing files, use the File Explorer.

## 0.60.1
- VFX Library tree: clicking a folder no longer moves the view, so the double-click lands on the same folder. With Auto collapse on, the other folders close after the double-click time and the clicked folder stays in place.
- Fix: the whole VFX Library could appear duplicated below itself in the tree (a NAS folder listing arriving twice).

## 0.60.0
- File type filter (next to the search box): new "HDR" (.hdr / .rgbe) and "EXR + HDR" options. The button shows HDR or E+H when they are on.

## 0.59.4
- The NAS wake-up read is now just 64 KB, and it is skipped when the NAS was used in the last 30 seconds: no extra cost when browsing or playing EXR sequences from the NAS.

## 0.59.3
- Fix: the whole app froze while the NAS disks were spinning up. Reading EXR/HDR files (OpenImageIO) blocks every Python thread while it waits for the disk, even from a background thread. Files on network drives are now read first in a way that does not block, so the disks wake up there and the window keeps responding ("loading").

## 0.59.2
- Fix: when the selected file in the VFX Library is overwritten on disk, the viewer now reloads it (it kept showing the old image; thumbnails were already updated).

## 0.59.1
- Fix: since 0.59.0 the VFX Library viewer read the file date from disk on every selection; with the NAS off or waking up that could freeze the window. It now uses the date already read when listing the folder.

## 0.59.0
- VFX Library viewer, much faster with photos and HDRIs (ideas from Photo Lite Fast): what's already in memory shows at once (the 140 ms wait after each selection is gone; 30 ms otherwise); two fixed reader threads where the image you asked for goes first; read-ahead in the direction you move (+1, −1, +2, +3) and stale read-aheads are dropped; the image is scaled to the panel once instead of on every repaint; the memory cache is 512 MB instead of a count. Moving with the arrows: about 150 ms per photo before, a few ms now.

## 0.58.3
- Fix: VFX Library, dragging with the left button between Quick access and VFX WORKSPACE PINS did nothing; now it moves the folder (the right button still duplicates).

## 0.58.2
- Between Quick access and the Workspace Pins (File Explorer) and between Quick access and VFX WORKSPACE PINS (VFX Library): drag with the left button to move, drag with the right button to duplicate (it stays in both). A right-click without dragging still opens the menu.

## 0.58.1
- Three more drive icons (right-click a drive › Drive icon): RAID · M.2 (stacked M.2 modules), RAID · HDD (stacked drive bays) and Network drive (a drive with its network cable, for drives that live somewhere else).

## 0.58.0
- Drive icons: right-click a drive (This PC or the left panel) › Drive icon › Automatic (the usual one), HDD, SSD, M.2 / NVMe, NAS or External / USB. Remembered per drive and shown everywhere: This PC, both trees, the Bonsai, the tabs. Network drives keep their green line.
- Fix: in Bonsai mode the pipeline / library drive sometimes wasn't painted in its color.
- Back / Forward history keeps the last 10 folders per tab (Settings › General › Back / Forward).

## 0.57.0
- Settings › Pipeline tidied up: sections DEPARTMENTS, PLATES and DROPDOWNS; each department field has its light-blue title above it (FOLDER, TASKS, FOLDER INSIDE TASK), with FOLDER level with DEPARTMENTS, a wider list and more room between the list and the fields.
- Workspace shortcuts like Nuke: Shift+F1 Default, Shift+F2…F6 workspaces 1–5, Ctrl+F1…F6 workspaces 6–11. Alt+Shift+0…9 and «Ctrl+F saves the layout» are gone (workspaces save themselves).
- Workspace menu › «Set as new Default»: the current layout becomes where Default starts and resets to (also with «Reset Default to zero on startup»). «Back to factory Default» undoes it.
- Drives can get their own name, only inside VFX Explorer (the real drive and its letter don't change): F2 on a drive in This PC (the editor now opens on the drive's name, like folders) or right-click › Rename here. Empty, or right-click › «Back to the drive's name», restores it.
- With Color filters on, the pipeline drive shows its name in orange and the VFX Library drive in light blue (This PC and the left panel).
- Right-click on Back / Forward: list of the previous / next folders of the tab, like Windows.

## 0.56.0
- Settings › General › Sequences is now a text field: the frame paddings that count as a sequence, separated by commas (default «####, #####»: render_0001.exr and render_10000.exr). Add «###» for render_001.exr, and so on. Other numbered files show as separate files.
- Right-click on a sequence › «Show frames as separate files»; right-click on one of those frames › «Group back into sequence». Separated frames carry a yellow SEPARATED tag. Each workspace remembers its separated sequences (a new workspace or Reset to zero starts with none).
- Pipeline dropdowns: middle-click an item to open it in a new tab.

## 0.55.0
- Sequences need a frame number with at least 4 digits (render_0001.exr, plate.1001.exr). Numbered files with fewer digits (frame_001.png, photo_12.jpg) show as separate files.
- Settings › General › Sequences: how many digits make a sequence (1–10, 4 by default), for pipelines that number differently. Changing it reloads the open folders.

## 0.54.2
- «Continue where you left off» is off by default on a first start (the app opens in the Startup workspace).
- Dragging a folder from Quick access to the Workspace Pins (or the other way around) moves it instead of duplicating it — in File Explorer and in the VFX Library.
- VFX Library: the lower part is now called «VFX WORKSPACE PINS».
- Hint texts: File Explorer «Quick Access folders here…» and «Workspace folders or files here…»; VFX Library «Drag folders here…» and «Drag folders or files here…», both in the same grey.

## 0.54.1
- Switching workspaces no longer leaves a long tooltip floating over the Workspace button (the tip is now short and stays quiet for a moment after switching).
- Windows mode: Workspace Pins can be reordered by dragging, with a line showing where each one will land (like Quick access).
- VFX PINS and the other pin lists show a clear line while you reorder them.
- Windows mode: with no pinned folders yet, a «Drop folders here to pin them» row appears under the Windows folders, so there is a real place to drop.

## 0.54.0
- File Explorer: every tab remembers where you left the scroll of the left panel (also between workspaces and after reopening the app).
- File Explorer with Bonsai: every tab has its own Bonsai — the folders visited in one tab don't show in another, and Prune only empties the current tab's. Saved with the workspace. (Tabs from before start with the Bonsai you had.)

## 0.53.1
- Fix: when opening the app, a tiny window flashed for an instant (two buttons were shown before being placed in the panel).
- Windows mode with Bonsai: moving through Quick access / Workspace Pins (click or arrow keys) no longer scrolls the panel down to the tree; the tree still opens below, and you scroll to it when you want.
- VFX Library, Auto collapse: it now closes everything outside the current path at every level (and closes what was open inside), whether you enter a folder from the tree or from the files.

## 0.53.0
- File Explorer always navigates in Windows mode (the old Quick access + tree layout is gone). Under the tree: Bonsai, Prune and the eye.
- Windows mode (with or without Bonsai): clicking a Quick access item or a Workspace Pin keeps the focus there — the folder is marked in the tree below without taking the focus — and the arrow keys move between the items at the top.
- VFX Library, link button: on, the left panel divider keeps the same height when you switch workspaces; off, each workspace remembers its own (also the Quick access / VFX PINS divider).

## 0.52.0
- Windows mode: Bonsai button next to the Windows mode button — the same single scrolling panel (Quick access on top), but below it only the folders you visited, with lines and the path marked. The Prune scissors appear next to it. Each workspace remembers it; Reset to zero turns it off.
- Windows mode: an eye under the tree to show hidden Quick access items (they show dimmed). Hide now works there: before, with the eye on, hidden items still showed and there was no eye to turn it off.
- Desktop, Documents, Downloads… (the Windows folders at the top) no longer take drops or reordered items, in Windows mode and in the normal Quick access.

## 0.51.0
- Workspaces always save themselves as you work («Keep updated» is always on and left the menu).
- Every workspace has «Reset to zero» (one tab in This PC, factory panels); it keeps its Workspace Pins, notes and Windows mode.
- Workspace menu › Startup workspace: where the app opens when «Continue where you left off» is off (Default unless you choose another).
- The window title also shows «This PC».
- Windows mode: right-click on the top items — Unpin from Quick access / Unpin from this workspace, Rename here, Color label, Hide (Windows folders). In a workspace (not Default) the Workspace Pins part is always there, with its divider, so you can drop pins even when it's empty.
- VFX Library: each workspace remembers the selected file (the viewer shows it when you switch) and the 1–4 circles.
- VFX Library: in a workspace (not Default) the Quick access panel is split in two — Quick access on top and VFX PINS below (drop library folders or files there), saved with the workspace.
- VFX Library viewer: photos (JPG, PNG, TIFF, RAW, PSD…) open in a fast image viewer — no player controls, no exposure or gamma; the thumbnail shows at once, the next ones are read ahead and the last 30 stay in memory. HDRIs keep Exposure and Gamma.

## 0.50.0
- Windows mode is on by default and each workspace remembers it (on or off). Resetting a workspace to zero turns it on.
- First start: Default workspace from zero, Windows mode on, This PC, Details off in File Explorer and on in the VFX Library.
- Workspace menu › On startup: «Continue where you left off» (off: the app opens in Default) and «Reset Default to zero on startup». Both on by default.
- Workspace shortcuts like Nuke: Shift+F1 Default, Shift+F2…F6 your workspaces 1…5; Ctrl+F1…F6 saves the current layout in that workspace (an empty slot asks for a name). Alt+Shift+0…9 still work.
- Windows mode: drop folders or tabs on the top part (Quick access) to pin them — the zone lights up light blue and a line shows where it will land, between the ones already there; dropping one that is already pinned moves it. Dropping on the Workspace Pins part adds a Workspace Pin.
- Fix: in Windows mode, going from a workspace with Workspace Pins to Default kept showing those pins.

## 0.49.0
- VFX Library: the images button is now «Only the main type of each folder» (on by default). A folder full of videos hides the stray JPGs, a folder of HDRIs hides the preview JPG, a folder of photos hides the odd MOV. Folders, 3D files and documents always show; a tie shows everything. HDRIs (.hdr/.exr) are no longer hidden.
- VFX Library viewer for HDRIs (single EXR / HDR): instead of the video controls, Exposure and Gamma sliders (double-click: reset). The thumbnail shows at once while the full image loads; the next and previous HDRIs are read ahead and the last 10 stay in memory, so moving with the arrows is instant. The 1–4 circles stay.
- VFX Library: new «HDRI» filter pill, and the pills bar is now called FILTER (it was TAGS).
- Details: off by default in File Explorer, on in the VFX Library, and each one remembers its own state.
- VFX Library: a link button (left of the colors button) keeps the left panel divider synced with File Explorer (on by default); off: each one remembers its own height.
- File Explorer: Windows mode (button with 4 squares under the tree, off by default): Quick access, the Workspace Pins and This PC in one panel that scrolls as one, only › / ⌄ (no lines). Like Windows, the tree doesn't open by itself: it marks the current folder if you can see it, or the last open level of its path.

## 0.48.0
- Settings › General: new rows «EXR / HDR» and «RAW (DNG…)», each with a program to choose and a «Use the image viewer» tick (on by default). Ticked: the image viewer opens them; not ticked: the chosen program (empty = Windows default app). A single EXR (also a lone numbered one) follows the EXR / HDR rule; EXR sequences still go to the player.
- The image viewer is still found by itself: PhotoLiteFast*.exe next to VFX Explorer or inside a folder next to it (e.g. «PhotoLiteFast20_Extended»), highest version wins. It now starts with its own folder as working folder, so the libraries it brings are found.
- Right-click › «Open with»: Default app, the image viewer, the EXR / HDR program, the RAW program, the player, or «Choose program…» for a one-off.

## 0.47.3
- Turning the Bonsai off (or on): if a branch above the open folder was collapsed, the folder stayed hidden inside it and the tree looked out of sync until you clicked around. Now the whole path is expanded and the folder is always shown and marked.

## 0.47.2
- Turning the Bonsai off in a network folder (NAS): the full tree now marks the open folder as soon as it finishes reading it, without clicking again. Before, it lost track of the folder while reading the NAS and only got there one level per click.

## 0.47.1
- Each workspace keeps its own Bonsai: what you prune stays pruned, and folders opened in another workspace don't show up when you come back. Resetting Default prunes it.

## 0.47.0
- Color by project: each level (sequence, shot, inside the shot) now shifts the hue a little (+9°) and gets only slightly lighter (+3.5%), instead of fading toward white.
- The colors button (4 squares) shows the current mode: Manual only (one yellow square), By project (one project's shades), By name (4 different colors), Project + name (2 and 2).

## 0.46.1
- Changing the automatic color mode (Manual / By project / By name / Both) now also repaints the folder tree, not only the file panel. Tree and Bonsai always show the same colors.
- Double-click a folder in the tree: it expands; double-click again: it collapses.
- Resetting a workspace also resets its colors (Default goes back to the factory colors).
- Bonsai on / off is steadier: it re-places the open folder a few times while the tree finishes opening branches, never leaves it off screen, and a fast double toggle obeys the last click.

## 0.46.0
- Each workspace remembers its colors: automatic color mode (by project / by name / both / manual only), the colored tree lines and the Color filters for names. Switching workspaces applies them right away.
- Color by project works again: projects on a drive root (e.g. «T:\VFX-ERSO») never matched the pipeline root, so nothing got colored.
- Changing a folder color also updates the tab icons, not only the tree.
- Bonsai on / off: the open folder stays selected and at the same height in both trees (if the Bonsai is too short to scroll, the full tree goes back to where it was).
- Double-click on EXR, DPX, HDR and other formats the image viewer can't open: they open with the system's default app. Photo Lite Fast (next to the exe) keeps opening JPG, PNG, TIFF, WebP, HEIC, RAW, etc.

## 0.45.3
- Faster check for overwritten files on reload (about 3× faster; under 1 ms for a normal folder).

## 0.45.2
- Overwritten files always get their new thumbnail: pasting with «Replace» from VFX Explorer, F5 after another program overwrote a file, or any reload of the folder. Before, the old thumbnail stayed in memory (only the automatic update had it right).

## 0.45.1
- Dragging onto Quick access / Workspace Pins: the area where it will land is tinted light blue (like dropping on a folder in the tree) — Quick access or the Workspace Pins part, plus the light-blue line for the pins.

## 0.45.0
- Quick access inside a workspace: dropping folders or files on the Workspace Pins part (the line and what follows, which lights up in light blue) pins them to the workspace; dropping on the rest pins folders to Quick access as before.
- Tabs can be dragged out of the tab bar (up or down) onto Quick access, the «WORKSPACE PINS» title, the Workspace Pins list or the Workspace Pins part of Quick access. A dragged tab only carries its folder: dropping it anywhere else doesn't copy or move anything.
- Workspace Pins have their own pin — a light-blue stick with a ball — different from the grey Quick access pin.

## 0.44.0
- Copy and paste in the same folder duplicates, like Windows: «name - Copy.ext», then «name - Copy (2).ext»…; folders «name - Copy». Sequences are duplicated whole and stay a sequence (shot.1001.exr → shot - Copy.1001.exr). The new copies end up selected.

## 0.43.1
- A file overwritten by another with the same name (new date or size) gets a new thumbnail, and if it is selected Details reloads its preview. The selected files are watched too (a folder doesn't always notify when a file's content changes); the rest update when you come back to the window.

## 0.43.0
- Open folders update by themselves: new, deleted or renamed files show up in the tab you are looking at without F5 — right away in local folders (Windows notifies the change; the folder is re-read in the background and only updated if something changed), and in network folders when you come back to the window. Selection, scroll and the Details preview stay put; many changes in a row (a render, a big copy) are applied at most about once a second.
- Settings › General: the option is now «Update the open folders by themselves» (also covers the REVIEW tags). Off: F5 or coming back to the window.

## 0.42.1
- File Explorer tabs: switching to a This PC (or other virtual) tab empties Details; switching tabs — or clicking a tab of the other pane — moves the keyboard focus to that tab's content.
- Each tab keeps its selection up to date as you select, so a reload (F5) of the folder doesn't lose it either.

## 0.42.0
- File Explorer: each tab remembers what was selected in its folder; switching tabs and coming back selects it again (also after closing and reopening the app). The VFX Library stays as it was.
- Workspaces: switching workspace brings back the selection of each tab. Settings › General › «Workspaces: remember the selected files of each tab» (on by default); off, each folder opens with nothing selected.
- Details: with nothing selected the preview is empty (it no longer keeps the previous image after switching tab or workspace).

## 0.41.3
- Large icons: when a sequence has missing frames and review notes, «REVIEW» goes right below «missing N» instead of under it.

## 0.41.2
- Settings › General: «Update the REVIEW tags by themselves» (on by default). Off, no folder is watched: the tags update with F5 or when you come back to the window.

## 0.41.1
- The «REVIEW» tag updates by itself when the viewer creates or deletes notes: right away in local folders (folder watcher) and, in any folder (NAS included), when you come back to the VFX Explorer window. The folder is not reloaded: selection and scroll stay put.

## 0.41.0
- Review notes of the image viewer (image.ext.review.json next to the image) are no longer listed (they show with «hidden items» on); the image gets an orange «REVIEW» tag on its thumbnail and in the list. Numbered photos collapsed into a sequence get it if any frame has notes.
- Image viewer: with nothing set in Settings, a PhotoLiteFast*.exe next to VFX Explorer (or one folder inside) is used automatically — the newest version if there are several (e.g. PhotoLiteFast12.exe). Settings shows which one was found.

## 0.40.1
- App icon: back to the classic colors (solid yellow folders with the light band on top and the blue viewfinder), with the new bigger shape — the back folder peeks out less, separated by a thin cut.

## 0.40.0
- New app icon (exe, window and taskbar): same two folders and viewfinder, now in the style of the app's icons — back folder solid yellow, front folder a yellow outline with its inside cut out, light-blue viewfinder — and bigger, using almost the whole square.

## 0.39.1
- Dragging from the center pane: instead of the big thumbnail (which covered the target), a small thumbnail below-right of the cursor — stacked when there are several, with a light-blue circle showing how many. The cursor tip stays free to aim.

## 0.39.0
- Workspace Pins: drop folders **or files** on the «WORKSPACE PINS» title, even while looking at Quick access. A pinned file takes you to its folder with the file selected (right-click › Open opens it).
- Quick access inside a workspace: after the last Quick access item, a line and then this workspace's pins. «WORKSPACE PINS» still shows only the pins.
- Right-click on files in the center pane › «Pin to Workspace Pins».
- Details panel: «NOTES» is now «WORKSPACE NOTES».

## 0.38.3
- F9 / F10 when closing the dual pane: the tabs of the remaining pane take the full width right away (no flash of the tab travelling back).

## 0.38.2
- F9 (side by side): each pane's tabs are aligned with its half right away, so the tab no longer travels across the top for an instant.

## 0.38.1
- Back out the 0.37.2 paint freeze (the window stopped painting while dual pane / workspaces were rearranged and could feel slow or stuck). The F9 / F10 flash is avoided instead by placing tabs and address bars before the second pane is shown.

## 0.38.0
- The tree of visited folders is now **Bonsai** (new bonsai icon) and emptying it is **Prune** (the scissors): «Prune Bonsai», «Remove from Bonsai».
- The preview under the mouse is now **Peek** (View › Peek) and holding the mouse on the Details image to see it at 100 % is **Loupe**.

## 0.37.2
- F9 / F10 (dual pane): the window doesn't paint while tabs and address bars are rearranged, so the quick flash of a tab moving is gone.

## 0.37.1
- Dual pane: the light-blue line that marks the active pane is now drawn at the top of that pane's content, exactly as wide as the pane (before, in top/bottom mode, it ran under the whole address row).

## 0.37.0
- Workspace notes: the right panel has «DETAILS | NOTES». Notes is a to-do list (tick with the box or Space, edit with double-click / F2, Del removes, drag to reorder, right-click › Clear done items) and a free text block. Each workspace has its own notes (Default too); they are saved with the app's settings.
- A small light-blue dot next to NOTES — and on the Details button when the panel is closed — tells that the workspace has something written.

## 0.36.0
- Workspace Pins: in a workspace (not Default) the File Explorer Quick access header becomes «QUICK ACCESS | WORKSPACE PINS». Workspace Pins are folders only that workspace sees; Quick access stays the same for every workspace. Add pins by dragging folders onto the list, with ＋, or right-click › «Pin to Workspace Pins»; rename them with F2 (the folder keeps its name), reorder by dragging, unpin from the menu. Each workspace remembers which of the two lists you were looking at.

## 0.35.0
- Workspaces · «Keep updated» (on by default, in the Workspace menu): each workspace remembers by itself the tabs and panels you open, close or move in it — switching workspaces is like having several windows open. «Update» is not needed (disabled) and «Reset» takes the workspace back to how it was when the app was opened (or created, if it is new).
- Without Keep updated, workspaces work as before: changes are saved with «Update» and «Reset» goes back to the saved layout.
- Default always remembers what you do in it (also after switching to another workspace and back); «Reset Default to zero» leaves it as the first time the app opens.

## 0.34.0
- Quick access: the folders you pinned can get their own name (F2 or right-click › Rename here) without renaming the real folder; the tooltip shows the real path, and «Back to the folder's name» undoes it. Works in File Explorer and in the VFX Library.
- Workspaces: «New workspace…» starts from zero — it asks whether to update the current workspace first, closes the tabs and leaves everything as when the app opens for the first time (one tab, no dual pane, Details on, default panel sizes), then saves it under the new name. Quick access and the VFX Library are not touched.
- Workspaces: built-in «Default» layout at the top of the menu (Alt+Shift+0).

## 0.33.0
- Sharp icons on scaled screens (125 %, 150 %…): the app's icons (This PC, tabs, Quick access, tree, address bar, buttons, folders in the grid) are drawn at the screen's real resolution instead of being stretched.
- Quick access: Desktop, Documents, Downloads, Pictures, Videos, OneDrive and .nuke use line icons in the app's style, each with its color.
- Workspace button: smaller icon (about the size of the filter's), closer to File Explorer, and the name in the same font size as File Explorer.

## 0.32.1
- Workspace button: an icon (window with its panels) with the active workspace's name (cut with … if long) and a down arrow, aligned with File Explorer / VFX Library and a little apart from them. File Explorer / VFX Library have a fixed width, so turning bold when selected doesn't move anything.
- Address bar: the arrows between folders are drawn the size of the New / Sort / View arrows (and point down while the subfolder menu is open).
- Startup: every launch writes VFXExplorer_data/startup.log with how long each step takes (to find what slows it down on each PC). The CI build measures it too: about 1.1 s on a clean Windows.

## 0.32.0
- Workspaces: a «Workspace» button left of File Explorer / VFX Library saves the interface as it is — mode, the tabs of each pane and their folders, view, dual pane and its orientation, Details pane and the panel sizes — and switches between saved layouts, like 3D and editing programs. Save as new, update, reset, rename, reorder and delete; Alt+Shift+1…9 switch to the first nine.
- Filters: «Camera RAW» (only camera RAW / DNG) and the new «Hide Camera RAW» (everything except them). With a file-type filter on, folders are no longer shown in the center pane (they stay with Hide Camera RAW).
- App icon: bigger, it now fills its square like the other taskbar icons.

## 0.31.1
- VFX Library: the video keeps playing while you click other folders or move through the tree with the arrows; it only changes when you pick another video.

## 0.31.0
- VFX Library Details: selecting a video shows its details again, and they follow as you move from video to video.
- «Folder PDF» is now «Cover»: the PDF or cover image of the folder — or of its main folder — stays in Details (an image named cover / preview / portada / thumb / poster…, or named like the folder; in the folder itself also its only image next to other files). Without a cover, or with Cover off, Details shows each selected file (videos included).
- VFX Library tree: a library root that is a folder (not a whole drive) shows its clean name («04_vfx_stock_elements» → «VFX Stock Elements») with its keyword icon; its subfolders use plain folder icons.
- Grouped views (e.g. Downloads by date): the arrow keys skip the group titles («Earlier this week»…).

## 0.30.1
- NAS waking up: found (by simulating every network read as slow) the last reads that ran on the window's thread and moved them to the background — only for network paths, local files work exactly as before:
  - entering a network folder no longer asks the server whether it exists first (the background listing reports it);
  - the player's ffprobe / EXR layer reading for a network file runs in the background ("buffering" meanwhile);
  - text and PDF previews of network files load in the background; PDF pages always render in the background;
  - the Blow Up doesn't read the image header of a network file from the window.

## 0.30.0
- VFX Library tree: with a single library root (e.g. a whole drive) its node is called «VFX Library» (like This PC) instead of the drive letter; several roots show «VFX Library (E:)» for drives.
- VFX Library: main folders get an icon by the words in their name (3D / assets → cube, textures / surfaces → checker, lighting / HDRI → bulb, VDB / simulations → cloud, mocap → figure, VFX / stock / elements → spark, reference → photo, pipeline / tools → wrench, learning → cap, admin → briefcase, incoming → inbox, personal → person, archive / projects → box, library → books, audio → note, fonts → Aa, video / plates → film). The 3D cube is now a true isometric cube.
- VFX Library Details: selecting any file that isn't a video (text, PDF, image, model…) shows it; with Folder PDF on, a folder without PDF or cover clears Details (the cover is taken only from the folder itself).
- Quick access .nuke icon: yellow circle with a black circle inside.
- Diagnostics: if the window gets stuck for more than 2 s, what it was doing is written to VFXExplorer_data/freeze.log (to track the NAS wake-up freeze).

## 0.29.0
- Downloads really opens grouped by date: folders with their own default (Downloads, Pictures…) are no longer switched to Large icons because they contain images (reset once on update).
- NAS waking up no longer freezes the window: network folders in the VFX Library tree and the folder tree are read in the background ("loading…"), library roots and tabs are checked without waiting, the folder PDF / cover is searched in the background, file-type icons come from a local probe (no network access), and navigation doesn't ask the server whether a folder is a file. Tested with every network access taking 2 s: the app opens in about 1 s.
- VFX Library: clean names on by default — «01_assets_3d» shows as «Assets 3D» (no order number, spaces, capitals, 3D / 2D / VFX / HDRI… in upper case), in the tree and the grid; the address bar and F2 show the real name. Settings › VFX Library to turn it off.
- VFX Library: main folders with "3d" in the name get a light-blue rotated cube icon.

## 0.28.1
- Documents back to the normal default view (the date grouping is for Downloads, which already had it).
- No more flash of the wrong view when entering a folder: the folder's view is applied together with its contents.
- Side lists and trees only navigate when you move with the keyboard (rebuilding them — e.g. after Hidden items — no longer jumps to another folder such as Desktop).
- Quick access: the user's .nuke folder, if it exists, with its own icon (hide it with right-click like the others).

## 0.28.0
- Documents opens in Details (list) grouped by date modified, like Windows (reset once on update).
- Arrow keys in Quick access and the other side lists open the folder, like in the trees.
- Folder trees: moving with the arrows opens the folder instantly (no delay).
- VFX Library tree: after clicking a folder the keyboard stays in the tree (the grid no longer takes the focus), so the arrows keep moving through folders.

## 0.27.2
- Images open right away with Windows' default app, like a normal double click (no remapping, no special launch). Settings › General › "Image viewer": pick a program to open images with instead, like the Player for videos. Removed the "Images open in" options (Photos link and classic Photo Viewer).

## 0.27.1
- Images: new default "auto" — when Windows Photos is the default app and the image is on this PC, it opens with previous / next. Drives that are a share of this same PC remapped as a network drive (e.g. T: → \\this-pc\share) are resolved to the real local folder first, so there is no security prompt and it is as fast as a local file. Real network drives (a NAS) open plainly with the default app.

## 0.27.0
- Images open with the system's default app again (instant, no prompts). Settings › "Images open in" keeps the Photos-with-previous/next and classic Photo Viewer options.
- Numbered photos grouped as a sequence (IMG_0001.jpg…) open like single photos (the first one) instead of failing.
- Folder trees (File Explorer and VFX Library): moving with the arrow keys opens the folder after a short pause.
- VFX Library tree: auto collapse happens on double click; a single click only opens the folder.
- Details per mode: the VFX Library and File Explorer no longer show each other's item.
- VFX Library Details: the last image / PDF stays (the one you selected, or the folder's PDF / cover image) while you pick videos or models in the grid — handy for comparing. Without a PDF, a cover image of the folder is shown (names like cover / portada / preview first).
- VFX Library: a video from another folder pauses when you move to a different folder.

## 0.26.0
- Windows Photos now opens with previous / next: images are launched through Photos' own viewer link (ms-photos:viewer?fileName=…), the only way it accepts the folder from another program. Instant, no background work. Settings › "Images open in": default app, Photos always, or the classic Photo Viewer. (The winrt packages are no longer needed.)
- VFX Library tree: buttons below it for auto collapse (closes the folders outside the current path) and sort by name (default; off = the order they were added).
- VFX Library folder PDF: the PDF of the folder you are in — or of the nearest parent folder — stays in Details while you browse there (3D model collections). Toggle with the document button left of Color filters (on by default, only in the VFX Library).
- Blow Up: full-screen backdrop and inverted panning for any size (mouse right → image left); images that fit the screen also move.
- Settings: "Created by Javi Bravo" with a link to GitHub at the bottom.

## 0.25.0
- Player slots: 1…4 (no modifier) switch to the slot; right-click a circle puts the selected item there (or clears it if it's the same); slots work with videos, sequences, images and sounds; smaller circles.
- Opening an image with its neighbors: the Windows launch now runs on the UI thread as the API requires (it fell back to a plain open before), with a log in VFXExplorer_data/launch.log. New Settings › General › "Images open in": default app or the classic Windows Photo Viewer (always browses the folder). The external player is now only for sequences and videos, as its hint says.
- First start: the tab opens directly in This PC (it showed the user folder first).

## 0.24.0
- VFX Library player slots: Ctrl+1…4 puts the current video in a slot, Shift+1…4 (or clicking its circle on the left of the player) jumps to it — in its folder, playing from where it was. Right-click a circle clears it. Four circles: dim when empty, brighter when set, light blue for the one playing.
- Mode bar: the File Explorer icon is yellow when active, the VFX Library icon light blue when active; the inactive one is gray.
- Settings › Shortcuts lists every active shortcut.
- Views: Ctrl+Shift+1 / Ctrl+Shift+2 for icons / details (like Windows; Ctrl+1/2 clashed with the rating keys and did nothing). Rating moved to Alt+0…5.

## 0.23.0
- Blow Up (hold on the Details preview): true 1:1 pixels (Windows display scaling taken into account), opens at the real size right away, and moving the mouse pans the whole image in every direction (reaching a screen edge shows that edge of the image).
- Hover box back on, only for images, image sequences and PDFs (no videos or folders).
- Double-clicking an image opens it in the default app with its neighboring images, like from Windows Explorer: in Photos you can go to the next / previous image of the folder.

## 0.22.0
- Mouse Down Blow Up in the Details pane: hold the mouse button on the preview to see the image at 100 % (full-resolution EXR, image, video frame or PDF page), centered on the point you pressed; move to pan, release to close. The floating hover box is now off by default (View › Hover box).
- F7 in the VFX Library goes back to the previous folder with the same video selected and playing from where it was — press again to go back: handy for comparing two videos.
- VFX Library: folders are light blue (unless they have their own color) and the tree line is yellow.
- VFX Library: clicking the empty part of the top tab bar no longer jumps to File Explorer, so the window can be moved from there.
- First start: wider left panel so its new buttons fit.
- Portable: the generic-icon probe file is kept inside VFXExplorer_data (nothing written to the system temp folder).

## 0.21.0
- Folder tree with This PC as its root (in the full tree and the Mini tree): the path line starts at This PC, and going to This PC selects it (no grey box left on the last folder). The full tree reads folders by itself, network drives only when they answer.
- Mini tree like the reference: only drives and folders you went into, everything open.
- Corner of FILE EXPLORER: the eye's place shows scissors in Mini tree (clear it), then a new tree button to switch Mini / full tree.
- Settings › Pipeline: the department fields keep their width when a department has tasks; new "Plates / input folder" (default _input with plates, refs): the ＋ creates it and the folder button jumps to the plates.

## 0.20.0
- Reopen closed tabs with Ctrl+Shift+T (with their back/forward history), also from the tab right-click menu.
- File hashes: right-click a file › File hashes shows its MD5, SHA-1 and SHA-256 (read once, in the background), with Copy and a Compare box to check a pasted hash.

## 0.19.0
- Network without freezing: a NAS or mapped drive that is off no longer hangs the app (startup, VFX Library, tabs, tree, This PC). It shows "(offline)", checks again by itself and comes back when the server answers.
- F7: go to the previous location and back (between the last two).
- Hover box: leave the mouse over an item for a large preview next to the cursor (image, first frame, video, PDF, text, folder contents). View › Hover box turns it off.
- Column layouts (right-click the column titles or View › Column layout): Standard, VFX, Video, Minimal, and your own. New columns Resolution, FPS, Codec, Channels and Colorspace, read in the background.
- 6 Key Navigation in the address bar: → at the end of a folder lists its subfolders, Ctrl+← / Ctrl+→ jump between folders of the path, Ctrl+↓ lists at the cursor, ↑ ↓ choose, Ctrl+↑ closes, Enter goes, Ctrl+Enter opens the file / the folder in a new tab.
- Mini tree (on by default): the folder tree shows only the folders you visited; the tree button switches to the full tree.

## 0.18.1
- The folder PDF no longer opens by itself in Details (it was meant only for a future 3D Library).
- VFX Library images button: turning it on or off reloads the folder, so the images come back without pressing Refresh.

## 0.18.0
- Settings › Pipeline unified: one list of departments (Department 1, 2…), each with its folder, whether it has tasks, its tasks and its folders. Replaces "Departments", "Departments with tasks", "Stage folders" and the New folders tab (old settings are carried over).
- Pipeline ＋ works for any department: tasks for departments with tasks, the department with its folders for the others.
- Option: the Dept dropdown shows only the listed departments.
- A folder with a PDF opens it in the Details pane by itself (nothing selected).

## 0.17.0
- Pipeline ＋: creates a 3D task (with its subfolders), DMP or Comp in the current shot; existing ones are checked off.
- Settings › New folders: edit the 3D tasks (and what goes inside 1_projects for each), the task folders, DMP and Comp subfolders.
- Downloads starts grouped by date modified and Videos in Large icons (reset once on update).
- App icon: one big folder with the marker and a second one tucked right behind.

## 0.16.0
- Sequence collapse button in the status bar (left of Subfolders): off shows every frame as its own file.
- VFX Library: Large icons by default for every folder (its views are remembered apart from File Explorer).
- VFX Library: images button in the tags bar to hide/show loose images (jpg, png…); sequences and videos stay.
- TAGS gets the same left margin as PIPELINE.
- App icon: two folders in the Windows folder yellow with the Explorer blue marker.

## 0.15.2
- App icon: the marker is now viewfinder corners with a center cross, in cyan.

## 0.15.1
- App icon: light-blue tracking marker on the front folder, drawn per size (16–256 px) in the .ico and the window icon.

## 0.15.0
- App icon: back to the stacked-folders design, now yellow-orange with a light-blue dot.
- Folders with image sequences or images open in Large icons (until you choose another view).
- Downloads is grouped by date (newest first) by default.
- OneDrive in Quick access, hidden by default (show it with the eye).
- Del sends to the Recycle Bin right away; Shift+Del deletes permanently and asks first.
- New folder creates «New folder» and leaves its name ready to edit, like Windows.

## 0.14.2
- Tab close × back to a normal size.
- The Details pane keeps the width you chose whatever you select (text files and long names no longer widen it).
- Dragging the Details pane closed turns the Details button off; turning it on brings it back at its minimum width.
- This PC is the top level: Up is disabled there.

## 0.14.1
- Original file icons are centered in the grid on scaled displays (125%, 150%…); generic "unknown type" icons fall back to the type badge.
- Bigger tab close button (×), further from the edge.

## 0.14.0
- **PDF preview** in the Details pane (pages one below the other, at the pane width) and PDF thumbnails in the grid.
- **Original icons** of programs and documents (exe, zip, pdf, office…), not for images, video or audio; can be turned off in ⚙ › General.
- **WinRAR** in the right-click menu when it's installed: extract here / to folder / files…, open, add to .rar / .zip.
- **RAW filter**: camera RAW formats and DNG.
- **This PC opens in Large icons** and remembers its view if you change it (also when going back to it).
- **Details pane**: minimum width like Windows; it can't be dragged narrower and turns itself off when the window gets too narrow (and comes back when there's room). Its contents fit the pane width (long names and paths wrap, the preview scales).
- **⚙ › Reset all**: clears the cache and every setting and restarts as the first time. **Color filters** have their own settings tab; `.zip`, `.rar`, `.7z` in orange by default.
- Search box a bit narrower (it still grows with the window); the background behind ← → ↑ ⟳ and the search box matches the address bar again.
- Taller drive bars in This PC.
- New app icon with yellow folders.

## 0.13.0
- **One search box and one ← → ↑ ⟳** for File Explorer: they work on the active pane. In dual pane each pane only has its tabs, address bar and filter.
- **Dual pane one above the other** (F10) besides side by side (F9); two icon buttons in the toolbar.
- **Color filters** button: paints file names by pattern (default: `.exe`, `.msi`, `.bat` in red). Rules in ⚙ › Colors (`pattern = color` or `= text, background`, `dir:` for folders).
- **Text files** (.ini, .txt, .json, .nk, .py…) are shown in the whole Details pane, read-only and selectable.
- **Default view is Details** for every folder; This PC keeps its tiles and Pictures opens in Large icons. The **icon size is remembered per folder** too.
- The **View** button shows the current view. Toolbar order: New, Sort, View, ⋯.
- **Filter** moved between the address bar and the search box: fixed width, highlighted with a small drawing of the type (or «EXR») when on.
- Pipeline dropdowns read nicer: `_input` → INPUT, `comp` → COMP, `8_lighting` → Lighting (only in the dropdown). The last one says Task (3D), Stage (Comp, DMP) or Shot (INPUT).
- Row numbers can be turned off from the column headers menu.
- Closing the only tab closes the app (in dual pane it closes that pane).
- Quick access only highlights the current folder (follows navigation and tab changes).
- Double-click the empty space of the list or the tree to go up one level.
- References to other programs removed from the app.

## 0.12.0
- **New tree style**: › / ⌄ chevrons and a single thin path line to the current folder (no gray lines or ⊞ boxes). The old style is still in ⚙ › Colors.
- **Row numbers** in Details (View › Row numbers).
- **Subfolders switch** at the bottom of the center pane: off · 1 level · the whole branch (Ctrl+B steps through).
- **Pipeline bar spans the center pane**, aligned with it (dividers at both edges), and follows the splitters. New and View shrink to icons when the left pane is narrow; **Sort** moved between the address bar and the search box.
- **Active file-type filter** shows its name highlighted (e.g. «Sequences»).
- **This PC** tiles like Windows: narrower, more drives per row.
- **Quick access**: Documents added. Dragging a folder over the VFX LIBRARY tab no longer switches Quick access (the tree only switches after hovering a moment, and comes back after the drop).
- Dragging from the VFX Library to a File Explorer folder **copies without asking**.
- The **Details pane** is remembered per folder too.
- Light-blue accent for the pipeline, the VFX Library and Dual pane / Details; gear icon for Settings; darker title and tab bar; the empty space of the tab bar moves the window (double click maximizes).
- Bigger type in the grid; cleaner ＋ next to the quick tags.

## 0.11.0
- **ffmpeg included** in `bin\` (LGPL build): videos play and get thumbnails/info without downloading anything. The CI selftest now checks video.
- **Grid names centered** and wrapped on up to two lines, like Windows.
- **Standalone pipeline settings**: everything is set in ⚙ › Pipeline.
- **Departments with or without tasks**: 3D › Task › Stage; Comp / DMP go straight to the stages (the last dropdown becomes «Stage»); `_input` lists its folders («Folder»). Configurable.
- **Switching shot keeps your place**: same dept / task / stage / `_input` subfolder in the new shot when it exists (falls back to the closest parent).

## 0.10.0
- «Folders» mode renamed to **File Explorer**.
- **Right-click on the background** opens a Windows 11 style menu: View, Sort by, Group by, Refresh, Paste, New, Pin, Copy folder path, Open in Windows Explorer and Properties.
- **Group by › Date modified**: Today, Yesterday, Earlier this week, Last week, Earlier this month, Last month, Earlier this year, A long time ago.
- **Every folder remembers its view** (icons/details, sort, grouping). View › «Apply this view to all folders» sets the default.
- **Details columns**: right-click the column headers to tick the columns you want, «Size column to fit» and «Size all columns to fit».
- More breathing room: margins in the file grid / details view, the trees and Quick access; taller rows in Details.

## 0.9.0
- **The whole UI is now in English.**
- New tabs open in **This PC** (Folders mode).
- **Drag a folder onto Quick access** to pin it (from the Folders tree, the VFX Library tree or the center pane).
- **Windows 11 address bar**: taller, bigger type, more spaced buttons, search box ≈ 30% of the width; **⊕ New**, **Sort** and **View** buttons like Explorer.
- **Quick access**: divider between the Windows folders and your pinned ones, pin icon, roomier rows.
- **👁 toggles** (no menus): show hidden Quick access items, and hidden drives in the Folders tree. Hide with right-click › Hide / Hide drive.
- This PC breadcrumb shows «This PC ›» instead of a title.

## 0.8.0
- **Pestañas como Windows 11**: ancho fijo (se achican solo cuando no entran), ícono siempre (carpeta, disco o Este equipo), la activa en negrita, el ＋ pegado a la última.
- **Pestañas de Carpetas siempre arriba**, también en doble panel (una cabecera por panel, alineadas): activar el doble panel ya no mueve la interfaz. Click en las pestañas de un panel lo activa; desde la VFX Library, vuelve a Carpetas.
- **VFX Library con sus pestañas en el centro**, entre el viewer y los elementos.
- **Arrastrar de la VFX Library a una pestaña de Carpetas** copia o mueve a esa carpeta.
- **Tabs del panel izquierdo independientes**: cambiar de tab solo muestra el otro árbol; el modo cambia al hacer click en una carpeta (se puede desplegar el árbol de Carpetas para soltar ahí un elemento de la librería).
- **Acceso rápido** con Escritorio, Descargas, Imágenes y Videos (ojito para ocultarlos) y su propio ＋.
- Subcarpetas, Filtrar, Ordenar, Ver y ⋯ al lado del ＋ de la fila del pipeline; **pipeline** más ancho, cubriendo el centro, con divisores.
- En doble panel, cerrar la única pestaña de un panel cierra ese panel.
- Líneas divisorias suaves entre paneles; los botones de ícono ya no se corren al pasar el mouse.

## 0.7.0
- **Nueva disposición** (como el Explorador de Windows 11): pestañas y dirección a todo el ancho, selector **Carpetas / VFX Library** arriba a la derecha, fila con ＋ · pipeline · Doble panel · Detalles · ⚙, y Subcarpetas / Filtrar / Ordenar / Ver / ⋯ en la barra de abajo.
- **Acceso rápido por modo**: uno para Carpetas y otro para la VFX Library, arriba del panel izquierdo.
- **Árbol de la VFX Library** con líneas en otro color (configurable) y path tracing; sigue a la pestaña activa.
- **Tags rápidos** en la VFX Library (Humo, Fuego, Explosión…): filtran toda la rama por nombre, carpeta o tag. Editables.
- **Arrastrar entre los dos mundos**: soltar archivos en las carpetas de los árboles; al arrastrar sobre un tab se muestra su árbol.
- **Botón de colores** con los modos (manual, por proyecto, por nombre, ambos) en lugar del combo.

## 0.6.0
- **Este equipo**: discos y ubicaciones de red con barras de uso, como en Windows 11 (también en la barra de dirección y al subir desde la raíz de un disco).
- **Panel izquierdo en dos tabs**: Carpetas / VFX Library, sincronizados con el modo del panel central.
- **Pipeline** horizontal sobre el panel central por defecto (también panel izquierdo u oculto).
- **Carpetas amarillas** estilo Windows por defecto; el celeste queda como opción en ⚙ › Colores.

## 0.5.0
- **Viewer: AOVs / canales de EXR**: selector de capa (beauty, alpha, depth, normales…); las capas de datos se ven sin conversión de color y normalizadas.
- **Scrub** en los thumbnails de secuencias y videos.
- **Agrupar por carpeta o tipo**; con Subcarpetas, agrupado automático por subcarpeta (estilo Found).
- **Pipeline**: nuevo nivel **Depto** (3D, Comp, DMP…) entre Shot y Task; dropdowns en el panel izquierdo, arriba u ocultos, configurable.
- **Explorador y VFX Library separados**: el panel izquierdo lleva al Explorador; la Library no sale de sus carpetas y su dirección arranca en la raíz.

## 0.4.0
- **Look Windows 11**: pestañas estilo Explorador, fila de navegación con barra de dirección y «Buscar en…», barra de comandos (Nuevo, Cortar, Copiar, Pegar, Cambiar nombre, Eliminar, Ordenar, Ver, Filtrar, Subcarpetas, Ver más), panel de Detalles conmutable, botones de vista y tamaño en la barra de estado, tema oscuro Win11 y barra de título oscura.
- **Árbol con líneas**: líneas sólidas (o punteadas), cajitas ⊞/⊟ y Tree Path Tracing (camino hasta la carpeta actual en color de acento), con grosor y color configurables.
- Árbol con scroll horizontal para rutas profundas; indicador de panel activo en doble panel.

## 0.3.0
- **VFX Library**: tab propio con viewer/player arriba y elementos abajo (grilla). Autoplay en loop al moverse con las flechas. Secuencias EXR/JPG/PNG, videos vía ffmpeg e imágenes/HDRIs. Raíces de la librería elegibles desde el panel izquierdo.
- **Subcarpetas** (Ctrl+B): sin texto muestra todos los archivos de la rama; con texto busca en la rama. Banner y carpeta relativa visibles.
- **Colores automáticos** de carpetas por proyecto (más claro en secuencias y shots) y/o por nombre (reglas editables), con selector en el panel de carpetas.
- **Árbol con líneas**, coloreadas con el color de cada carpeta.
- **Tamaño de carpetas** opcional, calculado en segundo plano.
- **Renombrar en el lugar (F2)**, también secuencias completas (cambia el padding según la cantidad de #). «Renumerar secuencia…» queda en el menú.
- Tags, rating y colecciones apagados por defecto (se prenden en Configuración).
- Fix: en la grilla no se podía arrastrar para copiar o mover.
- Fix: los combos de pipeline quedaban con datos viejos al salir del pipeline.

## 0.2.0
- Pestañas por panel (se recuerdan al cerrar) y doble panel (F9 / F6).
- Breadcrumb clickeable, con menú de subcarpetas en cada tramo.
- Operaciones de archivo: copiar / cortar / pegar (compatible con el Explorador), copia y movimiento con progreso, papelera, renombrar, **renumerar secuencias**, carpeta nueva y drag & drop entre paneles y con el Explorador.
- Librería de assets: tags, rating ★1–5, colecciones; sidebar de tags y colecciones; búsqueda con `#tag` y `★N`.
- Barra de pipeline.
- Thumbnails con OpenImageIO: HDR, TIFF de 16 y 32 bits, TX y EXR tileados con mips, DPX, PSD. Lectura por franjas para imágenes enormes.
- Previews de modelos y carpetas con imágenes del mismo nombre (sidecar).
- Build automático en GitHub Actions con selftest del exe; release en tags `v*`.

## 0.1.0
- Primera versión: secuencias agrupadas con frames faltantes, thumbnails EXR/video, colores de carpeta, búsqueda recursiva, panel de info.
