// Murmur preview: answers the page's /api/ calls inside the browser, so the
// interface can be tried online. Nothing is recorded, uploaded or sent anywhere,
// and there is no voice engine, so Generate explains that instead of speaking.
(() => {
  const NO_VOICE = "This online preview has no voice engine. Run Murmur on your own PC to hear your voice.";
  const NOT_HERE = "That only works in Murmur on your own PC.";
  const now = new Date(), job = now.toISOString().slice(0, 10).replace(/-/g, "") + "-090000";
  const S = {
    app: "murmur-app", voice: "maya", problem: "", mp3: true,
    voices: [{ id: "maya", name: "Maya", clips: {}, uploads: [], seconds: 0, trained: job,
               deliveries: ["natural", "warm", "excited", "curious", "story"], training: null }],
    engine: { state: "ready", message: "", installed: true, nvidia: true, where: "", device: "auto",
              install: { phase: "", fraction: 0, error: "", folder: "C:\\Murmur\\engine", size: 5744891255,
                         unpacked: 10900000000, have: 0, free: 120e9, need: 0 } },
    clean: { phase: "", error: "", done: "" },
    settings: { format: "mp3", keep: false, say_as: { Siobhan: "Shivawn" } },
    library: { path: "C:\\Users\\you\\Murmur Library", drive: false, drive_path: "", pc_path: "C:\\Users\\you\\Murmur Library" },
  };
  const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  const nope = (msg = NOT_HERE) => json({ error: msg }, 400);
  let prompts;
  const real = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    if (url.origin !== location.origin || !url.pathname.startsWith("/api/")) return real(input, init);
    const path = url.pathname.slice(5), body = init.body && typeof init.body === "string" ? JSON.parse(init.body) : {};
    const voice = S.voices.find(v => v.id === S.voice);
    if (path === "state") return json(S);
    if (path === "prompts") { prompts ||= await (await real("/prompts.json")).json(); return json(prompts); }
    if (path === "speak") { await new Promise(r => setTimeout(r, 900)); return nope(NO_VOICE); }
    if (path === "settings") { Object.assign(S.settings, body); if (body.device) S.engine.device = body.device; return json({ ok: true }); }
    if (path === "voices") {
      const id = (body.name || "voice").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "voice";
      S.voices.push({ id, name: body.name || "My voice", clips: {}, uploads: [], seconds: 0, trained: "", deliveries: [], training: null });
      S.voice = id; return json({ id });
    }
    let m;
    if ((m = path.match(/^voices\/([^/]+)\/select$/))) { S.voice = m[1]; return json({ ok: true }); }
    if ((m = path.match(/^voices\/([^/]+)\/clips\/(.+)$/)) && voice) {      // keep the take's length only, never the sound
      const bytes = init.body?.size || 0; voice.clips[m[2]] = Math.max(1, Math.round(bytes / 96000)); voice.seconds = Object.values(voice.clips).reduce((a, b) => a + b, 0);
      return json({ ok: true });
    }
    if (path === "danger/sizes") return json({ engine: { path: S.engine.install.folder, owned: true, bytes: 10.9e9, lite: false, slim: 2.6e9 }, models: 480e6, audio: 0, audio_files: 0 });
    return nope();
  };
  document.addEventListener("DOMContentLoaded", () => {
    const bar = document.createElement("p");
    bar.className = "preview-bar";
    bar.innerHTML = "You're trying a preview of Murmur. Nothing here records, trains or speaks. <a href=\"https://github.com/iamthoufic/murmur\" target=\"_blank\" rel=\"noopener\">Get Murmur for your PC</a>";
    document.body.prepend(bar);
  });
})();
