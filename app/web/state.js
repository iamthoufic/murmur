/* Pages, and one place that asks the app what is going on. */
const HELP = {
  offline: 'Murmur isn\'t running. Open it with "Start Murmur.bat".', starting: "Loading your voice. This can take a minute or two the first time.",
  ready: "Write something, then press Generate.",
};
const STATUS = { ready: "Ready", starting: "Loading voice", missing: "Engine not installed", offline: "Not running", error: "Engine stopped", novoice: "No voice yet" };
let shown = "", timer = 0;
var view = () => ["voice", "settings", "about"].includes(location.hash.slice(2)) ? location.hash.slice(2) : "speak";

function go() {
  const now = view();
  for (const el of document.querySelectorAll(".view")) {
    const on = el.id === now; if (on && el.hidden) ease(el, { opacity: [0, 1], translate: ["0 4px", "0 0"] }, 200);
    el.hidden = !on;
  }
  for (const a of document.querySelectorAll("nav a")) if (a.hash === "#/" + now) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  pill(); if (now === "settings") measure();
  if (now !== "voice") { closeMicIfOpen(); clipPlayer.pause(); orb.wish = null; if (S.voices.length) starting = false; } else audio.pause();
  if (now === "speak" || now === "voice") $(now === "voice" ? "globe2" : "globe").append($("orb"));          // one globe, shared by both pages
  scrollTo(0, 0); if (shown) draw(); if (now === "speak") { drawWave(); placeCaret(); if (IDS.length) wasReady = false; } else if (now === "voice") wasReady && showLine();
}
function pill(still) {                                       // move the highlight under the current page
  const a = document.querySelector("nav a[aria-current]"), p = document.querySelector("nav .pill");
  if (!a || !p) return;
  p.classList.toggle("fresh", !!still || !p.style.width);
  p.style.translate = a.offsetLeft + "px 0"; p.style.width = a.offsetWidth + "px";
}
addEventListener("resize", () => pill(true)); document.fonts.ready.then(() => pill(true));
new MutationObserver(() => pill(true)).observe(document.documentElement, { attributes: true, attributeFilter: ["data-font"] });

/* A new sentence never leaves its first word alone at the end of a line, and a paragraph never ends on one lonely word. */
const glue = s => s.replace(/([.!?]) (\S+) /g, "$1 $2\u00a0").replace(/ (\S+)$/, "\u00a0$1");
function tidy(root) {
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, { acceptNode: n => n.parentElement.closest("p, .note, .sub, .step > span, li span") && !n.parentElement.closest("input, textarea, .line, [contenteditable]") ? 1 : 2 });
  for (let n; (n = walk.nextNode());) { const t = glue(n.data); if (t !== n.data) n.data = t; }
}
for (const id of ["about", "settings", "voice", "speak"]) { const el = $(id); tidy(el); new MutationObserver(() => tidy(el)).observe(el, { childList: true, subtree: true, characterData: true }); }

function drawSpeak() {
  const v = S.voices.find(x => x.id === S.voice), E = S.engine, bad = !["ready", "starting", "novoice"].includes(E.state);
  if (E.state !== engine) {
    engine = E.state;
    if (bad || engine === "novoice" || (!busy && !current)) say(HELP[engine] || { missing: "Your voice is trained. Install the voice engine to hear it.", novoice: v ? "Finish training your voice, then it can speak here." : "Make a copy of your voice, then it can say anything." }[engine] || E.message, engine === "error",
      { missing: ["Open Settings", () => location.hash = "#/settings"], novoice: [v ? "Continue" : "Make my voice", () => location.hash = "#/voice"] }[engine]);
    else if (!busy) say("Ready again.");
    refresh();
  }
  for (const i of document.getElementsByName("delivery")) {
    const off = !!v?.deliveries.length && !v.deliveries.includes(i.value);
    i.disabled = off; i.parentElement.title = off ? "Record the lines with this feeling, then train again to add it." : "";
    if (off && i.checked) { const n = document.querySelector("[name=delivery][value=natural]"); n.checked = true; $("delivery").onchange(); }
  }
  $("empty").textContent = S.settings.keep ? "Each version you generate lands here and is saved to your library." : "Each version you generate lands here. Nothing is saved until you press Save.";
}
function draw() {
  const v = S.voices.find(x => x.id === S.voice), state = S.engine.state;
  $("status").dataset.state = state; $("status").lastElementChild.textContent = S.engine.install.phase ? `Installing engine ${Math.floor(S.engine.install.fraction * 100)}%` : state === "ready" && v ? `${v.name} is ready` : STATUS[state] || state;
  $("status").title = $("status").textContent;
  drawSpeak();
  if (view() === "voice") drawVoice();
  if (view() === "settings") { drawEngine(); drawSettings(); drawDanger(); }
}
async function refreshState() {
  clearTimeout(timer);
  let next;
  try { const r = await fetch("/api/state"); if (!r.ok) throw 0; next = await r.json(); } catch { next = { ...S, engine: { ...S.engine, state: "offline" } }; }
  S = next; const now = JSON.stringify(S);
  if (now !== shown) { shown = now; draw(); }
  const soon = ["starting", "offline"].includes(S.engine.state) || S.engine.install.phase || S.voices.some(v => v.training && !v.training.done);
  clearTimeout(timer); timer = setTimeout(refreshState, soon ? 1500 : 4000);
}
addEventListener("hashchange", go); addEventListener("popstate", go);
document.querySelector(".brand").onclick = e => {           // the logo goes home: a clean address that shows Speak, without reloading
  if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault(); if (location.hash) history.pushState(null, "", location.pathname + location.search); go();
};
startOrb(); accent(); refresh(); go();
refreshState().then(() => { if (view() === "speak") $("text").focus({ focusVisible: false }); });
