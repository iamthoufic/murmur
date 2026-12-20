"""Murmur: make a copy of your own voice and have it read anything, on your own PC.

Run:  python app/server.py      (or double-click "Start Murmur.bat")

The page is served to this PC only. Murmur has no servers, accounts or tracking. It contacts the internet for one
thing, downloading the voice engine from Hugging Face, and only after the user presses Install.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import clouds
import library
import platforms
from engine import Engine, EngineError, Installer, ffmpeg, find_engine, has_nvidia, to_mp3
from cleanup import Cleaner
from library import LibraryError
from settings import APP, DATA, SETTINGS

WEB = APP / "web"
PORT = 4727              # if another program has it, the next free one is used
MAX_CHARS = 600          # per request only: the page splits scripts of any length into pieces
KINDS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".png": "image/png", ".jpg": "image/jpeg", ".ttf": "font/ttf"}
PAGES = {"/" + p.relative_to(WEB).as_posix(): p for p in WEB.rglob("*") if p.suffix in KINDS}
PAGES.update({"/": WEB / "index.html", "/favicon.ico": WEB / "icons" / "tab-coral.png"})
POLICY = ("default-src 'none'; script-src 'self'; worker-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' blob:; "
          "media-src 'self' blob:; img-src 'self' data:; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

ENGINE = Engine()


def load(voice=None):
    """Use this voice, or the saved one, or the first trained one."""
    try:
        known = {v["id"]: v for v in library.voices()}
    except LibraryError:
        known = {}
    voice = voice or SETTINGS["voice"]
    if voice not in known:
        voice = next((v for v in known if known[v]["trained"]), next(iter(known), ""))
    if voice != SETTINGS["voice"]:
        SETTINGS.change(voice=voice)
    model = library.model(voice) if voice else None
    if model != ENGINE.model or ENGINE.state in ("missing", "error"):
        ENGINE.use(model)


def arrived(voice):
    print(f"[murmur] {voice} has finished training.")
    if voice == SETTINGS["voice"] or ENGINE.model is None:
        load(voice)


INSTALLER = Installer(installed=load)
CLEANER = Cleaner(ENGINE, load)


def clean(text):
    """Tidy pasted text into something the English front end reads well."""
    for a, b in {"‘": "'", "’": "'", "“": '"', "”": '"', "…": "...", "—": ", ", "–": "-",
                 " ": " ", "&": " and "}.items():
        text = text.replace(a, b)
    for word, spelling in SETTINGS["say_as"].items():
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", lambda m: spelling, text, flags=re.I)
    if re.search(r"[^\W\d_a-zA-ZÀ-ɏ]", text):
        raise ValueError("Murmur speaks English only. Remove the text in other scripts and try again.")
    text = re.sub(r"[^\w\s.,!?;:'\"()%$₹€£+\-/]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not re.search(r"\w", text):
        raise ValueError("There are no words to speak.")
    return text if text[-1] in ".!?" else text.rstrip(",;:- ") + "."


def pick_folder(title):
    """The system's own folder window. Empty when the user cancels."""
    path = platforms.pick_folder(title)
    if path is None:
        raise LibraryError("The folder window couldn't open." + (" Install zenity (for example: sudo apt install zenity), then try again."
                                                                 if platforms.SYSTEM == "linux" else ""))
    return path


SEEN = {"at": 0.0, "clouds": [], "system": platforms.details()}


def cloud_list():
    """Which cloud apps are on this computer. Looked up at most every 10 seconds: the page asks often."""
    if time.monotonic() - SEEN["at"] > 10:
        SEEN["clouds"], SEEN["at"] = [{k: c[k] for k in ("id", "name", "found", "app", "colab")} for c in clouds.found()], time.monotonic()
    return SEEN["clouds"]


def state():
    out = {"app": "murmur-app", "voice": SETTINGS["voice"], "voices": [], "problem": "", "mp3": ffmpeg() is not None,
           "engine": {"state": ENGINE.state, "message": ENGINE.message, "installed": find_engine() is not None,
                      "nvidia": has_nvidia(), "install": INSTALLER.state(),
                      "where": ENGINE.where, "device": SETTINGS["device"]},
           "clean": CLEANER.state(),
           "settings": {k: SETTINGS[k] for k in ("format", "keep", "say_as")}}
    drive, place = library.drive_folder(), SETTINGS["library"]
    cloud = SETTINGS["cloud"] if place else ""
    if place and not cloud and time.monotonic() - SEEN.get("named", -60) > 60:     # a library chosen before cloud names existed
        SEEN["named"] = time.monotonic()
        if cloud := clouds.which(place):
            SETTINGS.change(cloud=cloud)
    out["library"] = {"path": place, "drive": bool(place and library.in_drive(place) is not None),
                      "drive_path": str(drive / "Murmur") if drive else "", "pc_path": str(library.pc_folder()),
                      "cloud": cloud, "cloud_name": clouds.name_of(cloud), "clouds": cloud_list()}
    out["system"] = SEEN["system"]
    if place:
        try:
            out["voices"] = library.voices()
        except LibraryError as e:
            out["problem"] = str(e)
    return out


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def reply(self, code, body, kind="application/json", cache="no-store"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        if kind.startswith("text/html"):
            self.send_header("Content-Security-Policy", POLICY)
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        """Only this PC's own page may use the server (blocks other websites)."""
        hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or origin.startswith("http://") and origin[7:] in hosts)

    def do_GET(self):
        if not self.local():
            return self.reply(403, {"error": "Forbidden"})
        path = unquote(urlsplit(self.path).path)
        try:
            if path in PAGES:
                file = PAGES[path]
                return self.reply(200, file.read_bytes(), KINDS[file.suffix], "max-age=86400" if file.suffix in (".png", ".jpg", ".ttf") else "no-cache")
            if path == "/api/state":
                return self.reply(200, state())
            if path == "/api/prompts":
                return self.reply(200, library.PROMPTS)
            if m := re.fullmatch(r"/api/voices/([^/]+)/clips/([^/]+)", path):
                return self.reply(200, library.clip_path(*m.groups()).read_bytes(), "audio/wav")
            self.reply(404, {"error": "Not found"})
        except ConnectionError:
            pass                                         # the page was closed
        except (LibraryError, OSError) as e:
            self.reply(404, {"error": str(e)})

    def body(self, limit):
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 <= length <= limit:
            raise LibraryError("That file is too big.")
        return length

    def receive(self, path, limit):
        """Stream an upload to disk under a temporary name."""
        left = self.body(limit)
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        try:
            with open(part, "wb") as f:
                while left:
                    block = self.rfile.read(min(1 << 20, left))
                    if not block:
                        raise LibraryError("The upload was interrupted.")
                    f.write(block)
                    left -= len(block)
            os.replace(part, path)
        finally:
            part.unlink(missing_ok=True)

    def do_POST(self):
        # Browsers can't send these content types from another website without asking, and we never agree.
        kind = self.headers.get("Content-Type")
        if not self.local() or kind not in ("application/json", "application/octet-stream"):
            self.close_connection = True
            return self.reply(403, {"error": "Forbidden"})
        url = urlsplit(self.path)
        parts, query = [unquote(p) for p in url.path.split("/")[2:]], {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if kind == "application/octet-stream":
                return self.reply(200, self.files(parts, query))
            data = json.loads(self.rfile.read(self.body(60000)) or b"{}")
            if not isinstance(data, dict):
                raise ValueError("That request isn't valid.")
            if parts == ["speak"]:
                return self.speak(data)
            self.reply(200, self.act(parts, data) or {"ok": True})
        except ConnectionError:
            pass                                         # the page pressed Stop or was closed
        except (LibraryError, EngineError, ValueError) as e:
            self.close_connection = True                 # part of the request may be unread
            self.reply(502 if isinstance(e, EngineError) else 400, {"error": str(e)})
        except (KeyError, TypeError):
            self.close_connection = True
            self.reply(400, {"error": "That request isn't valid."})
        except OSError as e:
            self.close_connection = True
            self.reply(500, {"error": f"{platforms.name()} couldn't do that: {e.strerror or e}"})

    def files(self, parts, query):
        if len(parts) == 4 and parts[0] == "voices" and parts[2] == "clips":
            library.save_clip(parts[1], parts[3], self.rfile.read(self.body(20_000_000)))
        elif len(parts) == 3 and parts[0] == "voices" and parts[2] == "uploads":
            path = library.new_upload(parts[1], query["name"])
            self.receive(path, 2_000_000_000)
            library.set_length(parts[1], path.name, float(query.get("seconds", 0)))
        elif parts == ["import"]:
            path = DATA / "tmp" / f"{time.time_ns()}.zip"
            try:
                self.receive(path, 4_000_000_000)
                load(library.import_voice(path))
            finally:
                path.unlink(missing_ok=True)
        elif parts == ["save"]:
            return self.save(query)
        else:
            raise LibraryError("Not found")
        return {"ok": True}

    def save(self, query):
        """Write a generated take into the library. Happens only when the user presses Save (or turned on Keep)."""
        wav, note = self.rfile.read(self.body(1_500_000_000)), ""
        if not wav.startswith(b"RIFF"):
            raise LibraryError("That audio couldn't be read.")
        ending, data = "wav", wav
        if SETTINGS["format"] == "mp3":
            if mp3 := to_mp3(wav):
                ending, data = "mp3", mp3
            else:
                note = "MP3 needs the voice engine, so this one is a WAV."
        words = re.findall(r"[a-z0-9]+", query.get("text", "").lower())[:6]
        path = library.root() / "audio"
        path.mkdir(exist_ok=True)
        path = library.unused(path / f"{'-'.join(words)[:60] or 'take'}.{ending}")
        path.write_bytes(data)
        return {"file": path.name, "folder": str(path.parent), "note": note}

    def speak(self, data):
        text, delivery = str(data["text"]), data.get("delivery", "natural")
        if delivery not in library.DELIVERIES or len(text) > MAX_CHARS:
            raise ValueError("That request isn't valid.")
        speed = min(1.5, max(0.6, float(data.get("speed", 1))))
        variation = min(1.2, max(0.2, float(data.get("variation", 0.8))))
        self.reply(200, ENGINE.speak(clean(text), delivery, speed, variation, int(data.get("seed", -1))), "audio/wav")

    def act(self, parts, data):
        if parts == ["library"]:
            where, cloud = str(data.get("where", "")), ""
            if where == "pc":
                path = library.pc_folder()
            elif where in clouds.IDS:
                name, spot = clouds.name_of(where), clouds.folder(where)
                if spot:
                    path, cloud = spot / "Murmur", where
                else:                                    # installed somewhere unusual: let them point at its folder
                    path = pick_folder(f"Where is your {name} folder? Murmur makes a Murmur folder inside it.")
                    if not path:
                        return {"cancelled": True}
                    path, cloud = Path(path) / "Murmur", where
            elif where == "pick":
                path = pick_folder("Where should Murmur keep your voices and audio?")
                if not path:
                    return {"cancelled": True}
            else:
                raise LibraryError("Choose where to keep your recordings.")
            library.move_to(path, bool(data.get("copy")), cloud)
            SEEN["at"] = 0.0
            load()
        elif parts == ["settings"]:
            change = {}
            if data.get("format") in ("mp3", "wav"):
                change["format"] = data["format"]
            if data.get("device") in ("auto", "cpu") and data["device"] != SETTINGS["device"]:
                SETTINGS.change(device=data["device"])
                ENGINE.fallback = False
                if ENGINE.model:
                    ENGINE.use(ENGINE.model)                 # restart on the new choice
            if isinstance(data.get("keep"), bool):
                change["keep"] = data["keep"]
            if isinstance(data.get("say_as"), dict):
                pairs = [(str(k).strip()[:60], str(v).strip()[:60]) for k, v in list(data["say_as"].items())[:200]]
                change["say_as"] = {k: v for k, v in pairs if k and v}
            SETTINGS.change(**change)
        elif parts == ["danger", "sizes"]:
            return CLEANER.sizes()
        elif parts == ["danger"] and data.get("do") in ("slim", "remove", "reset"):
            if INSTALLER.phase:
                raise EngineError("Stop the engine download first.")
            CLEANER.start(data["do"])
        elif parts == ["engine", "install"]:
            INSTALLER.start()
        elif parts == ["engine", "stop"]:
            INSTALLER.stop()
        elif parts == ["engine", "folder"]:
            if INSTALLER.phase:
                raise EngineError("Stop the download first.")
            if path := pick_folder(f"Where should the voice engine go? It needs about {round(INSTALLER.state()['need'] / 1e9)} GB while installing."):
                path = Path(path)
                SETTINGS.change(engine_dir=str(path / "Murmur engine" if path.name != "Murmur engine" else path))
        elif parts == ["open"]:
            if data["what"] == "audio":
                path = library.root() / "audio"
            elif data["what"] == "training":
                path = Path(library.training(data["voice"])["folder"])
            else:
                path = library.root()
            platforms.open_folder(path)
        elif parts == ["voices"]:
            if data.get("mine") is not True:
                raise LibraryError("Confirm that this is your own voice, or that you have its owner's permission.")
            voice = library.create(str(data["name"]))
            load(voice)
            return {"id": voice}
        elif len(parts) == 3 and parts[0] == "voices":
            self.voice(parts[1], parts[2], data)
        else:
            raise LibraryError("Not found")

    def voice(self, voice, action, data):
        library.folder(voice)                            # it must exist
        if action == "select":
            load(voice)
        elif action == "delete":
            if SETTINGS["voice"] == voice:
                ENGINE.use(None)
            library.delete(voice)
            load()
        elif action == "forget" and "clip" in data:      # one line read in the app
            library.delete_clip(voice, data["clip"])
        elif action == "forget":                         # one uploaded file
            library.delete_upload(voice, data["upload"])
        elif action == "train":
            library.start_training(voice)
        elif action == "cancel":
            library.cancel_training(voice)
        else:
            raise LibraryError("Not found")

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"
    daemon_threads = True

    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], ConnectionError):      # a closed tab is not worth a page of text
            super().handle_error(request, address)


def is_murmur(url):
    try:
        with urllib.request.urlopen(url + "/api/state", timeout=5) as reply:
            return json.load(reply).get("app") == "murmur-app"
    except (OSError, ValueError, AttributeError):
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    for port in range(args.port, args.port + 20):
        url = f"http://127.0.0.1:{port}"
        try:
            server = Server(("127.0.0.1", port), Handler)
            break
        except OSError:
            if is_murmur(url):
                print("Murmur is already running.")
                if not args.no_browser:
                    webbrowser.open(url)
                return
    else:
        sys.exit("No free port found. Try: python app/server.py --port 9000")
    print(f"Murmur: {url}\nKeep this window open while you use it. Close it to stop.\n")
    DATA.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(DATA / "tmp", ignore_errors=True)      # left over from a crash
    threading.Thread(target=load, daemon=True).start()
    library.Watcher(arrived).start()
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        ENGINE.use(None)


if __name__ == "__main__":
    main()
