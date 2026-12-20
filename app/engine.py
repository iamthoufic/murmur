"""The voice engine (GPT-SoVITS, MIT licence): download it once, then run it on this computer.

Windows gets the official ready-made package. macOS and Linux get the same release built into a private
Python environment (see source_engine.py). Either way it is one folder that Murmur owns."""
import array
import collections
import ctypes
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

import platforms
import source_engine
from platforms import HIDE, SYSTEM, cores
from settings import DATA, HOME, SETTINGS, read_json

PACKAGE = os.environ.get("MURMUR_PACKAGE_URL") or \
    "https://huggingface.co/lj1995/GPT-SoVITS-windows-package/resolve/main/GPT-SoVITS-v2-240821.7z"
SIZE = int(os.environ.get("MURMUR_PACKAGE_SIZE") or 5744891255)
SHA256 = os.environ.get("MURMUR_PACKAGE_SHA256") or "9d9ba79de6aca0cf28a3635ccb1dbbb08b6aef362c4352e32fad99bb49e3000a"
UNPACKED, ENTRIES = 10.9e9, 54953


class EngineError(Exception):
    pass


def engine_home():
    return Path(SETTINGS["engine_dir"]) if SETTINGS["engine_dir"] else HOME / "engine"


def python_of(p):
    """The engine's own Python: bundled in the Windows package, or the private environment elsewhere."""
    return p / "runtime" / "python.exe" if SYSTEM == "windows" else source_engine.python_of(p)


def is_engine(p):
    return (p / "api_v2.py").exists() and python_of(p).exists()


FOUND = {"path": None, "looked": 0.0}


def find_engine():
    """An installed GPT-SoVITS: ours, or (on Windows) a package the user already had."""
    if FOUND["path"] and is_engine(FOUND["path"]):
        return FOUND["path"]
    if time.monotonic() - FOUND["looked"] < 5 and FOUND["looked"]:     # the page asks often
        return None
    FOUND["path"], FOUND["looked"] = None, time.monotonic()
    places = [Path(os.environ["GPT_SOVITS_DIR"])] if os.environ.get("GPT_SOVITS_DIR") else []
    tests = os.environ.get("MURMUR_DATA")                              # tests must not find the real one
    others = [HOME, *(Path(f"{d}:/") for d in "CDEFG")] if SYSTEM == "windows" else []
    for base in [engine_home()] if tests else [engine_home(), *others]:
        try:
            found = sorted(base.glob("GPT-SoVITS*"), reverse=True)
            places += [q for p in found if p.is_dir() for q in (p, *p.glob("GPT-SoVITS*"))]
        except OSError:
            continue
    FOUND["path"] = next((p for p in places if is_engine(p)), None)
    return FOUND["path"]


def has_nvidia():
    return SYSTEM != "mac" and bool(shutil.which("nvidia-smi"))


def graphics_card():
    """Name and memory (GB) of the NVIDIA card, or None."""
    if not has_nvidia():
        return None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10, creationflags=HIDE).stdout.strip().splitlines()[0]
        name, memory = out.rsplit(",", 1)
        return name.strip(), round(float(memory) / 1024, 1)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def plan(choice):
    """Where to run and how. GTX 10 and 16 cards make broken audio in half precision; newer cards are faster with it."""
    card = graphics_card()
    if choice == "cpu" or not card:
        return {"device": "cpu", "half": False, "label": "Processor"}
    name, memory = card
    return {"device": "cuda", "half": "GTX" not in name.upper() and memory >= 6, "label": f"{name}, {memory:g} GB"}


def ffmpeg():
    folder = find_engine()
    own = (folder / "ffmpeg.exe" if SYSTEM == "windows" else folder / "env" / "bin" / "ffmpeg") if folder else None
    return str(own) if own and own.exists() else shutil.which("ffmpeg")


def to_mp3(wav):
    tool = ffmpeg()
    if not tool:
        return None
    done = subprocess.run([tool, "-v", "error", "-f", "wav", "-i", "pipe:0", "-b:a", "192k", "-f", "mp3", "pipe:1"],
                          input=wav, capture_output=True, creationflags=HIDE)
    return done.stdout if done.returncode == 0 and done.stdout else None


# ---------- Install ----------

class Installer:
    """Downloads the engine only when the user presses the button. Stopping keeps what has arrived."""

    def __init__(self, installed):
        self.installed, self.thread, self.build = installed, None, None
        self.phase, self.fraction, self.error, self.cancel = "", 0.0, "", threading.Event()

    def archive(self):
        return engine_home() / "GPT-SoVITS-download.part"

    def state(self):
        part = self.archive()
        have = part.stat().st_size if part.exists() else 0
        try:
            spot = engine_home()
            while not spot.exists() and spot != spot.parent:
                spot = spot.parent
            free = shutil.disk_usage(spot).free
        except OSError:
            free = 0
        if SYSTEM != "windows":                                         # built from source: downloads about its own size
            size = int(source_engine.size_of(has_nvidia()))
            return {"phase": self.phase, "fraction": round(self.fraction, 4), "error": self.error, "folder": str(engine_home()),
                    "size": size, "unpacked": size, "have": 0, "free": free, "need": int(size * 1.6), "system": SYSTEM}
        return {"phase": self.phase, "fraction": round(self.fraction, 4), "error": self.error, "folder": str(engine_home()),
                "size": SIZE, "unpacked": int(UNPACKED), "have": have, "free": free, "need": int(SIZE - have + UNPACKED + 3e8), "system": SYSTEM}

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        s = self.state()
        if s["free"] < s["need"]:
            raise EngineError(f"There isn't enough space here. The voice engine needs about {round(s['need'] / 1e9)} GB. Choose another folder, or free up some space.")
        self.error, self.phase = "", "downloading" if SYSTEM == "windows" else "preparing"
        self.cancel.clear()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def stop(self):
        self.cancel.set()
        if self.build:
            self.build.stop()

    def run(self):
        try:
            engine_home().mkdir(parents=True, exist_ok=True)
            if SYSTEM == "windows":
                self.download()
                self.check()
                self.unpack()
            else:
                self.from_source()
            FOUND["looked"] = 0.0
            self.installed()
        except (InterruptedError, source_engine.Stopped):
            pass
        except (EngineError, OSError) as e:
            self.error = str(e) if isinstance(e, EngineError) or SYSTEM == "windows" else \
                "The install stopped because the connection dropped or the disk filled up. Press Install to try again; what has arrived is kept."
            print(f"[murmur] Install: {e}")
        self.phase = ""

    def from_source(self):
        """macOS and Linux: the same GPT-SoVITS release, built into a private Python in the engine folder."""
        def report(phase, fraction):
            self.phase, self.fraction = phase, fraction
        self.build = source_engine.Build(engine_home() / f"GPT-SoVITS-{source_engine.RELEASE}", has_nvidia(), report)
        try:
            self.build.go()
        except source_engine.Stopped:
            raise
        except RuntimeError as e:                                       # a step failed: keep the last thing it said
            last = [line for line in str(e).splitlines() if line.strip()][-1:] or ["no output"]
            raise EngineError(f"The install couldn't finish. Press Install to try again. Last message: {last[0][:240]}") from e
        finally:
            self.build = None

    def download(self):
        part, tries = self.archive(), 0
        while True:
            have = part.stat().st_size if part.exists() else 0
            self.fraction = have / SIZE
            if have == SIZE:
                return
            if have > SIZE:
                part.unlink()
                continue
            try:
                request = urllib.request.Request(PACKAGE, headers={"Range": f"bytes={have}-", "User-Agent": "Murmur"})
                with urllib.request.urlopen(request, timeout=30) as src, open(part, "ab") as dst:
                    if have and src.status != 206:                     # the server ignored the range: start over
                        dst.truncate(0)
                        have = 0
                    while block := src.read(1 << 20):
                        dst.write(block)
                        have += len(block)
                        tries, self.fraction = 0, have / SIZE
                        if self.cancel.is_set():
                            raise InterruptedError
                if have < SIZE:
                    raise ConnectionError("The connection closed early.")
            except InterruptedError:
                raise
            except OSError as e:                                       # includes every urllib error
                if e.errno == 28:
                    raise EngineError("The disk is full.") from e
                tries += 1
                if tries > 5:
                    raise EngineError("The download keeps stopping. Check your internet, then press Install again. It continues where it left off.") from e
                if self.cancel.wait(min(30, 2 ** tries)):
                    raise InterruptedError from e

    def check(self):
        self.phase, self.fraction = "checking", 0
        digest, done = hashlib.sha256(), 0
        with open(self.archive(), "rb") as f:
            while block := f.read(1 << 22):
                digest.update(block)
                done += len(block)
                self.fraction = done / SIZE
                if self.cancel.is_set():
                    raise InterruptedError
        if digest.hexdigest() != SHA256:
            self.archive().unlink()
            raise EngineError("The download was damaged, so it was removed. Press Install to download it again.")

    def unpack(self):
        self.phase, self.fraction = "unpacking", 0
        target, archive = engine_home() / "unpacking", str(self.archive())
        tools = [[str(Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "tar.exe"), "-xvf", archive, "-C", str(target)]]
        for p in (shutil.which("7z"), "C:/Program Files/7-Zip/7z.exe"):
            if p and Path(p).exists():
                tools.append([p, "x", "-y", "-bb1", f"-o{target}", archive])
        for tool in tools:
            shutil.rmtree(target, ignore_errors=True)
            target.mkdir()
            try:
                proc = subprocess.Popen(tool, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, encoding="utf-8", errors="replace", creationflags=HIDE)
            except OSError:
                continue
            for n, _ in enumerate(proc.stdout):
                self.fraction = min(1, n / ENTRIES)
                if self.cancel.is_set():
                    proc.kill()
                    proc.wait()
                    shutil.rmtree(target, ignore_errors=True)
                    raise InterruptedError
            found = next(iter(target.glob("GPT-SoVITS*")), None)
            if proc.wait() == 0 and found and is_engine(found):
                for wait in range(10):                                  # a virus scanner can hold new files for a moment
                    try:
                        os.replace(found, engine_home() / found.name)
                        break
                    except OSError:
                        if wait == 9:
                            raise
                        time.sleep(2)
                shutil.rmtree(target, ignore_errors=True)
                self.archive().unlink()
                (engine_home() / found.name / "murmur.json").write_text(        # marks it as Murmur's own, so it may be removed later
                    json.dumps({"installed": time.strftime("%Y-%m-%d"), "package": PACKAGE.rsplit("/", 1)[-1]}), encoding="utf-8")
                return
        shutil.rmtree(target, ignore_errors=True)
        raise EngineError("Windows couldn't unpack the engine. Install 7-Zip from 7-zip.org, then press Install again. The download is kept.")


# ---------- Run ----------

def die_with_me(proc):
    """Windows: make sure the engine closes (and frees the GPU) if this window is closed. Elsewhere engine_guard.py does it."""
    if os.name != "nt":
        return None
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                    ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", wintypes.DWORD),
                    ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("mem", ctypes.c_size_t * 4)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = k.CreateJobObjectW(None, None)
    info = Extended()
    info.basic.LimitFlags = 0x2000       # kill on job close
    k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
    k.AssignProcessToJobObject(job, int(proc._handle))
    return job                           # keep a reference: closing it ends the engine


class Engine:
    """Runs GPT-SoVITS with one trained voice loaded."""

    def __init__(self):
        self.state, self.message, self.url = "novoice", "", ""
        self.log = collections.deque(maxlen=300)               # kept in memory only
        self.proc = self.job = self.model = None
        self.key = ""
        self.references = {}
        self.where = {}                                         # what the engine runs on right now
        self.fallback = False                                   # the graphics card ran out of memory: use the processor
        self.lock, self.switch, self.turn = threading.Lock(), threading.RLock(), 0

    def fail(self, turn, state, message):
        with self.switch:
            if turn == self.turn:
                self.state, self.message = state, message
                print(f"[murmur] {message}")

    def use(self, model):
        """Load this trained voice (a folder made by library.unpack), or stop if it is None."""
        with self.switch:
            self.turn += 1
            self.stop()
            self.model, self.url = model, ""
            if model is None:
                self.state, self.message = "novoice", "Make your voice first."
                return
            self.state, self.message = "starting", "Loading your voice"
            if not self.fallback:
                self.where = {}
            threading.Thread(target=self.start, args=(self.turn, model), daemon=True).start()

    def start(self, turn, model):
        try:
            self.references = read_json(model / "voice.json")["refs"]
            ready = os.environ.get("MURMUR_ENGINE_URL")            # use an engine that is already running
            folder = None if ready else find_engine()
            if ready:
                self.url, self.state, self.message = ready, "ready", "Ready"
            elif folder is None:
                self.fail(turn, "missing", "The voice engine isn't installed yet.")
            else:
                self.launch(turn, folder, model)
        except Exception as e:
            self.fail(turn, "error", str(e))

    def launch(self, turn, folder, model):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        pre = "GPT_SoVITS/pretrained_models"
        how = plan("cpu" if self.fallback else os.environ.get("MURMUR_DEVICE") or SETTINGS["device"])
        self.where = {**how, "fallback": self.fallback}
        config = {"version": "v2", "custom": {
            "device": how["device"], "is_half": how["half"], "version": "v2",
            "bert_base_path": f"{pre}/chinese-roberta-wwm-ext-large", "cnhuhbert_base_path": f"{pre}/chinese-hubert-base",
            "t2s_weights_path": (model / "gpt.ckpt").as_posix(), "vits_weights_path": (model / "sovits.pth").as_posix()}}
        path = DATA / "engine_config.yaml"
        path.write_text(json.dumps(config), encoding="utf-8")      # JSON is valid YAML
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        own = [folder / "runtime", folder] if SYSTEM == "windows" else [folder / "env" / "bin"]
        env.update(PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", PYTHONNOUSERSITE="1",
                   PATH=os.pathsep.join([*map(str, own), env.get("PATH", "")]))
        if SYSTEM != "windows":
            env.update(NLTK_DATA=str(folder / "nltk_data"))
        if SYSTEM == "mac":
            env.update(PYTORCH_ENABLE_MPS_FALLBACK="1")
        if how["device"] == "cpu":                              # one thread per physical core is fastest
            n = str(cores())
            env.update(OMP_NUM_THREADS=n, MKL_NUM_THREADS=n)
        else:
            env.update(PYTORCH_CUDA_ALLOC_CONF="max_split_size_mb:128")      # less wasted memory on small cards; the engine's PyTorch 2.0 has no expandable_segments
        with self.switch:
            if turn != self.turn:
                return
            print(f"[murmur] Engine: {folder}")
            self.log.clear()
            self.key = secrets.token_urlsafe(32)                # only Murmur may talk to the engine (engine_guard.py)
            env["MURMUR_ENGINE_KEY"] = self.key
            if SYSTEM != "windows":
                env["MURMUR_LIFELINE"] = "1"
            guard = str(Path(__file__).with_name("engine_guard.py"))
            proc = self.proc = subprocess.Popen(
                [str(python_of(folder)), guard, "api_v2.py", "-a", "127.0.0.1", "-p", str(port), "-c", str(path)],
                cwd=folder, env=env, stdin=subprocess.DEVNULL if SYSTEM == "windows" else subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=HIDE)
            self.job = die_with_me(proc)
        threading.Thread(target=self.read_log, args=(proc,), daemon=True).start()
        url = f"http://127.0.0.1:{port}"
        while proc.poll() is None:
            if any("fall back to default" in line for line in list(self.log)):
                self.stop()
                return self.fail(turn, "error", "The engine ignored your voice and loaded a generic one, so it was stopped.")
            try:
                urllib.request.urlopen(urllib.request.Request(url + "/openapi.json", headers={"X-Murmur-Key": self.key}), timeout=3).read()
            except OSError:
                time.sleep(1)
                continue
            self.message = "Warming up"
            self.url = url
            try:                                                # the first sentence is slow: say one now, not when they press Generate
                self.tts("Hello.", "natural", 1, 0.8, 1)
            except (EngineError, OSError):
                pass
            with self.switch:
                if turn == self.turn:
                    self.state, self.message = "ready", "Ready"
                    print(f"[murmur] Ready on {self.where['label']}")
            proc.wait()
        if turn == self.turn and how["device"] == "cuda" and "out of memory" in " ".join(self.log).lower():
            self.fallback = True                                # try again on the processor rather than not at all
            return self.use(model)
        self.fail(turn, "error", "The voice engine stopped. Last message: " + self.last_error())

    def read_log(self, proc):
        for line in proc.stdout:
            self.log.append(line.rstrip())
            if os.environ.get("MURMUR_DEBUG"):
                print("[engine]", line.rstrip())

    def last_error(self, default=""):
        lines = [x.strip() for x in list(self.log) if x.strip()]
        errors = [x for x in lines if re.match(r"[\w.]*(Error|Exception)\b", x)]
        return (errors or [default or (lines or ["no output"])[-1]])[-1][:300]

    def stop(self):
        proc = self.proc
        if not proc or proc.poll() is not None:
            return
        if proc.stdin:                                  # closing its lifeline ends it at once (engine_guard.py)
            try:
                proc.stdin.close()
            except OSError:
                pass
        else:
            proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:               # it ignored the request: make sure the graphics card is freed
            proc.kill()
            proc.wait(10)

    def speak(self, text, delivery, speed, variation, seed):
        if self.state != "ready":
            raise EngineError(self.message)
        try:
            return self.tts(text, delivery, speed, variation, seed)
        except EngineError as e:
            if self.where.get("device") == "cuda" and "out of memory" in str(e):
                self.fallback = True                         # the card is too small for this: move to the processor
                self.use(self.model)
                raise EngineError("The graphics card ran out of memory, so Murmur is moving to the processor. Try again in a minute.")
            raise

    def tts(self, text, delivery, speed, variation, seed):
        if delivery not in self.references:
            delivery = "natural"
        body = json.dumps({
            "text": text, "text_lang": "en", "ref_audio_path": str(self.model / "refs" / f"{delivery}.wav"),
            "prompt_text": self.references[delivery], "prompt_lang": "en",
            "top_k": round(4 + 14 * variation), "top_p": round(min(1.0, 0.7 + 0.3 * variation), 2),      # Steady narrows every choice, Expressive widens them
            "temperature": variation, "repetition_penalty": 1.35, "speed_factor": speed, "seed": seed,
            "text_split_method": "cut0", "batch_size": 1, "media_type": "wav", "streaming_mode": False}).encode()
        request = urllib.request.Request(self.url + "/tts", body, {"Content-Type": "application/json", "X-Murmur-Key": self.key})
        with self.lock:                                  # one at a time: most graphics cards are small
            self.log.clear()                             # so an error below belongs to this text
            try:
                audio = urllib.request.urlopen(request, timeout=600).read()
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")
                try:
                    parsed = json.loads(detail)
                    detail = parsed.get("Exception") or parsed.get("message") or detail
                except (ValueError, AttributeError):
                    pass
                raise EngineError(self.explain(str(detail)))
            except OSError:
                raise EngineError("The voice engine stopped responding. Close Murmur and start it again.")
        try:
            with wave.open(io.BytesIO(audio)) as w:
                samples = array.array("h", w.readframes(w.getnframes()))
        except (wave.Error, EOFError):
            samples = None
        if not samples or max(samples) - min(samples) < 200:     # the engine returns silence when it crashes
            raise EngineError(self.explain(self.last_error("Try rewording it.")))
        return audio

    @staticmethod
    def explain(detail):
        if "out of memory" in detail.lower():
            return "The graphics card ran out of memory. Close other apps and try again."
        return f"The engine couldn't speak this text. {detail}".strip()[:400]
