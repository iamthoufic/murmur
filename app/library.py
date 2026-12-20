"""The user's library: their voices, recordings and saved audio, in one folder they choose.

    <library>/voices/<id>/voice.json            name and creation date
    <library>/voices/<id>/recordings/           lines read in the app (WAV) and clips.json
    <library>/voices/<id>/uploads/              recordings they already had
    <library>/voices/<id>/training/<job>/       training.zip + notebook go out, progress.json + voice.zip come back
    <library>/audio/                            generated audio they saved

The folder can sit on this computer or inside a cloud app's synced folder (Google Drive, iCloud Drive, Dropbox and others,
see clouds.py), which then syncs it to their own account.
Trained voices are unpacked to data/voices/<id>/<job>/, so speaking never depends on the cloud.
"""
import json
import io
import os
import pickle
import re
import shutil
import subprocess
import threading
import time
import unicodedata
import wave
import zipfile
from pathlib import Path

import clouds
import platforms
from settings import APP, DATA, HOME, LOCK, SETTINGS, read_json, write_json

DELIVERIES = ("natural", "warm", "excited", "curious", "story")
AUDIO = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac", ".opus", ".webm"}
PROMPTS = {f"p{i:02d}": {"delivery": d, "text": t}
           for i, (d, t) in enumerate(json.loads((APP / "prompts.json").read_text(encoding="utf-8")), 1)}
CACHE = DATA / "voices"
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,40}")
JOB = re.compile(r"\d{8}-\d{6}")


class LibraryError(Exception):
    pass


# ---------- Where the library is ----------

def drive_folder():
    """'My Drive' of Google Drive for desktop, if it is installed and signed in."""
    return clouds.folder("drive")


def pc_folder():
    """The user's home folder, or the app's own drive when the app isn't on the system drive (Windows)."""
    if os.environ.get("MURMUR_PC"):
        return Path(os.environ["MURMUR_PC"])
    if platforms.SYSTEM != "windows" or HOME.drive == Path.home().drive:
        return Path.home() / "Murmur Library"
    return Path(HOME.anchor) / "Murmur Library"


def root():
    if not SETTINGS["library"]:
        raise LibraryError("Choose where to keep your recordings first.")
    path = Path(SETTINGS["library"])
    if not path.is_dir():
        app = clouds.name_of(clouds.which(path, SETTINGS["cloud"]))
        raise LibraryError(f"Your library folder isn't available right now. Open {app} first, then try again." if app else
                           "Your library folder isn't available right now. If it's on a drive you unplugged, plug it back in.")
    return path


def in_drive(path):
    """The path below My Drive, or None when it isn't in Drive."""
    drive = drive_folder()
    try:
        return Path(path).resolve().relative_to(drive.resolve()).as_posix() if drive else None
    except (ValueError, OSError):
        return None


def move_to(path, copy, cloud=""):
    path = Path(path)
    old = Path(SETTINGS["library"]) if SETTINGS["library"] else None
    (path / "voices").mkdir(parents=True, exist_ok=True)
    (path / "audio").mkdir(exist_ok=True)
    if copy and old and old.is_dir() and old.resolve() != path.resolve():
        if old.resolve() in path.resolve().parents:
            raise LibraryError("Choose a folder outside your current library.")
        for src in [*(old / "voices").glob("*"), *(old / "audio").glob("*")]:
            dst = path / src.parent.name / src.name
            if dst.exists():
                continue                                               # never overwrite what is already there
            part = dst.with_name(dst.name + ".part")
            if src.is_dir():
                shutil.rmtree(part, ignore_errors=True)
                shutil.copytree(src, part)
            else:
                shutil.copyfile(src, part)
            os.replace(part, dst)
    SETTINGS.change(library=str(path), cloud=clouds.which(path, cloud))


# ---------- Voices ----------

def folder(voice):
    if not ID.fullmatch(voice or ""):
        raise LibraryError("That voice doesn't exist.")
    path = root() / "voices" / voice
    if not (path / "voice.json").exists():
        raise LibraryError("That voice doesn't exist.")
    return path


def create(name):
    name = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f]", " ", name)).strip()[:40]
    if not name:
        raise LibraryError("Give your voice a name.")
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:30] or "voice"
    with LOCK:
        voice, n = base, 2
        while (root() / "voices" / voice).exists():
            voice, n = f"{base}-{n}", n + 1
        path = root() / "voices" / voice
        (path / "recordings").mkdir(parents=True)
        write_json(path / "voice.json", {"name": name, "created": time.strftime("%Y-%m-%d")})
    return voice


def delete(voice):
    path = folder(voice)
    shutil.rmtree(path)
    shutil.rmtree(CACHE / voice, ignore_errors=True)


def clips(voice):
    path = folder(voice) / "recordings"
    saved = read_json(path / "clips.json", {}) or {}
    return {k: v for k, v in saved.items() if k in PROMPTS and (path / f"{k}.wav").exists()}


def clip_path(voice, clip):
    path = folder(voice) / "recordings" / f"{clip}.wav"
    if clip not in PROMPTS or not path.exists():
        raise LibraryError("That recording doesn't exist.")
    return path


def save_clip(voice, clip, body):
    if clip not in PROMPTS:
        raise LibraryError("That line doesn't exist.")
    path = folder(voice) / "recordings"
    path.mkdir(exist_ok=True)
    part = path / f"{clip}.part"
    part.write_bytes(body)
    try:
        with wave.open(str(part)) as w:
            seconds = w.getnframes() / w.getframerate()
            good = w.getnchannels() == 1 and w.getsampwidth() == 2
    except (wave.Error, EOFError, ZeroDivisionError):
        good = False
    if not good or not .5 < seconds < 40:
        part.unlink()
        raise LibraryError("That recording couldn't be read. Try it again.")
    os.replace(part, path / f"{clip}.wav")
    with LOCK:
        saved = read_json(path / "clips.json", {}) or {}
        saved[clip] = {**PROMPTS[clip], "seconds": round(seconds, 2)}
        write_json(path / "clips.json", saved)


def delete_clip(voice, clip):
    clip_path(voice, clip).unlink()


def uploads(voice):
    path = folder(voice) / "uploads"
    lengths = read_json(path / "lengths.json", {}) or {}
    return [{"name": p.name, "seconds": lengths.get(p.name, 0)}
            for p in sorted(path.glob("*")) if p.suffix.lower() in AUDIO] if path.is_dir() else []


def new_upload(voice, name):
    """A free file name for an uploaded recording."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(name.replace("\\", "/")).name).strip(" .")
    stem, ending = Path(name).stem[:60] or "recording", Path(name).suffix.lower()
    if ending not in AUDIO:
        raise LibraryError("Use an audio file: WAV, MP3, M4A, FLAC, OGG or AAC.")
    path = folder(voice) / "uploads"
    path.mkdir(exist_ok=True)
    return unused(path / f"{stem}{ending}")


def unused(path):
    n, first = 2, path
    while path.exists():
        path, n = first.with_name(f"{first.stem}-{n}{first.suffix}"), n + 1
    return path


def set_length(voice, name, seconds):
    with LOCK:
        path = folder(voice) / "uploads" / "lengths.json"
        write_json(path, {**(read_json(path, {}) or {}), name: round(max(0, min(86400, seconds)), 1)})


def delete_upload(voice, name):
    if name not in [u["name"] for u in uploads(voice)]:
        raise LibraryError("That file doesn't exist.")
    (folder(voice) / "uploads" / name).unlink()


# ---------- Training: files go out to Colab, a finished voice comes back ----------

def jobs(voice):
    path = folder(voice) / "training"
    return sorted((p for p in path.glob("*") if JOB.fullmatch(p.name)), reverse=True) if path.is_dir() else []


def cloud_id(path):
    """Google Drive for desktop stores each file's Drive id next to it. None until the file has been uploaded."""
    value = ""
    if platforms.SYSTEM == "windows":
        try:
            with open(f"{path}:user.drive.id", encoding="utf-8") as f:     # an NTFS stream
                value = f.read()
        except (OSError, UnicodeDecodeError):
            return None
    elif platforms.SYSTEM == "mac":
        try:
            value = subprocess.run(["xattr", "-p", "com.google.drivefs.item-id#S", str(path)], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return None
    value = value.strip("\0 \n")
    return value if re.fullmatch(r"[\w-]{20,}", value) and not value.startswith("local") else None


def start_training(voice):
    path, read, sent = folder(voice), clips(voice), uploads(voice)
    if not read and not sent:
        raise LibraryError("Record some lines or add a recording first.")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    job = path / "training" / stamp
    job.mkdir(parents=True)
    about = {"id": voice, "name": read_json(path / "voice.json")["name"], "uploads": [u["name"] for u in sent],
             "clips": [{"file": f"{k}.wav", "text": v["text"], "delivery": v["delivery"]} for k, v in sorted(read.items())]}
    temp = DATA / "tmp" / f"{voice}-{stamp}.zip"                       # build here: zipping straight into Drive is slow
    temp.parent.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_STORED) as z:
            z.writestr("about.json", json.dumps(about, ensure_ascii=False))
            for c in about["clips"]:
                z.write(path / "recordings" / c["file"], "clips/" + c["file"])
            for name in about["uploads"]:
                z.write(path / "uploads" / name, "uploads/" + name)
        shutil.copyfile(temp, job / "training.zip")
    finally:
        temp.unlink(missing_ok=True)
    place = in_drive(job)
    notebook = (APP / "train.ipynb").read_text(encoding="utf-8")
    for key, value in (("@@VOICE@@", voice), ("@@JOB@@", stamp), ("@@DRIVE@@", place or "")):
        notebook = notebook.replace(key, json.dumps(json.dumps(value, ensure_ascii=False))[1:-1])   # a Python string inside JSON
    (job / f"Train {voice}.ipynb").write_text(notebook, encoding="utf-8")
    write_json(job / "job.json", {"drive": place is not None, "clips": len(read), "uploads": len(sent)})
    return stamp


def training(voice):
    """Where the newest training stands."""
    for job in jobs(voice)[:1]:
        info = read_json(job / "job.json")
        if not info:
            return None                                                # an imported voice, not a training
        progress = read_json(job / "progress.json", {}) or {}
        note = cloud_id(job / f"Train {voice}.ipynb") if info["drive"] else None
        synced = bool(note and cloud_id(job / "training.zip"))
        unsure = info["drive"] and not synced and platforms.SYSTEM != "windows" and time.time() - (job / "job.json").stat().st_mtime > 90
        return {"job": job.name, "drive": info["drive"], "synced": synced or unsure, "find": unsure, "folder": str(job),
                "colab": f"https://colab.research.google.com/drive/{note}" if synced else "https://colab.research.google.com/",
                "step": progress.get("step", 0), "steps": progress.get("steps", 0), "label": str(progress.get("label", ""))[:200],
                "failed": bool(progress.get("failed")), "done": (job / "voice.zip").exists()}
    return None


def cancel_training(voice):
    for job in jobs(voice)[:1]:
        if (job / "job.json").exists() and not (job / "voice.zip").exists():
            shutil.rmtree(job)


def model(voice):
    """The newest trained voice that is unpacked on this PC."""
    for path in sorted((CACHE / voice).glob("*"), reverse=True):
        if JOB.fullmatch(path.name) and (path / "voice.json").exists():
            return path
    return None


# A trained voice is two PyTorch files, and PyTorch files are pickles, which can run code when loaded.
# Genuine voices only ever name these; a file that names anything else is refused before the engine sees it.
SAFE = {("collections", "OrderedDict"), ("torch._utils", "_rebuild_tensor_v2"), ("utils", "HParams"),
        *(("torch", f"{k}Storage") for k in ("Half", "Float", "BFloat16", "Double", "Long", "Int", "Short", "Char", "Byte", "Bool"))}


class Inspector(pickle.Unpickler):
    """Reads a pickle without running it: every name it asks for must be in SAFE, and is replaced by a harmless stand-in."""

    class Thing(dict):
        def __init__(self, *a, **k):
            pass

        def __setstate__(self, state):
            pass

    def find_class(self, module, name):
        if (module, name) not in SAFE:
            raise LibraryError(f"That voice file contains code ({module}.{name}), so it wasn't opened.")
        return self.Thing if name in ("OrderedDict", "HParams") else (lambda *a, **k: None)

    def persistent_load(self, pid):
        return None


def check_weights(path):
    """A PyTorch file in the zip format with one data.pkl that names only what voices are made of."""
    try:
        with zipfile.ZipFile(path) as z:
            pickles = [n for n in z.namelist() if n.endswith(".pkl")]
            if len(pickles) != 1 or not pickles[0].endswith("/data.pkl"):
                raise LibraryError("That voice file isn't in the expected format, so it wasn't opened.")
            Inspector(io.BytesIO(z.read(pickles[0]))).load()
    except (zipfile.BadZipFile, pickle.UnpicklingError, EOFError, ValueError, TypeError, AttributeError, IndexError, KeyError) as e:
        raise LibraryError("That voice file isn't in the expected format, so it wasn't opened.") from e


def unpack(bundle, target):
    """Unpack a trained voice. Only the files a voice is made of are taken, under names chosen here."""
    part = target.with_name(target.name + ".part")
    shutil.rmtree(part, ignore_errors=True)
    (part / "refs").mkdir(parents=True)
    try:
        with zipfile.ZipFile(bundle) as z:
            names = set(z.namelist())
            if "voice.json" not in names or sum(i.file_size for i in z.infolist()) > 4e9:
                raise LibraryError("That isn't a Murmur voice file.")
            about = json.loads(z.read("voice.json"))
            refs = {}
            for d in DELIVERIES:
                ref = about["refs"].get(d)
                if ref and f"refs/{d}.wav" in names:
                    (part / "refs" / f"{d}.wav").write_bytes(z.read(f"refs/{d}.wav"))
                    refs[d] = str(ref["text"])
            if "natural" not in refs:
                raise LibraryError("That voice file is missing its reference recording.")
            for name in ("sovits.pth", "gpt.ckpt"):
                with z.open(name) as src, open(part / name, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)               # also checks the file isn't damaged
                check_weights(part / name)
        write_json(part / "voice.json", {"name": str(about["name"])[:40], "refs": refs})
    except (KeyError, ValueError, TypeError, AttributeError, zipfile.BadZipFile) as e:
        shutil.rmtree(part, ignore_errors=True)
        raise LibraryError("That voice file is damaged or isn't from Murmur.") from e
    except BaseException:
        shutil.rmtree(part, ignore_errors=True)
        raise
    shutil.rmtree(target, ignore_errors=True)
    os.replace(part, target)


def import_voice(bundle):
    """Add a voice.zip made on another PC."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    trial = DATA / "tmp" / f"import-{stamp}"
    unpack(bundle, trial)
    voice = create(read_json(trial / "voice.json")["name"])
    job = root() / "voices" / voice / "training" / stamp
    job.mkdir(parents=True)
    shutil.copyfile(bundle, job / "voice.zip")
    (CACHE / voice).mkdir(parents=True, exist_ok=True)
    os.replace(trial, CACHE / voice / stamp)
    return voice


def summary(voice):
    path, have = folder(voice), model(voice)
    read, sent = clips(voice), uploads(voice)
    return {"id": voice, "name": read_json(path / "voice.json")["name"], "clips": {k: v["seconds"] for k, v in read.items()}, "uploads": sent,
            "seconds": round(sum(v["seconds"] for v in read.values()) + sum(u["seconds"] for u in sent), 1),
            "trained": have.name if have else None, "deliveries": list(read_json(have / "voice.json")["refs"]) if have else [],
            "training": training(voice)}


def voices():
    out = []
    for path in sorted((root() / "voices").glob("*/voice.json")):
        try:
            out.append(summary(path.parent.name))
        except (LibraryError, OSError, KeyError, TypeError):
            continue
    return out


class Watcher(threading.Thread):
    """Picks up finished voices: from the library (Google Drive syncs them in) or from Downloads (every other way)."""

    def __init__(self, arrived):
        super().__init__(daemon=True)
        self.arrived, self.bad = arrived, {}

    def run(self):
        while True:
            try:
                for path in (root() / "voices").glob("*/voice.json"):
                    self.check(path.parent.name)
            except (LibraryError, OSError):
                pass
            time.sleep(4)

    def check(self, voice):
        for job in jobs(voice)[:1]:
            bundle = job / "voice.zip"
            if not bundle.exists():
                name = f"murmur-{voice}-{job.name}.zip"
                found = platforms.downloads() / name
                if not (found.exists() and zipfile.is_zipfile(found)):
                    return
                part = bundle.with_name("voice.part")
                shutil.copyfile(found, part)
                os.replace(part, bundle)
            if (CACHE / voice / job.name).exists():
                return
            mark = (bundle.stat().st_size, bundle.stat().st_mtime)
            if self.bad.get(bundle) == mark:
                return
            try:
                unpack(bundle, CACHE / voice / job.name)
            except (LibraryError, OSError) as e:
                self.bad[bundle] = mark                                 # try again only if the file changes
                print(f"[murmur] {bundle}: {e}")
                return
            self.arrived(voice)
