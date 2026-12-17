/* Speak: the script, the player and the takes. */
const $ = id => document.getElementById(id), root = document.documentElement;
const keep = (k, v) => { try { localStorage.setItem(k, v); } catch {} };
const ICON = {
  play: '<svg width="18" height="18" viewBox="0 0 24 24"><path d="M8 5.2v13.6a.8.8 0 0 0 1.2.7l11-6.8a.8.8 0 0 0 0-1.4l-11-6.8A.8.8 0 0 0 8 5.2Z"/></svg>',
  pause: '<svg width="18" height="18" viewBox="0 0 24 24"><rect x="6" y="5" width="4" height="14" rx="1.2"/><rect x="14" y="5" width="4" height="14" rx="1.2"/></svg>',
  done: '<svg width="18" height="18" viewBox="0 0 24 24"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>',
  bin: '<svg width="17" height="17" viewBox="0 0 24 24"><path d="M4 7h16M10 4h4M6.5 7l.8 12.2a1 1 0 0 0 1 .8h7.4a1 1 0 0 0 1-.8L17.5 7M10 11v5M14 11v5"/></svg>',
  save: '<svg width="18" height="18" viewBox="0 0 24 24"><path d="M12 4v11m0 0 4.5-4.5M12 15l-4.5-4.5M5 20h14"/></svg>',
};
const SAMPLES = [
  "Hi, I'm NAME. Well, not exactly. This is a copy of my voice, reading words I never actually said out loud.",
  "The last train had already left when the old station clock began to move backwards. Nobody noticed, except the boy with the blue suitcase. He smiled, sat down, and waited for yesterday to arrive.",
  "Good morning, everyone. The workshop starts at ten in the main hall. Please bring your laptop, a notebook, and at least one question you've always wanted to ask.",
];
// Each delivery tints the orb and the controls: deep, mid, bright, light.
const TINTS = {
  natural: ["#14505c", "#e2733d", "#f4b472", "#fdf0dc"], warm: ["#7a2b34", "#df6b52", "#f5b183", "#fff0e2"],
  excited: ["#b3261e", "#f2642b", "#ffc23d", "#fff6d1"], curious: ["#15474a", "#2f9c8c", "#b9dc8b", "#f7f9dd"],
  story: ["#1d2a44", "#5b82a6", "#d79a72", "#f6e7d6"],
};
let S = { engine: { state: "", message: "", install: { phase: "", fraction: 0 } }, voices: [], voice: "", library: {}, settings: { format: "mp3", keep: false, say_as: {} } };       // what the app last told us, see state.js
let engine = "", busy = null, takes = [], current = null, preview = null;

/* ---------- Transitions ---------- */
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const ease = (el, frames, ms = 260) => { if (!calm.matches) el.animate(frames, { duration: ms, easing: "cubic-bezier(.2,.8,.2,1)" }); };
let morphs = 0;
function morph(kind, change, from) {
  if (!document.startViewTransition || calm.matches || document.hidden) return change();
  const id = ++morphs; root.dataset.morph = kind;
  const t = document.startViewTransition(change);
  if (from) t.ready.then(() => {
    const b = from.getBoundingClientRect(), x = b.x + b.width / 2, y = b.y + b.height / 2, far = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    root.animate({ clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${far}px at ${x}px ${y}px)`] }, { duration: 720, easing: "cubic-bezier(.45,0,.15,1)", pseudoElement: "::view-transition-new(root)" });
  }).catch(() => {});
  t.finished.catch(() => {}).then(() => { if (id === morphs) delete root.dataset.morph; });
}
/* ---------- Delivery ---------- */
const ball = name => { const [a, b, c, d] = TINTS[name]; return `radial-gradient(circle at 34% 26%, ${d}, ${c} 28%, ${b} 56%, ${a})`; };
const delivery = () => document.querySelector("[name=delivery]:checked").value;
const accent = () => root.style.setProperty("--accent", TINTS[delivery()][1]);
for (const label of $("delivery").children) {
  const name = label.firstElementChild.value;
  label.querySelector("i").style.background = ball(name);
  label.onpointerenter = () => preview = name;            // the orb shows the colour before you choose it
  label.onpointerleave = () => preview = null;
}
$("delivery").onchange = () => { accent(); orb.kick = .5; $("delivery").style.setProperty("--at", [...$("delivery").children].findIndex(l => l.firstElementChild.checked)); };

/* ---------- Dotted sliders ---------- */
const READOUT = { speed: v => (+v).toFixed(2) + "×", variation: v => v < .55 ? "Steady" : v < .9 ? "Balanced" : "Expressive" };
for (const id of ["speed", "variation"]) {
  const el = $(id), box = el.parentElement, tile = box.parentElement, reset = tile.querySelector(".reset");
  const steps = Math.round((el.max - el.min) / el.step), at = v => Math.round((v - el.min) / el.step);
  const dots = Array.from({ length: steps + 1 }, (_, i) => { const d = document.createElement("i"); d.style.left = `calc(10px + (100% - 20px) * ${i / steps})`; box.insertBefore(d, el); return d; });
  let near = null;
  const show = () => {
    const now = at(el.value);
    dots.forEach((d, i) => {                              // dots swell around the value and under the pointer
      const s = i === now ? 1 : Math.max(.25 + .3 * Math.exp(-((i - now) ** 2) / 1.6), near === null ? 0 : .25 + .4 * Math.exp(-((i - near) ** 2) / .9));
      d.style.setProperty("--s", s); d.className = i === now ? "now" : i < now ? "on" : "";
    });
    const out = tile.querySelector("output"), was = out.textContent; out.textContent = READOUT[id](el.value);
    if (id === "variation" && was && was !== out.textContent) ease(out, { opacity: [0, 1], translate: ["0 8px", "0 0"] }); el.setAttribute("aria-valuetext", READOUT[id](el.value));
    reset.hidden = el.value === el.defaultValue;
  };
  el.oninput = () => { show(); refresh(); };
  box.onpointermove = e => { const r = box.getBoundingClientRect(); near = (e.clientX - r.left - 10) / (r.width - 20) * steps; show(); };
  box.onpointerleave = () => { near = null; show(); };
  reset.onclick = () => { el.value = el.defaultValue; show(); refresh(); el.focus({ focusVisible: false }); };
  show();
}

/* ---------- Messages ---------- */
function speakTo(el, text, bad) {
  if (el.textContent !== text && text.replace(/\d+/g, "") !== el.textContent.replace(/\d+/g, "")) ease(el, { opacity: [0, 1], translate: ["0 5px", "0 0"] });
  el.textContent = text; el.classList.toggle("bad", bad);
}
function say(text, bad = false, act) {                       // act: a button that takes them to the next step
  speakTo($("say"), text, bad); $("act").hidden = !act;
  if (act) { $("act").textContent = act[0]; $("act").onclick = act[1]; }
}
const span = s => s < 55 ? `${Math.max(5, Math.round(s / 5) * 5)} sec` : `${Math.round(s / 60)} min`;
function refresh() {
  const text = $("text").value, words = (text.match(/\S+/g) || []).length;
  $("count").textContent = words ? `${words.toLocaleString("en")} ${words === 1 ? "word" : "words"}, about ${span(words / 2.5 / $("speed").value)}` : "";
  $("samples").hidden = !!text; $("count").hidden = !text; placeCaret();
  $("generate").textContent = busy ? "Stop" : "Generate";
  $("generate").disabled = !busy && (engine !== "ready" || !words);
  $("script").classList.toggle("busy", !!busy);
}
$("text").oninput = refresh;
let writing = 0;
function write(text) {                                    // the sample types itself in, in about half a second
  const box = $("text"), id = ++writing, began = performance.now(), ms = calm.matches ? 0 : 550;
  box.focus();
  (function step() {
    if (id !== writing) return;
    const n = ms ? Math.ceil(Math.min(1, (performance.now() - began) / ms) * text.length) : text.length;
    box.value = text.slice(0, n); box.setSelectionRange(n, n); refresh();
    if (n < text.length) requestAnimationFrame(step);
  })();
}
for (const e of ["beforeinput", "pointerdown"]) $("text").addEventListener(e, () => writing++);
[...$("samples").children].forEach((b, i) => b.onclick = () => write(SAMPLES[i].replace("NAME", S.voices.find(v => v.id === S.voice)?.name || "Murmur")));
addEventListener("dragover", e => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); $("script").classList.add("drop"); } });
addEventListener("dragleave", e => { if (!e.relatedTarget) $("script").classList.remove("drop"); });
addEventListener("drop", async e => {
  const file = e.dataTransfer.files[0]; $("script").classList.remove("drop");
  if (!file) return;
  e.preventDefault();
  if (view() === "voice") return voice() && addAudio([...e.dataTransfer.files]);
  if (view() !== "speak") return;
  if (!/^text\//.test(file.type) && !/\.(txt|md)$/i.test(file.name)) return say("Drop a plain text file, such as .txt or .md.", true);
  $("text").value = await file.text(); refresh();
});

/* ---------- Text cursor ---------- */
// Browsers draw a hairline that can't be styled, so measure where it is and draw a softer one.
const placeCaret = (() => {
  const text = $("text"), caret = $("caret"), ruler = $("ruler"), mark = document.createElement("span");
  if (!matchMedia("(pointer: fine)").matches) return () => {};            // touch keeps its own cursor and handles
  $("script").classList.add("caret"); mark.textContent = "\u2060";
  let queued = 0;
  const place = () => {
    queued = 0;
    const at = text.selectionEnd, css = getComputedStyle(text);
    const show = document.activeElement === text && text.selectionStart === at;
    if (show) {
      for (const k of ["font", "letterSpacing", "padding"]) ruler.style[k] = css[k];
      ruler.style.width = text.clientWidth + "px";
      const tail = text.value.slice(at).match(/^\S*/)[0];                  // the rest of the word decides where the line wraps
      ruler.replaceChildren(text.value.slice(0, at), mark, tail);
      const line = parseFloat(css.lineHeight), tall = parseFloat(css.fontSize) * 1.16;
      const x = Math.min(mark.offsetLeft, text.clientWidth - parseFloat(css.paddingRight));
      const y = text.offsetTop + mark.offsetTop + mark.offsetHeight / 2 - tall / 2 - text.scrollTop;
      caret.style.height = tall + "px"; caret.style.translate = `${x - (text.value ? 1.25 : 4)}px ${y}px`;
      caret.hidden = y < text.offsetTop - line / 3 || y + tall > text.offsetTop + text.clientHeight + line / 3;
      ruler.replaceChildren();
    }
    if (!show) return caret.classList.remove("on");
    if (caret.classList.contains("on")) for (const a of caret.getAnimations()) { if (a.animationName) a.currentTime = 0; }   // solid while you type, then breathes
    else { caret.style.transition = "none"; caret.offsetWidth; caret.style.transition = ""; caret.classList.add("on"); }
  };
  const soon = () => queued ||= requestAnimationFrame(place);
  for (const e of ["input", "focus", "blur", "scroll", "select"]) text.addEventListener(e, soon);
  document.addEventListener("selectionchange", soon);
  document.fonts.addEventListener("loadingdone", soon);
  new ResizeObserver(soon).observe(text);
  return soon;
})();

/* ---------- Generate ---------- */
// Split at sentence ends into pieces the engine handles well, and never leave a tiny piece alone.
function pieces(text, limit = 220) {
  const out = [];
  for (const para of text.split(/\n+/)) {
    let cur = "";
    for (let part of para.trim().split(/(?<=[.!?]["'”’)\]]*)\s+/)) {          // a full stop inside 2.5 is not a sentence end
      while (part.length > limit) {
        let cut = Math.max(part.lastIndexOf(", ", limit), part.lastIndexOf("; ", limit));
        if (cut < limit / 3) cut = part.lastIndexOf(" ", limit);
        if (cut < 1) cut = limit;
        if (cur.trim()) { out.push(cur.trim()); cur = ""; }
        out.push(part.slice(0, cut + 1).trim()); part = part.slice(cut + 1);
      }
      if (cur && (cur + part).length > limit) { out.push(cur.trim()); cur = ""; }
      cur += part + " ";
    }
    if (cur.trim()) out.push(cur.trim());
  }
  const merged = [];
  for (const p of out.filter(p => /[\p{L}\p{N}]/u.test(p))) {
    const last = merged[merged.length - 1];
    if (last && (p.length < 25 || last.length < 25) && last.length + p.length < 400) merged[merged.length - 1] = last + (/[.!?,;:]$/.test(last) ? " " : ". ") + p;
    else merged.push(p);
  }
  return merged;
}
function readWav(buf) {
  const v = new DataView(buf); let pos = 12, rate = 32000;
  while (pos + 8 <= v.byteLength) {
    const id = v.getUint32(pos), size = v.getUint32(pos + 4, true);
    if (id === 0x666d7420) rate = v.getUint32(pos + 12, true);
    if (id === 0x64617461) return { rate, data: new Int16Array(buf.slice(pos + 8, pos + 8 + (Math.min(size, v.byteLength - pos - 8) & ~1))) };
    pos += 8 + size + (size & 1);
  }
  throw new Error("The engine sent audio the page couldn't read.");
}
function writeWav(data, rate) {
  const h = new DataView(new ArrayBuffer(44)), put = (o, s) => [...s].forEach((c, i) => h.setUint8(o + i, c.charCodeAt(0)));
  put(0, "RIFF"); h.setUint32(4, 36 + data.byteLength, true); put(8, "WAVEfmt "); h.setUint32(16, 16, true);
  h.setUint16(20, 1, true); h.setUint16(22, 1, true); h.setUint32(24, rate, true); h.setUint32(28, rate * 2, true);
  h.setUint16(32, 2, true); h.setUint16(34, 16, true); put(36, "data"); h.setUint32(40, data.byteLength, true);
  return new Blob([h, data], { type: "audio/wav" });
}
function addTake(text, style, chunks, rate) {
  const all = new Int16Array(chunks.reduce((n, c) => n + c.length, 0));
  let at = 0; for (const c of chunks) { all.set(c, at); at += c.length; }
  const take = { text, style, seconds: all.length / rate, wav: writeWav(all, rate), peaks: peaks(all) };
  take.url = URL.createObjectURL(take.wav); takes.unshift(take); return take;
}
async function generate() {
  if (busy) return busy.abort();
  const text = $("text").value.trim();
  if (!text || engine !== "ready") return;
  const parts = pieces(text);
  if (!parts.length) return say("There are no words to speak.", true);
  busy = new AbortController(); wake(); audio.pause(); refresh(); orb.kick = 1;
  const style = delivery(), seed = Math.floor(Math.random() * 2 ** 31), chunks = [], began = performance.now();
  const total = parts.reduce((n, p) => n + p.length, 0), bar = f => $("script").style.setProperty("--done", f);
  let rate = 32000, done = 0, i = 0, take = null, note = "", bad = false;
  bar(.02);
  try {
    for (; i < parts.length; i++) {
      const left = (performance.now() - began) / 1000 * (total - done) / done;
      say(parts.length === 1 ? "Generating" : `Generating part ${i + 1} of ${parts.length}` + (i ? `, about ${span(left)} left` : ""));
      const r = await fetch("/api/speak", { method: "POST", signal: busy.signal, headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: parts[i], delivery: style, speed: +$("speed").value, variation: +$("variation").value, seed }) });
      if (!r.ok) throw new Error((await r.json()).error);
      const wav = readWav(await r.arrayBuffer());
      rate = wav.rate;
      if (i) chunks.push(new Int16Array(Math.round(rate * .15)));
      chunks.push(wav.data); done += parts[i].length; bar(done / total);
    }
    take = addTake(text, style, chunks, rate);
  } catch (e) {
    bad = e.name !== "AbortError";
    note = !bad ? "Stopped." : e instanceof TypeError ? "Murmur isn't responding. Check that its window is still open." : e.message;
    if (i) { take = addTake(parts.slice(0, i).join(" "), style, chunks, rate); note += ` Kept the first ${i} of ${parts.length} parts.`; }   // long scripts don't lose finished work
  }
  busy = null; refresh(); bar(0);
  if (take) select(take, !note);
  if (note) say(note, bad);
  if (take && S.settings.keep) save(take, false);
}
$("generate").onclick = generate;
addEventListener("keydown", e => { if (view() === "speak" && e.key === "Enter" && (e.ctrlKey || e.metaKey) && !busy) { e.preventDefault(); generate(); } });

/* ---------- Player ---------- */
const audio = $("audio"); let ctx, meter, bins;
function wake() {           // browsers only allow sound after a click, so connect the meter then
  if (!ctx) {
    ctx = new AudioContext(); meter = ctx.createAnalyser(); meter.fftSize = 1024; bins = new Float32Array(1024);
    ctx.createMediaElementSource(audio).connect(meter); meter.connect(ctx.destination);
  }
  ctx.resume();
}
function peaks(data, n = 160) {
  const out = [], step = data.length / n; let top = 1;
  for (let i = 0; i < n; i++) {
    let m = 0; for (let j = Math.floor(i * step); j < (i + 1) * step; j += 4) m = Math.max(m, Math.abs(data[j] || 0));
    out.push(m); top = Math.max(top, m);
  }
  return out.map(m => m / top);
}
function select(take, start) {
  current = take; audio.src = take.url; $("player").hidden = false; $("orb").removeAttribute("aria-disabled"); $("seek").value = 0;
  listTakes(); drawWave(); tick();
  if (start) { wake(); audio.play().catch(() => say("Press play to listen.")); }
}
function toggle() { wake(); audio.paused ? audio.play() : audio.pause(); }
$("play").onclick = toggle;
addEventListener("keydown", e => { if (view() === "speak" && e.key === " " && current && e.target === document.body) { e.preventDefault(); toggle(); } });
const clock = s => Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0");
function tick() {
  if (!current) return;
  if (document.activeElement !== $("seek") || !audio.paused) $("seek").value = audio.currentTime / current.seconds || 0;
  $("seek").setAttribute("aria-valuetext", `${clock(audio.currentTime)} of ${clock(current.seconds)}`);
  $("time").textContent = `${clock(audio.currentTime)} / ${clock(current.seconds)}`;
}
$("seek").oninput = () => { audio.currentTime = $("seek").value * current.seconds; drawWave(); tick(); };
let hush = 0;                                              // leaves "Saved as" up for a moment
function playing() {
  const on = !audio.paused && !audio.ended;
  $("play").innerHTML = on ? ICON.pause : ICON.play; $("play").setAttribute("aria-label", on ? "Pause" : "Play");
  if (!busy && current && performance.now() > hush) say(on ? "Speaking" : audio.ended ? "Done" : "Paused");
  listTakes();
}
audio.onplay = audio.onpause = audio.onended = playing;
$("play").innerHTML = ICON.play; $("download").innerHTML = ICON.save;
$("download").onclick = () => save(current);
async function save(take, aloud = true) {
  try {
    const done = await post(`save?text=${encodeURIComponent(take.text.slice(0, 200))}`, take.wav);
    take.saved = done.file; listTakes();
    if (aloud) hush = performance.now() + 6000, say(`Saved as ${done.file}. ${done.note}`.trim(), false, ["Show file", () => post("open", { what: "audio" }).catch(e => say(e.message, true))]);
  } catch (e) { say(e.message, true); }
}
function listTakes() {
  $("empty").hidden = takes.length > 0;
  $("list").replaceChildren(...takes.map(t => {
    const li = document.createElement("li"), p = document.createElement("p"), play = document.createElement("button"), dl = document.createElement("button");
    const on = t === current && !audio.paused && !audio.ended;
    play.className = "icon mini"; play.innerHTML = on ? ICON.pause : ICON.play; play.setAttribute("aria-label", (on ? "Pause: " : "Play: ") + t.text.slice(0, 60));
    play.onclick = () => t === current ? toggle() : select(t, true);
    dl.className = "icon"; dl.innerHTML = t.saved ? ICON.done : ICON.save; dl.title = t.saved ? `Saved as ${t.saved}` : "Save"; dl.setAttribute("aria-label", (t.saved ? "Save again: " : "Save: ") + t.text.slice(0, 60)); dl.onclick = () => save(t);
    const len = document.createElement("span"); len.className = "time"; len.textContent = `${t.style === "story" ? "Storyteller" : t.style[0].toUpperCase() + t.style.slice(1)}  ${clock(t.seconds)}`;
    p.textContent = p.title = t.text; if (t === current) li.setAttribute("aria-current", "true");
    li.append(play, p, len, dl);
    if (!t.seen) { t.seen = true; ease(li, { opacity: [0, 1], translate: ["0 -10px", "0 0"] }, 420); }
    return li;
  }));
}
function drawWave() {
  if (!current) return;
  const c = $("wave"), d = devicePixelRatio || 1, w = c.clientWidth, h = c.clientHeight;
  if (!w) return;
  if (c.width !== Math.round(w * d)) { c.width = Math.round(w * d); c.height = Math.round(h * d); }
  const g = c.getContext("2d"), css = getComputedStyle(document.documentElement), n = Math.floor(w / 4), at = audio.currentTime / current.seconds;
  g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h);
  for (let i = 0; i < n; i++) {
    const p = current.peaks[Math.floor(i / n * current.peaks.length)], bar = Math.max(2, p * h * .86);
    g.fillStyle = i / n < at ? TINTS[current.style][1] : css.getPropertyValue("--dot"); g.beginPath(); g.roundRect(i * 4, (h - bar) / 2, 2.4, bar, 1.2); g.fill();
  }
}
addEventListener("resize", drawWave);
