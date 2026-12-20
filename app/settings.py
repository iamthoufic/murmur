"""Small JSON files on this PC: where things are kept and what the user chose."""
import json
import os
import threading
from pathlib import Path

APP = Path(__file__).resolve().parent
HOME = APP.parent
DATA = Path(os.environ.get("MURMUR_DATA") or HOME / "data")      # never committed, see .gitignore
DEFAULTS = {"library": "", "cloud": "", "engine_dir": "", "voice": "", "format": "mp3", "keep": False, "say_as": {}, "device": "auto"}
LOCK = threading.RLock()


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, value):
    """Write to a temporary name first, so a crash can't leave half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(part, path)


class Settings(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        saved = read_json(DATA / "settings.json", {})
        self.update({k: v for k, v in saved.items() if k in DEFAULTS and type(v) is type(DEFAULTS[k])})

    def change(self, **values):
        with LOCK:
            self.update(values)
            write_json(DATA / "settings.json", dict(self))


SETTINGS = Settings()
