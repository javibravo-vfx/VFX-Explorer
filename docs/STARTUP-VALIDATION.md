# Fast startup experiment (0.64.2-startup-beta)

Base: main 0.64.1, commit 2cc8b4a. No thumbnail, NAS, image decoder or UI layout changes.

* PDFium is imported lazily, under the existing PDF lock. A failed import is not repeated. First PDF pays the cold import cost. NumPy and OpenImageIO remain eager on purpose.
* Startup skips rewriting an identical config snapshot, but still saves changed workspaces and migrations.
* Normal startup writes VFXExplorer_data/startup.log. `--startup-measure` writes measurements to `%TEMP%\vfxexplorer_startup.log` and closes, without cProfile. `--startup-timing` additionally profiles construction and records individual stack addWidget costs. The theme is timed separately.
* The first paint / idle marker is the existing zero-timer proxy, not a guarantee that every thumbnail has loaded or the first paint has happened.
* No widget construction has been deferred: first identify which stack incurs the cold initialization cost.

## A/B in Windows

Use independent portable directories, identical copies of config/library/cache, same workspace and drive state. Compare the 0.64.1 build and this branch. Reboot before each cold trial, wait for desktop background activity to settle, alternate order across multiple reboots. For a baseline without profiler, launch normally, copy startup.log, close. For the beta use normal startup or --startup-measure. Record medians and ranges of warm and cold starts; do not treat CI or successive launches as cold.

Record time until first usable window AND first visible thumbnail grid. Test active and sleeping NAS, local folders, PDF thumbnails, PDF details/hover, EXR/HDR preview, quick scroll, workspace switches, two panes and shortcuts. Verify same appearance and behavior. First PDF cold load may be slower; reject if objectionable. Use --startup-timing separately to identify which stack is slow; do not compare its wall time directly with unprofiled trials. CI startup runs are smoke tests, not a cold benchmark.

No production merge or release until user validates.
