"""Build the online preview of Murmur's interface into demo/murmur-preview.

The preview is the real page plus demo/api.js, which answers the page's
server calls in the browser. Deploy demo/murmur-preview to any static host:
    python demo/build.py && vercel deploy demo/murmur-preview --prod
"""
import json, shutil
from pathlib import Path

HERE = Path(__file__).parent
APP, SITE = HERE.parent / "app", HERE / "murmur-preview"
POLICY = ("default-src 'none'; script-src 'self'; worker-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' blob:; "
          "media-src 'self' blob:; img-src 'self' data:; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
BAR = """
.preview-bar { margin: 10px auto 0; width: fit-content; max-width: calc(100% - 20px); padding: 8px 16px; border-radius: 999px; background: var(--tile); color: var(--soft); font-size: 13.5px; text-align: center; box-shadow: var(--edge); }
.preview-bar a { color: var(--text); font-weight: 600; text-underline-offset: 3px; margin-left: 6px; }
@media (min-width: 1001px) and (max-height: 699px) { .preview-bar { margin-top: 6px; padding: 5px 14px; font-size: 12.5px; } header { margin-top: 2px; } }
"""

shutil.rmtree(SITE, ignore_errors=True)
shutil.copytree(APP / "web", SITE)
lines = json.loads((APP / "prompts.json").read_text(encoding="utf-8"))          # the same shape the server sends
(SITE / "prompts.json").write_text(json.dumps({f"p{i:02d}": {"delivery": d, "text": t} for i, (d, t) in enumerate(lines, 1)}), encoding="utf-8")
shutil.copy(HERE / "api.js", SITE / "demo-api.js")
page = (SITE / "index.html").read_text(encoding="utf-8")
assert '<script src="/boot.js"></script>' in page
page = page.replace('<script src="/boot.js"></script>', '<script src="/demo-api.js"></script>\n<script src="/boot.js"></script>', 1)
page = page.replace("<title>Murmur</title>", "<title>Murmur · preview</title>")
(SITE / "index.html").write_text(page, encoding="utf-8")
with open(SITE / "app.css", "a", encoding="utf-8") as f:
    f.write(BAR)
(SITE / "vercel.json").write_text(json.dumps({"headers": [{"source": "/(.*)", "headers": [
    {"key": "Content-Security-Policy", "value": POLICY},
    {"key": "Referrer-Policy", "value": "no-referrer"},
    {"key": "X-Content-Type-Options", "value": "nosniff"}]}]}, indent=2), encoding="utf-8")
print("Built", SITE, sum(1 for _ in SITE.rglob("*") if _.is_file()), "files")
