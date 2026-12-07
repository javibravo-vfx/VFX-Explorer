# Startup experiment v2 (updated)

Compare 0.67.2 and 0.67.2-startup-beta11 in separate portable folders with identical copies of data, cache, configuration and NAS state. Disable automatic updates for the beta during testing. Reboot before each cold run; alternate order and record at least five runs per version. Record startup.log and independently observe first visible usable window and first thumbnail grid; the idle marker is a proxy, not a paint guarantee. Use --startup-measure for unprofiled CI measurements and --startup-timing only for profiling. CI also runs an A/B step (v0.67.2 release vs this build, same runner, no flags, alternating order, 7 runs each) and writes the table to the job summary. Neither CI nor repeated launches proves cold startup performance.

Regression checks: local/mapped/NAS folders, sleeping NAS, multiple tabs with non-first saved active tab, dual panes, VFX Library, workspace restoration and selected items, PDF thumbnail/detail/hover, hover on/off and re-enable, EXR/HDR, scroll and first thumbnail latency, auto-update rollback. No merge until measured and approved. First PDF and first hover may pay deferred initialization costs.

## Beta11: antivirus A/B (no changes to antivirus settings)

Keep real-time antivirus enabled and do not add an exclusion. Use the same extracted beta11 folder, data, workspace and NAS state. In CMD after a restart, run one of these (alternate order across restarts):

```cmd
VFXExplorer.exe --startup-measure
VFXExplorer.exe --startup-measure --startup-no-prefetch
````

Save `%TEMP%\vfxexplorer_startup.log` separately after each run. Repeat at least three cold runs per mode, waiting the same time after reboot. For file-level analysis, repeat with `--startup-timing` instead; both modes use identical imports and decoder code. The report ranks files by combined stat/open/read elapsed time, including failures, skips and an in-flight operation if any. It never joins the worker at first idle, so the report can be partial. File-open timings include storage and OS/filter activity; they do not prove which part is antivirus, and they are not DLL-loader timings. Prefetch and imports overlap; do not add their elapsed times. Report file paths relative to the bundled package when frozen. Compare with beta10 (1.77/1.80 s in user tests) and the stable release (2.63/2.38 s), but don't compare profiled and unprofiled runs as equivalent. Keep NumPy/OpenImageIO and all existing dependencies unchanged until evidence identifies a safe optimization.

## Beta12: prioritize OpenBLAS, then compare DirectWrite

Beta11 user logs: prefetch on 1.64 s, off 1.99 s; a 19.6 MiB OpenBLAS DLL took 388.9 ms to open and 3.6 ms to read. This is a single pair, not an antivirus-exclusive measurement. Keep all package binaries intact.

Run the following from the SAME portable folder, rebooting before each cold run, with antivirus enabled, no exclusions, identical data/paths/NAS and the same wait after reboot. Alternate order on subsequent repeats. Save each temp log before the next run.

```cmd
VFXExplorer.exe --startup-timing --startup-prefetch=legacy
VFXExplorer.exe --startup-timing --startup-prefetch=priority
VFXExplorer.exe --startup-timing --startup-prefetch=selective
```

`legacy` reproduces beta11's prefetch order; `priority` reads the full list but moves OpenBLAS, NumPy core and OIIO/OpenEXR candidates first; `selective` omits all other speculative reads (not their real imports). `off` remains available. For unbiased timings repeat with `--startup-measure` instead of profiling. A partial plan is valid; never wait for the worker.

After deciding which strategy works best on the target machine, compare both font engines with that same strategy. Example for priority:

```cmd
set "VFX_FONT_ENGINE=gdi"
VFXExplorer.exe --startup-timing --startup-prefetch=priority
```

Reboot, then use a new CMD:

```cmd
set "VFX_FONT_ENGINE=directwrite"
VFXExplorer.exe --startup-timing --startup-prefetch=priority
```

The override applies only to that CMD session and its children; clear it with `set "VFX_FONT_ENGINE="`. DirectWrite is logged as "qt default" when no Qt override is supplied. Compare actual text rendering at 100/125/150% scale and on other monitors. No font-engine default change before testing.


## Stable release 0.67.5

Approved configuration: priority prefetch and DirectWrite by default for new configurations; preserve saved GDI preferences. Beta12 user cold measurements: 1.66 s (priority/GDI), 1.72 s (selective/GDI), 1.67 s (priority/Qt default), versus 2.63 s and 2.38 s for 0.67.2. These are profiled, individual runs, not a controlled statistical sample. Beta13 Windows CI compared 0.67.4 with the candidate: first launch 1.50 vs 1.22 s, median of seven normal warm launches 0.88 vs 0.88 s. CI is not a Windows cold reboot. The release candidate passed geometry, startup, NAS stress, GUI and updater tests. Real multi-monitor placement and cold startup on 0.67.5 remain useful follow-up checks.
