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
