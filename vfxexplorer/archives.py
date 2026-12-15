"""Windows GUI archivers. Imported only when building the file context menu."""
import os
from functools import lru_cache


def _registered(folder, exe):
    import winreg
    keys = [(rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}", ("",))]
    if folder in ("WinRAR", "7-Zip"):
        for prefix in ("SOFTWARE", r"SOFTWARE\WOW6432Node"):
            keys.append((prefix + "\\" + folder, ("exe64", "exe32") if folder == "WinRAR"
                         else ("Path64", "Path", "Path32")))
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for key, names in keys:
            try:
                with winreg.OpenKey(hive, key) as handle:
                    for name in names:
                        try:
                            value = os.path.expandvars(winreg.QueryValueEx(handle, name)[0].strip('"'))
                            yield os.path.join(value, exe) if name.startswith("Path") else value
                        except (OSError, AttributeError):
                            continue
            except OSError:
                continue


@lru_cache(maxsize=1)
def installed():
    if os.name != "nt":
        return ()
    result = []
    for name, folder, exe in (("WinRAR", "WinRAR", "WinRAR.exe"), ("7-Zip", "7-Zip", "7zG.exe"),
                              ("Bandizip", "Bandizip", "Bandizip.exe")):
        candidates = list(_registered(folder, exe))
        candidates.extend(os.path.join(os.environ[key], folder, exe)
                          for key in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "LOCALAPPDATA")
                          if os.environ.get(key))
        for path in dict.fromkeys(candidates):
            if os.path.isabs(path) and not path.startswith(("\\\\", "//")) and os.path.isfile(path):
                result.append((name, path))
                break
    return tuple(result)


def extract(tool, archive, dest, prompt=False):
    if tool == "WinRAR":
        return ["x", "-ad" if prompt else "-o-", archive, os.path.join(dest, "")]
    if tool == "7-Zip":
        return ["x", "-ad" if prompt else "-aos", "-o" + dest, archive]
    return ["x", "-aos", "-o:" + dest, archive]


def compress(tool, target, files, prompt=False):
    args = ["a"]
    if tool == "WinRAR":
        args.append("-ep1")
        if target.lower().endswith(".zip"):
            args.append("-afzip")
    elif tool == "7-Zip" and prompt:
        args.append("-ad")
    return args + [target] + files
