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
.preview-bar { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 6px 14px; padding: 6px 8px 6px 16px !important; }
.preview-bar .get { display: inline-flex; align-items: center; gap: 4px; color: var(--soft); }
.preview-bar .get a { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px; color: var(--text); font-weight: 600; text-decoration: none; transition: background-color .2s; }
.preview-bar .get a:hover { background: var(--raised); } .preview-bar .get a.mine { background: var(--raised); box-shadow: inset 0 0 0 1.5px var(--line); }
.preview-bar .brand-mark { width: 15px; height: 15px; }
.preview-bar .get { white-space: nowrap; }
@media (max-width: 480px) { .preview-bar { padding: 8px 10px !important; gap: 4px; } .preview-bar .get { gap: 0; font-size: 13px; } .preview-bar .get a { padding: 4px 7px; gap: 5px; } }
/* the notice takes ~44 px from the top, so the script box gives it up, never Delivery or the dials */
@media (min-width: 1001px) { .bento > .delivery, .bento > .dial, #voice > .lines { min-height: max-content; } .bento { grid-template-rows: minmax(150px, 1fr) auto minmax(150px, 190px); } #voice { grid-template-rows: minmax(190px, 1fr) auto minmax(160px, 226px); } }
.brand-row { display: flex; align-items: center; justify-self: start; min-width: 0; }
.preview-tag { display: none; margin-left: 12px; align-self: center; padding: 4px 10px; border-radius: 999px; background: var(--tile); box-shadow: var(--edge); color: var(--soft); font: 600 12px/1.2 var(--ui); letter-spacing: .06em; text-transform: uppercase; text-decoration: none; white-space: nowrap; }
.preview-tag:hover { color: var(--text); }
@media (min-width: 1001px) and (max-height: 719px) { .preview-bar { display: none; } .preview-tag { display: inline-block; } }      /* short windows: no room for the notice above the page */
@media (min-width: 701px) and (max-height: 820px) { .begin:has(#cloudList:not([hidden])) h2 + .note { display: none; } .begin:has(#cloudList:not([hidden])) { gap: 16px; } }      /* the notice takes room: keep the cloud choice in view */
@media (min-width: 701px) and (max-height: 720px) { .begin:has(#cloudList:not([hidden])) { gap: 10px; } .begin:has(#cloudList:not([hidden])) #places .cards label { padding-block: 9px; } }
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
