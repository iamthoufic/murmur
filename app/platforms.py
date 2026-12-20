"""What differs between Windows, macOS and Linux, in one place."""
import functools
import os
import shutil
import subprocess
import sys
from pathlib import Path

SYSTEM = {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")
NAMES = {"windows": "Windows", "mac": "macOS", "linux": "Linux"}
HIDE = getattr(subprocess, "CREATE_NO_WINDOW", 0)        # no console window flashing up on Windows


def name():
    return NAMES[SYSTEM]


def details():
    """What the page shows about this computer."""
    import platform
    out = {"id": SYSTEM, "name": name(), "arch": platform.machine().lower()}
    if SYSTEM == "mac":
        out["version"] = platform.mac_ver()[0]
        out["apple_silicon"] = out["arch"] in ("arm64", "aarch64")
    elif SYSTEM == "linux":
        try:
            info = dict(line.rstrip().split("=", 1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line)
            out["version"] = info.get("PRETTY_NAME", "").strip('"')
        except OSError:
            out["version"] = ""
        out["wsl"] = "microsoft" in platform.release().lower()
    else:
        out["version"] = platform.release()
    return out


def open_folder(path):
    path = str(path)
    if SYSTEM == "windows":
        os.startfile(path)
        return
    tool = "open" if SYSTEM == "mac" else shutil.which("xdg-open") or shutil.which("gio")
    if not tool:
        raise OSError(f"There's no file manager to open. The folder is {path}")
    subprocess.Popen([tool, "open", path] if tool.endswith("gio") else [tool, path],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def pick_folder(title):
    """The system's own folder window. Empty string when cancelled; None when there is no way to show one."""
    if SYSTEM == "mac":                                   # always there, and looks native
        script = f'POSIX path of (choose folder with prompt "{title.replace(chr(34), "")}")'
        done = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        return done.stdout.strip().rstrip("/") if done.returncode == 0 else ""
    if SYSTEM == "linux":
        for tool in (["zenity", "--file-selection", "--directory", f"--title={title}"],
                     ["kdialog", "--getexistingdirectory", str(Path.home()), "--title", title]):
            if shutil.which(tool[0]):
                done = subprocess.run(tool, capture_output=True, text=True)
                return done.stdout.strip() if done.returncode == 0 else ""
    code = ("import sys, tkinter as t; from tkinter import filedialog as f; r = t.Tk(); r.withdraw(); r.attributes('-topmost', True); "
            "sys.stdout.reconfigure(encoding='utf-8'); print(f.askdirectory(parent=r, title=sys.argv[1]))")
    done = subprocess.run([sys.executable, "-I", "-c", code, title], capture_output=True, text=True, encoding="utf-8")
    return done.stdout.strip() if done.returncode == 0 else None


@functools.lru_cache(maxsize=1)
def cores():
    """Physical cores: the speed sweet spot for PyTorch on a processor."""
    try:
        if SYSTEM == "windows":
            out = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor | Measure-Object NumberOfCores -Sum).Sum"],
                                 capture_output=True, text=True, timeout=15, creationflags=HIDE).stdout
            return max(1, int(out.strip()))
        if SYSTEM == "mac":
            out = subprocess.run(["sysctl", "-n", "hw.perflevel0.physicalcpu"], capture_output=True, text=True, timeout=5).stdout.strip() \
                or subprocess.run(["sysctl", "-n", "hw.physicalcpu"], capture_output=True, text=True, timeout=5).stdout.strip()
            return max(1, int(out))                       # Apple Silicon: the performance cores only
        pairs = {tuple(line.split(",")[:2]) for line in
                 subprocess.run(["lscpu", "-p=CORE,SOCKET"], capture_output=True, text=True, timeout=5).stdout.splitlines() if line[:1].isdigit()}
        return max(1, len(pairs))
    except (OSError, ValueError, subprocess.SubprocessError):
        return max(1, (os.cpu_count() or 2) // 2)


def downloads():
    """Where the browser saves files. Linux may move it (xdg-user-dirs)."""
    if os.environ.get("MURMUR_DOWNLOADS"):
        return Path(os.environ["MURMUR_DOWNLOADS"])
    if SYSTEM == "linux" and shutil.which("xdg-user-dir"):
        try:
            out = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=5).stdout.strip()
            if out and Path(out).is_dir() and Path(out) != Path.home():
                return Path(out)
        except (OSError, subprocess.SubprocessError):
            pass
    return Path.home() / "Downloads"


def same_disk(a, b):
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return Path(a).anchor == Path(b).anchor
