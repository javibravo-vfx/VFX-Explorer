"""Refresh versioned ZIP links using the actual latest stable GitHub release."""
import base64
import json
import re
import sys
from pathlib import Path

REPO = "javibravo-vfx/VFX-Explorer"
PREFIX = f"https://github.com/{REPO}/releases/download/"
ZIP_LINK = re.compile(
    re.escape(PREFIX) + r"v[0-9]+\.[0-9]+\.[0-9]+/VFXExplorer_[0-9]+\.[0-9]+\.[0-9]+_Windows_x64_Portable\.zip"
)


def update_payload(release, readme):
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("Expected a stable published release")
    tag = release["tag_name"]
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError(f"Unexpected release tag: {tag}")
    filename = f"VFXExplorer_{tag[1:]}_Windows_x64_Portable.zip"
    expected = f"{PREFIX}{tag}/{filename}"
    assets = [a for a in release["assets"] if a["name"] == filename and a["browser_download_url"] == expected]
    if len(assets) != 1:
        raise ValueError("Latest stable release has no unique portable ZIP")
    original = base64.b64decode(readme["content"]).decode("utf-8")
    updated, count = ZIP_LINK.subn(expected, original)
    if not count:
        raise ValueError("No direct download links found in README")
    if updated == original:
        return None
    return {
        "message": f"docs: refresh direct download link for {tag}",
        "branch": "main",
        "sha": readme["sha"],
        "content": base64.b64encode(updated.encode("utf-8")).decode("ascii"),
    }


if __name__ == "__main__":
    payload = update_payload(
        json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")),
        json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")),
    )
    if payload:
        print(json.dumps(payload))

