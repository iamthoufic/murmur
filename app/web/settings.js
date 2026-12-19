/* Settings */
const FONTS = { clean: ["Clean", "Geist"], soft: ["Soft", "Manrope"], editorial: ["Editorial", "Newsreader"], mono: ["Mono", "JetBrains Mono"] };
const CHECK = '<svg width="18" height="18" viewBox="0 0 24 24"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>';

$("fonts").innerHTML = Object.entries(FONTS).map(([id, [name, face]]) => `<label><input type="radio" name="font" value="${id}" ${root.dataset.font === id ? "checked" : ""}><b style="font-family:'${face}'">Ag</b><span>${name}</span>${CHECK}</label>`).join("");
$("fonts").onchange = e => morph("font", async () => {
  await document.fonts.load(`20px "${FONTS[e.target.value][1]}"`);      // have it ready first, so nothing jumps
  keep("font", root.dataset.font = e.target.value); placeCaret();
});

$("marks").innerHTML = Object.entries(MARKS).map(([id, name]) => `<label><input type="radio" name="mark" value="${id}" ${root.dataset.mark === id ? "checked" : ""}><span class="logo" data-mark="${id}"></span>${name}</label>`).join("");
$("marks").onchange = e => { keep("mark", root.dataset.mark = e.target.value); $("favicon").href = `/icons/tab-${e.target.value}.png`; ease(document.querySelector(".show .logo"), { opacity: [.3, 1] }, 380); };
for (const el of document.querySelectorAll(".logo:not(:has(canvas))")) { const c = document.createElement("canvas"); c.setAttribute("aria-hidden", "true"); el.prepend(c); }      // the globe behind the head, painted in orb.js

const system = matchMedia("(prefers-color-scheme: dark)"), chosen = () => { try { return localStorage.getItem("theme") || "system"; } catch { return "system"; } };
$("themes").innerHTML = [["light", "Light"], ["dark", "Dark"], ["system", "Match Windows"]].map(([id, name]) => `<label><input type="radio" name="theme" value="${id}" ${chosen() === id ? "checked" : ""}><span class="peek ${id}"><i></i><i></i><i></i></span>${name}</label>`).join("");
function setTheme(id, from) {
  const want = id === "system" ? system.matches ? "dark" : "light" : id;
  if (want !== root.dataset.theme) morph("theme", () => { root.dataset.theme = want; drawWave(); }, from);
}
$("themes").onchange = e => { keep("theme", e.target.value); setTheme(e.target.value, e.target.closest("label")); };
system.onchange = () => chosen() === "system" && setTheme("system");
const themer = () => $("themer").setAttribute("aria-label", `Switch to ${root.dataset.theme === "dark" ? "light" : "dark"} theme`);
$("themer").onclick = () => {                                // quick switch in the header; Settings keeps the full choice
  const next = root.dataset.theme === "dark" ? "light" : "dark"; keep("theme", next);
  const radio = document.querySelector(`[name=theme][value=${next}]`); if (radio) radio.checked = true;
  setTheme(next, $("themer")); setTimeout(themer, 50);
};
new MutationObserver(themer).observe(root, { attributes: true, attributeFilter: ["data-theme"] }); themer();

/* ---------- A question before anything is removed ---------- */
function ask(title, text, yes, { bad = false, step = "" } = {}) {
  const d = $("ask"); d.querySelector("h2").textContent = title; d.querySelector("p.note").textContent = text; d.querySelector(".main").textContent = yes;
  d.querySelector(".count").textContent = step; d.classList.toggle("bad", bad); d.returnValue = ""; d.showModal();
  if (bad) d.querySelector("button.chip").focus();             // a dangerous question starts on Cancel
  return new Promise(done => d.onclose = () => done(d.returnValue === "yes"));
}

/* ---------- Storage, voices, saving ---------- */
const tell = (id, e) => { $(id).textContent = e.message; $(id).classList.add("bad"); };
async function moveTo(where, label) {
  const L = S.library, copy = S.voices.length > 0 && await ask(`Switch to ${label}?`, "Your voices, recordings and saved audio are copied there. The current folder stays as it is, so nothing is lost.", "Copy and switch");
  if (S.voices.length && !copy) return;
  $("path").classList.remove("bad"); $("path").textContent = L.path ? "Copying. Large voices can take a few minutes." : "Setting up";
  try { await post("library", { where, copy }); shown = ""; await refreshState(); } catch (e) { tell("path", e); }
}
const button = (label, run, main) => { const b = document.createElement("button"); b.className = main ? "main" : "chip"; b.textContent = label; b.onclick = run; return b; };

const gb = b => b >= 1e9 ? `${(b / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(b / 1e6))} MB`;
function drawEngine() {
  const E = S.engine, I = E.install, box = $("engineBox"), pct = Math.floor(I.fraction * 100);
  const name = { downloading: "Downloading", checking: "Checking the download", unpacking: "Unpacking" }[I.phase];
  if (name && box.dataset.phase === I.phase) {              // only the numbers move, so the button stays put under the pointer
    box.querySelector(".bar").style.setProperty("--done", I.fraction); box.querySelector(".pct").textContent = pct + "%"; return;
  }
  box.dataset.phase = I.phase; box.innerHTML = '<h2>Voice engine</h2><p class="note"></p><div class="row"></div>';
  const note = box.querySelector(".note"), act = box.querySelector(".row");
  const run = path => async () => { try { await post(path); await refreshState(); } catch (e) { note.textContent = e.message; note.classList.add("bad"); } };
  if (name) {
    note.insertAdjacentHTML("beforebegin", `<div class="doing"><span>${name}</span><span class="pct">${pct}%</span></div><div class="bar" style="--done:${I.fraction}"></div>`);
    note.textContent = I.phase === "downloading" ? "You can keep recording meanwhile. If you stop, it continues from the same place later." : "Almost there.";
    return act.append(button("Stop", run("engine/stop")));
  }
  if (E.installed) {
    const on = E.where?.label ? ` on ${E.where.device === "cpu" ? "the processor" : E.where.label}` : "";
    note.textContent = { ready: `Running${on}.`, starting: `${E.message === "Warming up" ? "Warming up" : "Loading your voice"}${on}.`, novoice: "Installed. It starts when you have a voice." }[E.state] || `Installed. ${E.message}`;
    if (E.where?.fallback) note.textContent += " The graphics card ran out of memory, so Murmur switched to the processor. It's slower but works.";
    if (E.nvidia) {                                          // processor or graphics card
      const pair = document.createElement("div"); pair.className = "pair"; pair.setAttribute("role", "radiogroup"); pair.setAttribute("aria-label", "Run on");
      pair.innerHTML = [["auto", "Graphics card"], ["cpu", "Processor"]].map(([v, t]) => `<label><input type="radio" name="device" value="${v}" ${E.device === v ? "checked" : ""}>${t}</label>`).join("");
      pair.onchange = e => post("settings", { device: e.target.value }).then(refreshState).catch(err => { note.textContent = err.message; note.classList.add("bad"); });
      note.before(pair);
    } else note.textContent += " This PC has no NVIDIA graphics card, so it uses the processor. Speaking takes longer.";
    if (E.state === "error") act.append(button("Try again", run(`voices/${S.voice}/select`)));
    return;
  }
  const short = !I.error && I.free < I.need;      // space only comes up when there isn't enough of it
  note.textContent = I.error || (short ? `There isn't enough space here. The engine needs ${gb(I.need)} free while it installs. Choose another folder, or free up some space.`
    : `Download the voice engine so Murmur can speak on this PC. It's a one-time ${gb(I.size)} download${I.have ? ` (${gb(I.have)} done)` : ""} and takes about ${Math.round(I.unpacked / 1e9)} GB once installed.` + (E.nvidia ? "" : " This PC has no NVIDIA graphics card, so speaking will be slower."));
  note.classList.toggle("bad", !!I.error || short);
  act.append(button(I.have ? "Continue download" : "Install", run("engine/install"), true), button("Change folder", run("engine/folder")));
}
function drawSettings() {
  const L = S.library;
  $("path").classList.toggle("bad", !!S.problem); $("path").textContent = S.problem || (L.path ? `${L.drive ? "In your Google Drive" : "On this PC"}: ${L.path}` : "Not chosen yet.");
  const here = L.path === L.pc_path ? "pc" : L.path === L.drive_path ? "drive" : "";
  $("storage").replaceChildren(...[here !== "pc" && button("This PC", () => moveTo("pc", "this PC")), L.drive_path && here !== "drive" && button("Google Drive", () => moveTo("drive", "Google Drive")),
    button("Another folder", () => moveTo("pick", "another folder")), L.path && button("Open folder", () => post("open", { what: "library" }).catch(e => tell("path", e)))].filter(Boolean));
  $("voiceList").replaceChildren(...S.voices.map(v => {
    const li = row(v.name, v.trained ? "Trained" : clock(v.seconds) + " recorded", [["Delete", ICON.bin, async () => {
      if (await ask(`Delete ${v.name}?`, "This removes the recordings and the trained voice from your library. It can't be undone here.", "Delete voice")) { await post(`voices/${v.id}/delete`).catch(e => tell("path", e)); await refreshState(); }
    }]]), use = document.createElement("button");
    use.className = "use"; use.setAttribute("aria-label", `Use ${v.name}`); use.onclick = () => post(`voices/${v.id}/select`).then(refreshState).catch(e => tell("path", e)); li.prepend(use);
    if (v.id === S.voice) li.setAttribute("aria-current", "true"); return li;
  }));
  for (const i of document.getElementsByName("format")) i.checked = i.value === S.settings.format;
  $("keep").checked = S.settings.keep; $("openAudio").disabled = !L.path;
  if (document.activeElement !== $("sayAs")) $("sayAs").value = Object.entries(S.settings.say_as).map(([a, b]) => `${a} = ${b}`).join("\n");
}
$("format").onchange = e => post("settings", { format: e.target.value }).then(refreshState);
$("keep").onchange = e => post("settings", { keep: e.target.checked }).then(refreshState);
$("sayAs").onchange = e => post("settings", { say_as: Object.fromEntries(e.target.value.split("\n").filter(l => l.includes("=")).map(l => [l.slice(0, l.indexOf("=")).trim(), l.slice(l.indexOf("=") + 1).trim()])) }).then(refreshState);
$("openAudio").onclick = () => post("open", { what: "audio" }).catch(e => tell("path", e));
$("newVoice").onclick = () => { starting = true; location.hash = "#/voice"; };

/* ---------- Danger zone: every action asks twice ---------- */
let sizes = null, cleaning = "";
async function measure() { try { sizes = await post("danger/sizes"); } catch { sizes = null; } drawDanger(); }
const DOING = { moving: "Setting the unused engine files aside", checking: "Checking your voice still speaks without them. This can take a minute", deleting: "Deleting the unused files",
  removing: "Removing the voice engine", resetting: "Deleting trained voices and saved audio" };
function drawDanger() {
  const C = S.clean || {}, E = sizes?.engine, busy = !!C.phase, ours = E?.owned, has = S.voices.some(v => v.trained);
  if (cleaning && !busy) measure();                              // a job just finished: the sizes changed
  cleaning = C.phase || "";
  $("dangerSays").textContent = busy ? DOING[C.phase] + "…" : C.error || C.done || "";
  $("dangerSays").classList.toggle("bad", !busy && !!C.error); $("dangerSays").hidden = !$("dangerSays").textContent;
  const set = (id, note, ok) => { $(id + "Note").textContent = note; $(id === "remove" ? "removeEngine" : id).disabled = busy || !ok; };
  if (!sizes) { for (const id of ["slim", "remove", "reset"]) set(id, "Measuring…", false); return; }
  set("slim", !E ? "Install the voice engine first." : !ours ? "Murmur didn't install this engine, so it leaves it alone." : !E.slim ? `Done. ${gb(E.lite?.freed || 0)} freed, and your voice sounds the same.`
    : !has ? `Frees about ${gb(E.slim)}. Train a voice first, so Murmur can check it still speaks afterwards.`
    : `Deletes about ${gb(E.slim)} that only training uses. Your voice sounds exactly the same. Undoing it means downloading the engine again.`, E && ours && E.slim && has);
  set("remove", !E ? "The engine isn't installed." : !ours ? `Murmur didn't install the engine in ${E.path}, so it won't delete it.`
    : `Deletes the engine (${gb(E.bytes)}). Your voices and recordings stay. To speak again, download it again (5.7 GB).`, E && ours);
  const parts = [E && ours && `the engine (${gb(E.bytes)})`, sizes.models && `trained voices (${gb(sizes.models)})`, sizes.audio_files && `${sizes.audio_files} saved audio file${sizes.audio_files === 1 ? "" : "s"} (${gb(sizes.audio)})`].filter(Boolean);
  set("reset", parts.length ? `Deletes ${parts.join(", ").replace(/, ([^,]*)$/, " and $1")}. Keeps your recordings, so you can train again.` : "Nothing to delete yet.", parts.length > 0);
}
async function twice(first, second, job) {
  if (!await ask(...first, { step: "Step 1 of 2" })) return;
  if (!await ask(...second, { bad: true, step: "Step 2 of 2" })) return;
  try { await post("danger", { do: job }); await refreshState(); } catch (e) { $("dangerSays").textContent = e.message; $("dangerSays").classList.add("bad"); $("dangerSays").hidden = false; }
}
$("slim").onclick = () => twice(
  ["Free up engine space?", `Murmur deletes about ${gb(sizes.engine.slim)} of engine files that only training uses: speech recognition and vocal separation models, and training-only base models. Training happens on Colab, so this PC doesn't need them.`, "Continue"],
  ["Delete these files?", "First Murmur sets them aside and has your voice say a word. Only if that works are they deleted; if not, everything is put back. To get them back later, you'd download the engine again (5.7 GB).", `Free up ${gb(sizes.engine.slim)}`], "slim");
$("removeEngine").onclick = () => twice(
  ["Remove the voice engine?", `This deletes ${gb(sizes.engine.bytes)} from ${sizes.engine.path}. Your voices, recordings and saved audio stay.`, "Continue"],
  ["Delete the engine for good?", "Murmur can't speak until you download the engine again, a 5.7 GB download.", "Remove engine"], "remove");
$("reset").onclick = () => twice(
  ["Start over?", `${$("resetNote").textContent} Your settings stay too.`, "Continue"],
  ["This can't be undone", "Trained voices and saved audio are deleted for good, including voice files Murmur saved to your Downloads folder. Voices opened from a file have no recordings, so they're removed too.", "Delete and start over"], "reset");
