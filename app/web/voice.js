/* My voice: read lines aloud, add recordings, train. */
const MOODS = {
  natural: ["Natural", "the way you talk to a friend"], warm: ["Warm", "soft and kind"], excited: ["Excited", "like great news just came in"],
  curious: ["Curious", "you really want to know"], story: ["Storyteller", "slow, with a little mystery"],
};
const mic = { ctx: null, stream: null, node: null, meter: null, chunks: null, busy: false };
let PROMPTS = {}, IDS = [], at = 0, starting = false;

const voice = () => S.voices.find(v => v.id === S.voice);
const has = id => voice()?.clips[id] !== undefined;
const hint = (text, bad = false) => speakTo($("hint"), text, bad);
const post = async (path, body = {}) => {
  let r;
  try { r = await fetch("/api/" + path, { method: "POST", headers: { "Content-Type": body instanceof Blob ? "application/octet-stream" : "application/json" }, body: body instanceof Blob ? body : JSON.stringify(body) }); }
  catch { throw new Error("Murmur isn't responding. Check that its window is still open."); }
  const reply = await r.json();
  if (!r.ok) throw new Error(reply.error);
  return reply;
};

/* ---------- Lines ---------- */
function showLine(to = at, move = 0) {
  if (!IDS.length) return;
  at = (to + IDS.length) % IDS.length;
  const p = PROMPTS[IDS[at]], el = $("line");
  if (el.textContent !== p.text) { el.textContent = p.text; if (move) ease(el, { opacity: [0, 1], translate: [`${move * 24}px 0`, "0 0"] }, 340); }
  $("where").textContent = `Line ${at + 1} of ${IDS.length}`;
  $("mood").firstElementChild.style.background = ball(p.delivery);
  $("mood").lastElementChild.textContent = `${MOODS[p.delivery][0]}: ${MOODS[p.delivery][1]}`;
  orb.wish = p.delivery;
  drawLines();
}
function drawLines() {
  const box = $("lines");
  if (!box.children.length) {
    box.append(...IDS.map((id, i) => { const b = document.createElement("button"); b.onclick = () => { if (!mic.chunks) { showLine(i, Math.sign(i - at)); idle(); } }; return b; }));
    box.onkeydown = e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d && !mic.chunks) { e.preventDefault(); showLine(at + d, d); box.children[at].focus(); } };
  }
  IDS.forEach((id, i) => {
    const b = box.children[i], done = has(id);
    b.className = (done ? "done" : "") + (i === at ? " now" : ""); b.tabIndex = i === at ? 0 : -1;
    b.style.setProperty("--ball", TINTS[PROMPTS[id].delivery][1]);
    b.title = `Line ${i + 1}, ${MOODS[PROMPTS[id].delivery][0]}`; b.setAttribute("aria-label", b.title + (done ? ", recorded" : ""));
    if (i === at) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
  });
  $("hear").hidden = !has(IDS[at]) || !!mic.chunks;
  $("rec").lastElementChild.textContent = mic.chunks ? "Stop" : has(IDS[at]) ? "Record again" : "Record";
  $("rec").classList.toggle("on", !!mic.chunks);
}
const idle = () => hint(has(IDS[at]) ? "Recorded. Listen back, or go to the next line." : "Press Record or the space bar, read the line, then press again.");
$("prev").onclick = () => { if (!mic.chunks) { showLine(at - 1, -1); idle(); } };
$("next").onclick = () => { if (!mic.chunks) { showLine(at + 1, 1); idle(); } };

/* ---------- Microphone ---------- */
async function openMic() {
  if (mic.stream?.active) return mic.ctx.resume();
  if (!navigator.mediaDevices?.getUserMedia) throw new Error("This browser can't record. Open Murmur in Chrome or Edge.");
  try { mic.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: false } }); }
  catch (e) { throw new Error(e.name === "NotFoundError" ? "No microphone found. Plug one in and try again." : e.name === "NotAllowedError" ? "Murmur needs the microphone. Allow it from the icon in the address bar, then press Record." : "The microphone is in use by another app."); }
  mic.ctx = new AudioContext();
  await mic.ctx.audioWorklet.addModule("/recorder.js");
  const source = mic.ctx.createMediaStreamSource(mic.stream);
  mic.meter = mic.ctx.createAnalyser(); mic.meter.fftSize = 1024; source.connect(mic.meter);
  mic.node = new AudioWorkletNode(mic.ctx, "tap", { numberOfOutputs: 0 }); source.connect(mic.node);
  mic.node.port.onmessage = e => mic.chunks?.push(e.data);
}
function closeMic() {                                        // turns the browser's microphone light off
  mic.chunks = null; mic.stream?.getTracks().forEach(t => t.stop()); mic.ctx?.close();
  mic.stream = mic.ctx = mic.node = mic.meter = null;
  if (IDS.length) drawLines();
}
async function record() {
  if (mic.busy || !voice()) return;
  mic.busy = true;
  try {
    if (!mic.chunks) {
      audio.pause(); clipPlayer.pause(); hint("Opening the microphone");
      await openMic();
      if (view() !== "voice") return closeMic();
      mic.chunks = []; hint("Listening. Read the line, then press Stop."); drawLines();
    } else await finish();
  } catch (e) { closeMic(); hint(e.message, true); }
  finally { mic.busy = false; }
}
async function finish() {
  const chunks = mic.chunks, rate = mic.ctx.sampleRate, id = IDS[at]; mic.chunks = null;
  const raw = new Float32Array(chunks.reduce((n, c) => n + c.length, 0)); let n = 0;
  for (const c of chunks) { raw.set(c, n); n += c.length; }
  const take = checkTake(raw, rate, PROMPTS[id].text);
  if (!take.keep) { drawLines(); return hint(take.note, true); }
  await post(`voices/${S.voice}/clips/${id}`, writeWav(Int16Array.from(take.samples, v => Math.max(-1, Math.min(1, v)) * 32767), rate));
  await refreshState(); orb.kick = .6; drawLines();
  if (take.note) return hint(take.note);                     // stay here, so they can decide to read it again
  const left = [...IDS.keys()].map(i => (at + 1 + i) % IDS.length).find(i => !has(IDS[i]));
  if (left === undefined) return hint("That was the last line. Your voice is ready to train.");
  hint("Good take."); await new Promise(r => setTimeout(r, 700));
  if (!mic.chunks && IDS[at] === id) showLine(left, 1);
}
// Cut the silence around the words and judge the take.
function checkTake(raw, rate, text) {
  raw = raw.subarray(Math.round(rate * .06), Math.max(0, raw.length - Math.round(rate * .1)));       // the key press itself
  const step = Math.round(rate * .02), loud = [];
  for (let i = 0; i + step <= raw.length; i += step) { let s = 0; for (let j = i; j < i + step; j++) s += raw[j] * raw[j]; loud.push(Math.sqrt(s / step)); }
  const sorted = [...loud].sort((a, b) => a - b), quiet = sorted[Math.floor(sorted.length * .08)] || 0, top = sorted[Math.floor(sorted.length * .95)] || 0;
  const bar = Math.max(quiet * 2.2, top * .07), first = loud.findIndex((v, i) => v > bar && loud[i + 1] > bar), last = loud.findLastIndex((v, i) => v > bar && loud[i - 1] > bar);
  if (top < .003 || first < 0 || last <= first) return { keep: false, note: "I couldn't hear anything. Check which microphone is in use, then try again." };
  const samples = raw.subarray(Math.max(0, first * step - Math.round(rate * .2)), Math.min(raw.length, (last + 1) * step + Math.round(rate * .25)));
  const seconds = (last + 1 - first) * .02, words = text.split(/\s+/).length;
  if (seconds < words / 6.5) return { keep: false, note: "That ended too early. Read the whole line, then press Stop." };
  if (seconds > 30) return { keep: false, note: "That was too long. Record one line at a time." };
  let clipped = 0; for (const v of samples) if (Math.abs(v) > .985) clipped++;
  const note = clipped > rate * .003 ? "Saved, but it's too loud and crackles. Move back a little and record it again."
    : top < .018 ? "Saved, but it's very quiet. Move closer to the microphone and record it again."
    : top / Math.max(quiet, 1e-5) < 6 ? "Saved, but there's a lot of background noise. A quieter room will sound better." : "";
  return { keep: true, samples, note };
}
$("rec").onclick = record;
const clipPlayer = new Audio();
$("hear").onclick = () => { clipPlayer.src = `/api/voices/${S.voice}/clips/${IDS[at]}?${Date.now()}`; clipPlayer.play().catch(() => hint("That recording couldn't be played.", true)); };
addEventListener("keydown", e => {
  if (view() !== "voice" || e.key !== " " || e.repeat || !voice() || $("ask").open || e.target.closest?.("input, select, textarea, button:not(#rec, #orb, #lines button), a, label")) return;
  e.preventDefault(); record();
});
addEventListener("keyup", e => { if (view() === "voice" && e.key === " " && e.target.closest?.("#rec, #orb, #lines button")) e.preventDefault(); });
document.addEventListener("visibilitychange", () => { if (document.hidden) closeMic(); });

/* ---------- Recordings they already have ---------- */
const lengthOf = file => new Promise(done => { const a = new Audio(), url = URL.createObjectURL(file), end = s => { URL.revokeObjectURL(url); done(s); };
  a.onloadedmetadata = () => end(isFinite(a.duration) ? a.duration : 0); a.onerror = () => end(0); a.preload = "metadata"; a.src = url; });
async function addAudio(files) {
  for (const f of files) {
    $("ownNote").textContent = `Adding ${f.name}`; $("ownNote").hidden = false;
    try { await post(`voices/${S.voice}/uploads?name=${encodeURIComponent(f.name)}&seconds=${await lengthOf(f)}`, f.slice()); }
    catch (e) { return hint(`${f.name}: ${e.message}`, true); }
    finally { await refreshState(); drawUploads(); }
  }
}
$("add").onchange = async e => { const files = [...e.target.files]; e.target.value = ""; await addAudio(files); };
function drawUploads() {
  const list = voice()?.uploads || [];
  $("ownNote").hidden = !!list.length; $("ownNote").textContent = "Voice notes and other clean recordings of you help too. Drop them here.";
  $("uploads").replaceChildren(...list.map(u => row(u.name, u.seconds ? clock(u.seconds) : "", [["Remove", ICON.bin, async () => {
    if (await ask("Remove this recording?", `${u.name} will be deleted from your Murmur library. The original stays where it was.`, "Remove")) { await post(`voices/${S.voice}/forget`, { upload: u.name }).catch(e => hint(e.message, true)); refreshState(); }
  }]])));
}
function row(text, side, buttons) {
  const li = document.createElement("li"), p = document.createElement("p"), s = document.createElement("span");
  p.textContent = p.title = text; s.textContent = side; s.className = "time"; li.append(p, s);
  for (const [label, icon, run] of buttons) { const b = document.createElement("button"); b.className = "icon"; b.innerHTML = icon; b.title = label; b.setAttribute("aria-label", `${label}: ${text}`); b.onclick = run; li.append(b); }
  return li;
}

/* ---------- How much there is ---------- */
const MARKERS = [60, 180, 360], STOPS = 21;                  // seconds: enough, good, great
$("meter").append(...Array.from({ length: STOPS }, (_, i) => { const d = document.createElement("i"); d.style.left = `calc(10px + (100% - 20px) * ${i / (STOPS - 1)})`; return d; }));
function drawAmount() {
  const s = voice()?.seconds || 0, to = [0, ...MARKERS], k = to.findLastIndex(x => s >= x);
  const place = k >= 3 ? 1 : k === 0 ? s / 60 * .12 : .12 + (k - 1) * .44 + (s - to[k]) / (to[k + 1] - to[k]) * .44;      // the three words sit at the left, middle and right
  $("amount").textContent = s < 60 ? `${Math.round(s)} sec` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} sec`;
  [...$("meter").children].forEach((d, i) => { const f = i / (STOPS - 1), on = s > 0 && f <= place; d.className = on ? "on" : ""; d.style.setProperty("--s", on ? .5 : .25); });
}

/* ---------- Training ---------- */
function drawTrain() {
  const v = voice(), t = v?.training; if (!v) return;
  const say = (title, text, buttons = [], extra = "") => {
    $("train").innerHTML = `<div class="head"><h2 class="label">Training</h2></div><h3></h3>${extra}<p class="note"></p><div class="row"></div>`;
    $("train").querySelector("h3").textContent = title; $("train").querySelector(".note").textContent = text;
    $("train").querySelector(".row").append(...buttons.map(([label, what, main]) => {
      const b = document.createElement(typeof what === "string" ? "a" : "button"); b.className = main ? "main" : "chip"; b.textContent = label;
      if (typeof what === "string") { b.href = what; if (!what.startsWith("#")) { b.target = "_blank"; b.rel = "noopener"; } } else b.onclick = async () => { b.disabled = true; try { await what(); } catch (e) { hint(e.message, true); } b.disabled = false; await refreshState(); drawTrain(); };
      return b;
    }));
  };
  const bar = `<div class="steps" aria-hidden="true">${Array.from({ length: t?.steps || 7 }, (_, i) => `<i class="${i + 1 < t?.step ? "on" : i + 1 === t?.step ? "now" : ""}"></i>`).join("")}</div>`;
  const begin = () => post(`voices/${v.id}/train`), files = ["Show files", () => post("open", { what: "training", voice: v.id })];
  const over = ["Start over", async () => { if (await ask("Start this training over?", "This removes the files Murmur prepared for Colab. Your recordings stay.", "Start over")) await post(`voices/${v.id}/cancel`); }];
  if (t && !t.done) {
    if (t.failed) return say("Training stopped", t.label, [["Open Colab", t.colab, true], over], bar);
    if (t.step) return say(t.label, `Step ${t.step} of ${t.steps}. Keep the Colab tab open. Your voice appears here when it's finished.`, [["Open Colab", t.colab]], bar);
    if (!t.drive) return say("Two files are ready", `In Colab, open the Upload tab and choose "Train ${v.id}". Press Runtime, then Run all, and choose training.zip when it asks.`, [["Open Colab", t.colab, true], files, over]);
    if (!t.synced) return say("Sending to your Google Drive", "Google Drive is uploading your recordings. This can take a few minutes on a slow connection.", [over], '<div class="steps wait" aria-hidden="true"><i></i><i></i><i></i></div>');
    return say("Press Run all in Colab", "Colab opens with everything filled in. Choose Runtime, then Run all, and allow Google Drive.", [["Open Colab", t.colab, true], over]);
  }
  if (t?.done && v.trained !== t.job) return say("Bringing your voice to this computer", "This takes a moment.", [], '<div class="steps wait" aria-hidden="true"><i></i><i></i><i></i></div>');
  if (v.trained) return say("Your voice is ready", "Added more recordings? Train again to use them.", [["Use it", "#/speak", true], ["Train again", begin]]);
  if (v.seconds < 45) return say("About a minute is enough", "Read at least the first 12 lines. The more you read, the closer it gets to you.");
  say("Ready to train", "Training is free on Google Colab, with your own Google account. You press Run all once, and it does the rest.", [["Train my voice", begin, true]]);
}

/* ---------- First voice ---------- */
function places(box) {                                       // the choice of folder: this computer, a cloud app's folder, or any folder
  const L = S.library, sys = S.system?.id || "windows", clouds = L.clouds || [], found = clouds.filter(c => c.found);
  const all = [["pc", "This computer", OS[sys] || "On this computer", sys], ["cloud", "Cloud storage", found.length ? `${found.length} found on this computer` : "Drive, iCloud, Dropbox and more", "cloud"],
    ["pick", "Another folder", "You choose", "pick"]];
  box.innerHTML = all.map(([k, , , icon], i) => `<label><input type="radio" name="place" value="${k}" ${i ? "" : "checked"}><span class="ic">${brand(icon)}</span><b></b><span></span></label>`).join("");
  all.forEach(([, title, text], i) => { const l = box.children[i]; l.querySelector("b").textContent = title; l.querySelector("span:last-child").textContent = l.title = text; });
  const list = $("cloudList"), order = [...found, ...clouds.filter(c => !c.found && c.app), ...clouds.filter(c => !c.app)];
  list.innerHTML = `<div class="clouds" role="radiogroup" aria-label="Cloud storage">${order.map((c, i) => `<label class="${c.found ? "found" : ""}"><input type="radio" name="cloud" value="${c.id}" ${c.app ? "" : "disabled"} ${i ? "" : "checked"}>${brand(c.id, 18)}<span></span></label>`).join("")}</div><p class="note" aria-live="polite"></p>`;
  order.forEach((c, i) => { const l = list.querySelector(".clouds").children[i]; l.querySelector("span").textContent = c.name;
    l.title = c.found ? "Found on this computer" : c.app ? `Not found. Pick it to show Murmur where its folder is.` : `${c.name} has no app for ${OS[sys]}`; });
  const say = () => { const c = clouds.find(x => x.id === list.querySelector("[name=cloud]:checked")?.value); if (!c) return;
    list.querySelector(".note").textContent = (c.found ? "" : `Murmur asks where your ${c.name} folder is. `)
      + (c.colab ? "Colab opens it by itself, so training starts in one click." : "Training works too: you pick the training file in Colab yourself."); };
  const show = () => { list.hidden = box.querySelector("[name=place]:checked")?.value !== "cloud"; say(); };
  box.onchange = show; list.onchange = say; show();
}
const chosenPlace = () => { const p = $("begin").querySelector("[name=place]:checked")?.value || "pc"; return p === "cloud" ? $("cloudList").querySelector("[name=cloud]:checked")?.value || "pc" : p; };
$("begin").onsubmit = async e => {
  e.preventDefault(); const go = $("begin").querySelector("button.main"); go.disabled = true;
  try {
    if (!S.library.path && (await post("library", { where: chosenPlace() })).cancelled) return;
    await post("voices", { name: $("name").value, mine: $("mine").checked });
    starting = false; $("begin").reset(); at = 0; await refreshState(); showLine(0); idle(); $("rec").focus({ focusVisible: false });
  } catch (err) { hint(err.message, true); }
  finally { go.disabled = false; }
};
for (const input of document.querySelectorAll("[data-import]")) input.onchange = async () => {
  const file = input.files[0]; input.value = ""; if (!file) return;
  const tell = view() === "voice" ? hint : t => $("path").textContent = t;
  try {
    if (!S.library.path) { if ((await post("library", { where: chosenPlace() })).cancelled) return; }
    tell("Opening the voice file"); await post("import", file.slice()); starting = false; await refreshState(); location.hash = "#/speak";
  } catch (e) { tell(e.message, true); }
};
/* ---------- Choosing a voice: a small menu in the app's own style ---------- */
const hue = name => TINTS[Object.keys(TINTS)[[...name].reduce((n, c) => n + c.charCodeAt(0), 0) % 5]];
const face = (el, name) => { const [a, b, c] = hue(name); el.textContent = [...name.trim()][0]?.toUpperCase() || "?"; el.style.background = `radial-gradient(circle at 30% 25%, ${c}, ${b} 55%, ${a})`; };
async function choose(id) {
  $("voiceMenu").hidePopover();
  if (id === "+") { starting = true; return drawVoice(); }
  if (id === S.voice) return;
  await post(`voices/${id}/select`).catch(err => hint(err.message, true)); at = 0; await refreshState(); firstLine();
}
function drawPick() {
  const v = voice(), menu = $("voiceMenu");
  face($("pick").querySelector(".face"), v.name); $("pick").querySelector(".who").textContent = v.name;
  if (menu.matches(":popover-open")) return;                 // don't rebuild under the pointer
  menu.replaceChildren(...S.voices.map(x => {
    const b = document.createElement("button"), f = document.createElement("span"), t = document.createElement("span"), n = document.createElement("small");
    b.setAttribute("role", "menuitemradio"); b.setAttribute("aria-checked", x.id === S.voice); b.onclick = () => choose(x.id);
    f.className = "face small"; face(f, x.name); t.textContent = x.name; n.textContent = x.trained ? "Trained" : x.seconds ? `${clock(x.seconds)} recorded` : "New";
    t.append(n); b.append(f, t); b.insertAdjacentHTML("beforeend", CHECK); return b;
  }), Object.assign(document.createElement("hr"), {}), (() => { const b = document.createElement("button"); b.setAttribute("role", "menuitem"); b.className = "add"; b.innerHTML = '<span class="face small plus" aria-hidden="true">+</span><span>New voice</span>'; b.onclick = () => choose("+"); return b; })());
}
$("voiceMenu").addEventListener("beforetoggle", e => {
  if (e.newState !== "open") return $("pick").setAttribute("aria-expanded", "false");
  const r = $("pick").getBoundingClientRect(); Object.assign($("voiceMenu").style, { left: r.left + "px", top: r.bottom + 8 + "px", minWidth: Math.max(240, r.width) + "px" });
  $("pick").setAttribute("aria-expanded", "true");
  requestAnimationFrame(() => ($("voiceMenu").querySelector("[aria-checked=true]") || $("voiceMenu").querySelector("button"))?.focus());
});
$("voiceMenu").onkeydown = e => {
  const items = [...$("voiceMenu").querySelectorAll("button")], i = items.indexOf(document.activeElement), d = { ArrowDown: 1, ArrowUp: -1 }[e.key];
  if (d) { e.preventDefault(); items[(i + d + items.length) % items.length].focus(); }
  if (e.key === "Home" || e.key === "End") { e.preventDefault(); items[e.key === "Home" ? 0 : items.length - 1].focus(); }
};
addEventListener("scroll", () => $("voiceMenu").matches(":popover-open") && $("voiceMenu").hidePopover(), { passive: true });
function firstLine() { const open = IDS.findIndex(id => !has(id)); showLine(open < 0 ? 0 : open); idle(); }

let wasReady = false;
async function drawVoice() {
  if (!IDS.length) { try { PROMPTS = await (await fetch("/api/prompts")).json(); IDS = Object.keys(PROMPTS); } catch { return; } }
  const first = starting || !voice(), box = $("begin");
  $("voice").classList.toggle("first", first);
  for (const el of $("voice").children) if (!el.classList.contains("listen")) el.hidden = el === box ? !first : first;
  if (first) {
    closeMicIfOpen(); wasReady = false; orb.wish = "natural"; $("places").hidden = !!S.library.path;
    const more = S.voices.length > 0;                        // the first voice is usually their own: ask for their name
    $("beginTitle").textContent = more ? "Add another voice" : "Make a copy of your voice"; $("nameLabel").textContent = more ? "Whose voice is this?" : "What's your name?"; $("name").placeholder = more ? "Their name" : "Your name";
    if (!$("places").querySelector("label")) places($("places").querySelector(".cards"));
    if (S.problem) hint(S.problem, true); else if (!$("hint").classList.contains("bad")) hint("A quiet room and a microphone are all you need.");
    return;
  }
  drawPick();
  if (!wasReady) { wasReady = true; firstLine(); }
  drawLines(); drawUploads(); drawAmount(); drawTrain();
}
const closeMicIfOpen = () => mic.stream && closeMic();
