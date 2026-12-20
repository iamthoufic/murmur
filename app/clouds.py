"""Cloud storage apps whose synced folder can hold the library.

Murmur never talks to these services. Each app keeps a folder on this computer in sync with the user's
own account, and Murmur only reads and writes files in that folder. Google Drive is the one Colab can
open by itself, so with it training starts in one click; with the others the training file is chosen in Colab.
"""
import json
import os
import string
from pathlib import Path

from platforms import SYSTEM

HOME = Path.home()
CLOUD = HOME / "Library" / "CloudStorage"        # where macOS puts every File Provider app


def first(*places):
    for p in places:
        try:
            if p and Path(p).is_dir():
                return Path(p)
        except OSError:
            continue
    return None


def glob(base, pattern, inside=""):
    try:
        return [p / inside if inside else p for p in sorted(Path(base).glob(pattern)) if p.is_dir()]
    except OSError:
        return []


def letters(below):
    return [Path(f"{d}:/{below}") for d in string.ascii_uppercase[2:]] if SYSTEM == "windows" else []


def google():
    if "MURMUR_DRIVE" in os.environ:                                  # used by the tests
        return Path(os.environ["MURMUR_DRIVE"]) if os.environ["MURMUR_DRIVE"] else None
    if SYSTEM == "windows":
        return first(*letters("My Drive"), HOME / "My Drive", HOME / "Google Drive" / "My Drive")
    if SYSTEM == "mac":
        return first(*glob(CLOUD, "GoogleDrive-*", "My Drive"), HOME / "Google Drive" / "My Drive", Path("/Volumes/GoogleDrive/My Drive"))
    return None


def icloud():
    if SYSTEM == "mac":
        return first(HOME / "Library" / "Mobile Documents" / "com~apple~CloudDocs")
    return first(HOME / "iCloudDrive") if SYSTEM == "windows" else None


def onedrive():
    if SYSTEM == "windows":
        return first(*(os.environ.get(k) for k in ("OneDriveConsumer", "OneDrive", "OneDriveCommercial")), HOME / "OneDrive")
    if SYSTEM == "mac":
        return first(*glob(CLOUD, "OneDrive*"), HOME / "OneDrive")
    return first(HOME / "OneDrive")                                   # the community client's default


def dropbox():
    infos = [Path(os.environ.get(k, "")) / "Dropbox" / "info.json" for k in ("APPDATA", "LOCALAPPDATA") if os.environ.get(k)] \
        if SYSTEM == "windows" else [HOME / ".dropbox" / "info.json"]
    for info in infos:                                                # Dropbox writes where its folder is
        try:
            data = json.loads(info.read_text(encoding="utf-8"))
            found = first(*(data[k]["path"] for k in ("personal", "business") if k in data))
            if found:
                return found
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return first(*glob(CLOUD, "Dropbox*"), HOME / "Dropbox")


def proton():
    if SYSTEM == "windows":
        return first(*glob(HOME / "Proton Drive", "*", "My files"), HOME / "Proton Drive")
    if SYSTEM == "mac":
        return first(*glob(CLOUD, "ProtonDrive-*", "My files"), *glob(CLOUD, "ProtonDrive-*"))
    return None


def idrive():
    return first(HOME / "IDrive-Sync", HOME / "IDriveSync", HOME / "IDrive Sync", *letters("IDrive-Sync"))


def box():
    return first(*glob(CLOUD, "Box-Box"), HOME / "Box") if SYSTEM != "linux" else None


def mega():
    return first(HOME / "MEGA", HOME / "MEGAsync", HOME / "Documents" / "MEGA", HOME / "Documents" / "MEGAsync")


def pcloud():
    if SYSTEM == "windows":                                           # pCloud Drive mounts as P: by default
        return first(HOME / "pCloudDrive", *([Path("P:/")] if Path("P:/pCloud Backup").is_dir() else []))
    return first(HOME / "pCloud Drive", HOME / "pCloudDrive")


def nextcloud():
    return first(HOME / "Nextcloud", *glob(CLOUD, "Nextcloud*"))


# id, name, finder, the systems it has an app for, and its colour for the icon
PROVIDERS = [
    ("drive", "Google Drive", google, {"windows", "mac"}),
    ("icloud", "iCloud Drive", icloud, {"windows", "mac"}),
    ("onedrive", "OneDrive", onedrive, {"windows", "mac", "linux"}),
    ("dropbox", "Dropbox", dropbox, {"windows", "mac", "linux"}),
    ("proton", "Proton Drive", proton, {"windows", "mac"}),
    ("idrive", "IDrive", idrive, {"windows", "mac"}),
    ("box", "Box", box, {"windows", "mac"}),
    ("mega", "MEGA", mega, {"windows", "mac", "linux"}),
    ("pcloud", "pCloud", pcloud, {"windows", "mac", "linux"}),
    ("nextcloud", "Nextcloud", nextcloud, {"windows", "mac", "linux"}),
]
IDS = {p[0] for p in PROVIDERS}


def folder(cloud):
    """The synced folder of this app on this computer, or None."""
    for pid, _, find, systems in PROVIDERS:
        if pid != cloud:
            continue
        if "MURMUR_CLOUDS" in os.environ:                             # tests: {"dropbox": "path", ...}
            spot = json.loads(os.environ["MURMUR_CLOUDS"]).get(pid)
            return Path(spot) if spot else google() if pid == "drive" else None
        if pid != "drive" and os.environ.get("MURMUR_DATA"):
            return None                                               # tests must not find the real ones
        return find() if SYSTEM in systems else None
    return None


def name_of(cloud):
    return next((n for pid, n, *_ in PROVIDERS if pid == cloud), "")


def found():
    """Every app the page can offer, found or not."""
    out = []
    for pid, title, _, systems in PROVIDERS:
        try:
            spot = folder(pid)
        except Exception:                                             # a strange setup must never break the page
            spot = None
        out.append({"id": pid, "name": title, "found": bool(spot), "path": str(spot / "Murmur") if spot else "",
                    "app": SYSTEM in systems, "colab": pid == "drive"})
    return out


def which(path, hint=""):
    """The app a library folder syncs through, or ''. `hint` is what the user said when they chose the folder."""
    try:
        path = Path(path).resolve()
    except OSError:
        return hint if hint in IDS else ""
    for pid, *_ in PROVIDERS:
        spot = folder(pid)
        try:
            if spot and (path == spot.resolve() or spot.resolve() in path.parents):
                return pid
        except OSError:
            continue
    return hint if hint in IDS else ""
