"""The voice engine on macOS and Linux: GPT-SoVITS built from its own source, for speaking only.

Windows uses the official ready-made package. Elsewhere there is none, so Murmur builds the same
release (20240821v2) into one folder it owns:

    <engine>/env/          a private Python 3.10 with ffmpeg, made by micromamba (never the system's)
    <engine>/micromamba    the tool that made it
    <engine>/api_v2.py ... GPT-SoVITS's code, from its GitHub release
    <engine>/GPT_SoVITS/pretrained_models/   the two base models speaking needs, from Hugging Face

Only what speaking English needs is installed: no training, web interface or Asian-language extras.
Removing the folder removes everything. Run directly to test:  python source_engine.py <folder>
"""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

# Everything downloaded here is pinned: a fixed version, checked against the fingerprint it should have.
RELEASE, COMMIT = "20240821v2", "a7e38f93f1ad8d263093ca26ce0dea3fb7080ea2"            # the commit that tag names
CODE = f"https://github.com/RVC-Boss/GPT-SoVITS/archive/{COMMIT}.zip"
MODELS = "https://huggingface.co/lj1995/GPT-SoVITS/resolve/main/"
BASE_MODELS = {                       # the same files as in the official Windows package, which match Hugging Face's own records
    "chinese-hubert-base/config.json": "c3e5060a1277e0f078cc6be9da4528a605dba6ece93018981fe2c820e5c7b103",
    "chinese-hubert-base/preprocessor_config.json": "dcd684124d06722947939d41ea6ae58dbf10968c60a11a29f23ddc602c64a29b",
    "chinese-hubert-base/pytorch_model.bin": "24164f129c66499d1346e2aa55f183250c223161ec2770c0da3d3b08cf432d3c",
    "chinese-roberta-wwm-ext-large/config.json": "3d57de2fd7e80d0e5c8ff194f0bbb6baa10df7e43fc262a0cc71298a78b0a3e5",
    "chinese-roberta-wwm-ext-large/tokenizer.json": "173796956820ea27bd14f76bf28162607ff4254807e2948253eb5b46f5bb643b",
    "chinese-roberta-wwm-ext-large/pytorch_model.bin": "e53a693acc59ace251d143d068096ae0d7b79e4b1b503fa84c9dcf576448c1d8"}
MAMBA = "2.10.0-0"
MAMBA_SHA = {"linux-64": "443d1d661dae658b6759b11202ab3f914678e4a0fff571d27c0d574182d1b520",
             "linux-aarch64": "5a4b89f59e08f077d2110b791b803ee0984478e2768fe3274d9300ee6bff603d",
             "osx-64": "7145a006d7885546b4e3fdfb5115eafa8a8a19b7e11f3d1fdb7ae3ac25bae2dc",
             "osx-arm64": "ac64879196cd2dac613001da3ca6692d50a2ae1610abea22de054de24dae6476"}

# What speaking English needs from GPT-SoVITS's requirements, pinned to the versions in the official Windows package where it matters
# LangSegment: PyPI only keeps 0.2.0, whose __init__ names two functions it lacks; build() fixes that line.
# setuptools is pinned because pytorch-lightning 2.1 still imports pkg_resources, which newer setuptools removed.
PACKAGES = ["setuptools==69.5.1", "numpy==1.23.5", "scipy==1.11.4", "librosa==0.9.2", "numba==0.56.4", "llvmlite==0.39.1", "soundfile==0.12.1",
            "pytorch-lightning==2.1.3", "torchmetrics==1.2.1", "transformers==4.38.2", "tokenizers==0.15.2", "sentencepiece==0.1.99",
            "ffmpeg-python==0.2.0", "tqdm", "PyYAML==6.0.1", "psutil", "chardet", "cn2an==0.5.22", "pypinyin==0.50.0", "jieba==0.42.1",
            "g2p_en==2.1.0", "nltk==3.8.1", "inflect==7.0.0", "wordsegment==1.3.1", "LangSegment==0.2.0", "rotary_embedding_torch==0.5.3",
            "fastapi==0.109.2", "uvicorn==0.27.1", "python-multipart==0.0.9", "einops==0.7.0", "matplotlib==3.8.2", "pandas==1.5.2"]
TORCH = {"cuda": ["torch==2.0.1", "torchaudio==2.0.2", "--index-url", "https://download.pytorch.org/whl/cu118"],
         "cpu-linux": ["torch==2.0.1", "torchaudio==2.0.2", "--index-url", "https://download.pytorch.org/whl/cpu"],
         "mac": ["torch==2.0.1", "torchaudio==2.0.2"]}
NLTK = ["averaged_perceptron_tagger", "cmudict"]
SIZES = {"cuda": 7.0e9, "cpu-linux": 3.4e9, "mac": 3.0e9}        # about what the finished folder takes


def system():
    return {"darwin": "mac", "win32": "windows"}.get(sys.platform, "linux")


def micromamba_platform():
    machine = platform.machine().lower()
    arm = machine in ("arm64", "aarch64")
    if system() == "mac":
        return "osx-arm64" if arm else "osx-64"
    return "linux-aarch64" if arm else "linux-64"


def flavour(nvidia):
    return "mac" if system() == "mac" else "cuda" if nvidia else "cpu-linux"


def size_of(nvidia):
    return SIZES[flavour(nvidia)]


def python_of(folder):
    return Path(folder) / "env" / "bin" / "python"


def is_source_engine(folder):
    folder = Path(folder)
    return (folder / "api_v2.py").exists() and python_of(folder).exists() and (folder / "murmur.json").exists()


class Stopped(Exception):
    pass


class Build:
    """One install. Reports (phase, fraction) as it goes; stop() ends it and removes the half-made folder."""
    STEPS = [("preparing", .03), ("python", .12), ("packages", .55), ("code", .05), ("checking", .03), ("models", .22)]

    def __init__(self, target, nvidia, report=lambda phase, fraction: None):
        self.target, self.nvidia, self.report = Path(target), nvidia, report
        self.work = self.target.parent / f".building-{self.target.name}"      # never matches GPT-SoVITS*, so it isn't mistaken for an engine
        self.cancel, self.proc, self.log = threading.Event(), None, []

    def stop(self):
        self.cancel.set()
        if self.proc and self.proc.poll() is None:
            self.proc.kill()

    def step(self, name, inside=0.0):
        done = 0.0
        for n, weight in self.STEPS:
            if n == name:
                return self.report(name, min(1.0, done + weight * inside))
            done += weight

    def run(self, cmd, name, expect=1, env=None):
        """A command whose output lines move the progress bar; `expect` is about how many lines a full run prints."""
        if self.cancel.is_set():
            raise Stopped
        self.proc = subprocess.Popen([str(c) for c in cmd], cwd=self.work, env=env or self.env(), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        lines = 0
        for line in self.proc.stdout:
            lines += 1
            self.log = (self.log + [line.rstrip()])[-60:]
            self.step(name, min(.95, lines / expect))
            if self.cancel.is_set():
                self.proc.kill()
        if self.proc.wait() != 0:
            if self.cancel.is_set():
                raise Stopped
            raise RuntimeError("\n".join(self.log[-12:]))

    def env(self):
        base = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "CONDA", "MAMBA", "PIP_"))}
        cache = self.work / "cache"
        return {**base, "MAMBA_ROOT_PREFIX": str(cache / "mamba"), "PIP_CACHE_DIR": str(cache / "pip"),
                "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PYTHONNOUSERSITE": "1", "NLTK_DATA": str(self.work / "nltk_data")}

    @staticmethod
    def sha256(path):
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            while block := f.read(1 << 22):
                digest.update(block)
        return digest.hexdigest()

    def fetch(self, url, to, name, share=1.0, start=0.0, sha=None):
        """Download with resume; with `sha`, a file that doesn't match is deleted and the install stops."""
        if self.cancel.is_set():
            raise Stopped
        if to.exists() and (not sha or self.sha256(to) == sha):      # arrived before it was stopped
            return self.step(name, start + share)
        to.unlink(missing_ok=True)
        to.parent.mkdir(parents=True, exist_ok=True)
        part = to.with_name(to.name + ".part")
        for attempt in range(5):
            try:
                have = part.stat().st_size if part.exists() else 0
                request = urllib.request.Request(url, headers={"User-Agent": "Murmur", **({"Range": f"bytes={have}-"} if have else {})})
                with urllib.request.urlopen(request, timeout=60) as src:
                    if have and src.status != 206:
                        have = 0
                    total = have + int(src.headers.get("Content-Length") or 0)
                    with open(part, "ab" if have else "wb") as dst:
                        while block := src.read(1 << 20):
                            if self.cancel.is_set():
                                raise Stopped
                            dst.write(block)
                            have += len(block)
                            if total:
                                self.step(name, start + share * have / total)
                if sha and self.sha256(part) != sha:
                    part.unlink()
                    raise RuntimeError(f"A download didn't match what it should be, so it was deleted: {url.rsplit('/', 1)[-1]}. Press Install to try again.")
                os.replace(part, to)
                return
            except Stopped:
                raise
            except OSError:
                if attempt == 4:
                    raise
                time.sleep(2 ** attempt)

    def go(self):
        """Downloads are kept in work/cache when it stops, so pressing Install again carries on from there."""
        self.work.mkdir(parents=True, exist_ok=True)
        for p in self.work.iterdir():
            if p.name != "cache":
                shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
        self.build()
        shutil.rmtree(self.work / "cache", ignore_errors=True)
        shutil.rmtree(self.target, ignore_errors=True)
        os.replace(self.work, self.target)

    def build(self):
        kind = flavour(self.nvidia)
        # 1. micromamba: one small program that makes a private Python
        self.step("preparing")
        where = micromamba_platform()
        kept = self.work / "cache" / "micromamba"
        self.fetch(f"https://github.com/mamba-org/micromamba-releases/releases/download/{MAMBA}/micromamba-{where}", kept, "preparing", sha=MAMBA_SHA[where])
        tool = self.work / "micromamba"
        shutil.copyfile(kept, tool)
        tool.chmod(0o755)
        # 2. Python 3.10 and ffmpeg, both private to this folder
        self.run([tool, "create", "-y", "-p", self.work / "env", "-c", "conda-forge", "--override-channels",
                  "python=3.10", "ffmpeg", "pip"], "python", expect=60)
        py = python_of(self.work)
        # 3. PyTorch for this machine, then what speaking needs
        self.run([py, "-m", "pip", "install", "--no-input", "--progress-bar", "off", *TORCH[kind]], "packages", expect=40)
        self.run([py, "-m", "pip", "install", "--no-input", "--progress-bar", "off", "--prefer-binary", *PACKAGES], "packages", expect=220)
        site = Path(subprocess.run([py, "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
                                   capture_output=True, text=True, env=self.env()).stdout.strip())
        shim = site / "jieba_fast"                       # GPT-SoVITS imports jieba_fast for Chinese; plain jieba has the same API and needs no compiler
        shim.mkdir(exist_ok=True)
        (shim / "__init__.py").write_text("from jieba import *\nfrom jieba import posseg, lcut, cut\n", encoding="utf-8")
        (shim / "posseg.py").write_text("from jieba.posseg import *\n", encoding="utf-8")
        (site / "LangSegment" / "__init__.py").write_text(    # 0.2.0 imports setLangfilters/getLangfilters, which it never defined
            "from .LangSegment import LangSegment, getTexts, classify, getCounts, printList, setfilters, getfilters\n", encoding="utf-8")
        gr = site / "gradio"                             # tools/my_utils.py imports gradio only for gr.Warning in training checks
        gr.mkdir(exist_ok=True)
        (gr / "__init__.py").write_text("def Warning(*a, **k):\n    print('warning:', *a)\n", encoding="utf-8")
        # 4. GPT-SoVITS itself, the same release as the Windows package
        archive = self.work / "cache" / "code.zip"
        self.fetch(CODE, archive, "code")
        with zipfile.ZipFile(archive) as z:
            top = z.namelist()[0].split("/")[0]
            for info in z.infolist():
                rel = info.filename[len(top) + 1:]
                if not rel or info.is_dir():
                    continue
                dest = (self.work / rel).resolve()
                if self.work.resolve() not in dest.parents:
                    continue                             # never write outside the folder
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)
        # 5. prove the code imports, before the long model download
        self.step("checking")
        self.run([py, "-c", "import sys, os; sys.path[:0] = [os.getcwd(), os.path.join(os.getcwd(), 'GPT_SoVITS')]; "
                  "from TTS_infer_pack.TTS import TTS, TTS_Config; import fastapi, uvicorn, soundfile; print('ok')"], "checking", expect=1)
        # 6. the two base models speaking uses, and the English word lists
        pre = self.work / "GPT_SoVITS" / "pretrained_models"
        for i, (name, sha) in enumerate(BASE_MODELS.items()):
            kept = self.work / "cache" / "models" / name
            self.fetch(MODELS + name, kept, "models", share=1 / len(BASE_MODELS), start=i / len(BASE_MODELS), sha=sha)
            (pre / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(kept, pre / name)
        self.run([py, "-c", f"import nltk; [nltk.download(p, download_dir={str(self.work / 'nltk_data')!r}, quiet=True) for p in {NLTK!r}]"],
                 "models", expect=2)
        (self.work / "murmur.json").write_text(json.dumps({"installed": time.strftime("%Y-%m-%d"), "package": f"GPT-SoVITS {RELEASE} source",
                                                           "kind": kind}), encoding="utf-8")
        self.step("models", 1)


if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve()
    nvidia = "--cpu" not in sys.argv and bool(shutil.which("nvidia-smi"))
    shown = [""]

    def show(phase, fraction):
        line = f"{phase} {fraction * 100:.0f}%"
        if line != shown[0]:
            shown[0] = line
            print(time.strftime("%H:%M:%S"), line, flush=True)
    b = Build(target, nvidia, show)
    try:
        b.go()
        print("INSTALLED", target)
    except Exception as e:
        print("FAILED:", e)
        sys.exit(1)
