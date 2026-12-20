"""The Danger zone: free engine space, remove the engine, or start over. One job at a time, in the background.

Free up space moves the parts of the engine that only training uses into a holding folder, restarts the engine and
has it say a word. Only if that works are they deleted; otherwise everything is put back.
Nothing here touches recordings or uploads: they are what a voice is trained from.
"""
import os
import re
import shutil
import threading
import time
from pathlib import Path

import library
import platforms
from engine import FOUND, EngineError, engine_home, find_engine
from settings import DATA, read_json, write_json

MARK = "murmur.json"          # written by the installer: only engines Murmur installed are ever deleted
LITE = "murmur-lite.json"
HOLD = ".murmur-removed"
TRAINING_ONLY = [             # used by the training web UI and its data tools, never by api_v2.py
    "tools/uvr5/uvr5_weights",                                   # vocal separation models
    "tools/asr/models",                                          # speech recognition models
    "tools/damo_asr/models",
    "GPT_SoVITS/pretrained_models/s2D488k.pth",                  # discriminators: only used while training
    "GPT_SoVITS/pretrained_models/gsv-v2final-pretrained/s2D2333k.pth",
    "GPT_SoVITS/pretrained_models/s2G488k.pth",                  # version 1 base models; Murmur runs version 2
    "GPT_SoVITS/pretrained_models/s1bert25hz-2kh-longer-epoch=68e-step=50232.ckpt",
    "logs", "output", "TEMP",
]


def size(path):
    path = Path(path)
    if path.is_file():
        return path.stat().st_size
    total = 0
    for base, _, files in os.walk(path):
        for f in files:
            try:
                total += os.stat(os.path.join(base, f)).st_size
            except OSError:
                pass
    return total


def owned(folder):
    return bool(folder) and (folder / MARK).exists()


def downloads(voice):
    """Voice files the Colab notebook saved to Downloads, when training without Drive: murmur-<voice>-<job>.zip."""
    place = Path(os.environ.get("MURMUR_DOWNLOADS") or Path.home() / "Downloads")
    name = re.compile(rf"murmur-{re.escape(voice)}-\d{{8}}-\d{{6}}\.zip")
    return [p for p in place.glob(f"murmur-{voice}-*.zip") if name.fullmatch(p.name)]


class Cleaner:
    def __init__(self, engine, reload):
        self.engine, self.reload = engine, reload
        self.phase, self.error, self.done, self.thread = "", "", "", None

    def state(self):
        return {"phase": self.phase, "error": self.error, "done": self.done}

    def sizes(self):
        """What each button would remove. Walks the engine, so only asked for when Settings opens."""
        folder = find_engine()
        out = {"engine": None, "models": 0, "audio": 0, "audio_files": 0}
        if folder:
            lite = read_json(folder / LITE)
            out["engine"] = {"path": str(folder), "owned": owned(folder), "bytes": size(folder), "lite": lite,
                             "slim": sum(size(folder / p) for p in TRAINING_ONLY if (folder / p).exists())}
        try:
            for v in library.voices():
                out["models"] += size(library.CACHE / v["id"]) + sum(size(j) for j in library.jobs(v["id"]))
            files = [p for p in (library.root() / "audio").glob("*") if p.suffix.lower() in library.AUDIO]
            out["audio"], out["audio_files"] = sum(p.stat().st_size for p in files), len(files)
        except (library.LibraryError, OSError):
            pass
        return out

    def start(self, job):
        if self.thread and self.thread.is_alive():
            raise EngineError("Murmur is still finishing the last one.")
        self.error, self.done = "", ""
        self.thread = threading.Thread(target=self.run, args=(job,), daemon=True)
        self.thread.start()

    def run(self, job):
        try:
            {"slim": self.slim, "remove": self.remove, "reset": self.reset}[job]()
        except (EngineError, library.LibraryError, OSError) as e:
            self.error = str(e)
            print(f"[murmur] {job}: {e}")
        finally:
            self.phase = ""

    # ---------- Free up space ----------

    def slim(self):
        folder = find_engine()
        if not owned(folder):
            raise EngineError("Murmur only changes an engine it installed itself.")
        if platforms.SYSTEM != "windows":
            raise EngineError(f"There's nothing to free: on {platforms.name()}, Murmur only installs what speaking uses.")
        model = self.engine.model
        if model is None:
            raise EngineError("Train or open a voice first, so Murmur can check the engine still speaks afterwards.")
        hold = folder / HOLD
        self.phase = "moving"
        self.engine.use(None)                                  # the engine must not hold any of these files open
        moved = []
        try:
            for rel in TRAINING_ONLY:
                src = folder / rel
                if src.exists():
                    dst = hold / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(src, dst)
                    moved.append(rel)
            self.phase = "checking"
            if not self.speaks(model):
                raise EngineError("The engine didn't speak without those files, so they were put back. Nothing changed.")
        except BaseException:
            self.engine.use(None)
            for rel in moved:
                try:
                    (folder / rel).parent.mkdir(parents=True, exist_ok=True)
                    os.replace(hold / rel, folder / rel)
                except OSError:
                    pass
            shutil.rmtree(hold, ignore_errors=True)
            self.reload()
            raise
        self.phase = "deleting"
        freed = size(hold)
        shutil.rmtree(hold, ignore_errors=True)
        before = read_json(folder / LITE) or {}
        write_json(folder / LITE, {"freed": freed + before.get("freed", 0), "date": time.strftime("%Y-%m-%d")})
        self.done = f"Freed {freed / 1e9:.1f} GB" if freed >= 1e9 else f"Freed {max(1, round(freed / 1e6))} MB"
        self.done += ". Murmur still speaks exactly as before."

    def speaks(self, model):
        self.engine.use(model)
        for _ in range(900):                                   # the processor can take minutes to load
            if self.engine.state == "ready":
                try:
                    self.engine.tts("Testing.", "natural", 1, 0.8, 1)
                    return True
                except (EngineError, OSError):
                    return False
            if self.engine.state in ("error", "missing"):
                return False
            time.sleep(1)
        return False

    # ---------- Remove the engine ----------

    def remove(self):
        folder = find_engine()
        if folder and not owned(folder):
            raise EngineError(f"This engine wasn't installed by Murmur, so Murmur won't delete it. It's in {folder}.")
        self.phase = "removing"
        self.engine.use(None)
        if folder:
            self.delete(folder)
        for leftover in (engine_home() / "GPT-SoVITS-download.part", engine_home() / "unpacking", DATA / "engine_config.yaml"):
            if leftover.is_dir():
                shutil.rmtree(leftover, ignore_errors=True)
            else:
                leftover.unlink(missing_ok=True)
        FOUND["path"], FOUND["looked"] = None, 0.0
        self.reload()
        if not self.done:
            self.done = "The voice engine is removed. Install it again from Voice engine whenever you like."

    def delete(self, folder):
        """Rename first, so a half-deleted engine is never mistaken for a working one."""
        gone = folder.with_name(folder.name + ".deleting")
        for wait in range(10):
            try:
                os.replace(folder, gone)
                break
            except OSError:
                if wait == 9:
                    raise EngineError("The engine is still in use. Close Murmur, open it again, then try once more.")
                time.sleep(1)
        shutil.rmtree(gone, ignore_errors=True)
        if gone.exists():
            raise EngineError(f"Some engine files couldn't be deleted. Remove {gone} yourself.")

    # ---------- Start over ----------

    def reset(self):
        self.phase = "resetting"
        self.engine.use(None)
        kept = 0
        for v in library.voices():
            path = library.folder(v["id"])
            shutil.rmtree(path / "training", ignore_errors=True)       # training.zip copies and the trained voice.zip
            for p in downloads(v["id"]):
                p.unlink(missing_ok=True)
            if v["clips"] or v["uploads"]:
                kept += 1
            else:
                shutil.rmtree(path, ignore_errors=True)                # opened from a file: nothing left to train from
        shutil.rmtree(library.CACHE, ignore_errors=True)
        for p in (library.root() / "audio").glob("*"):
            if p.is_file() and p.suffix.lower() in library.AUDIO:
                p.unlink(missing_ok=True)
        folder = find_engine()
        if folder and owned(folder):
            self.remove()
        else:
            self.reload()
        self.done = f"Done. Your recordings are kept{f' for {kept} voice' + ('s' if kept != 1 else '') if kept else ''}, ready to train again."
