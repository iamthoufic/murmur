// Murmur preview: the page exactly as a brand-new user first sees it, with no
// voice, no library and no engine. It answers the page's /api/ calls inside the
// browser, so nothing is recorded, saved, uploaded or sent anywhere, and the
// buttons that would do real work explain that this is only a preview.
(() => {
  const NOT_HERE = "This is only a preview of Murmur, so nothing here records, saves or speaks. Get Murmur for your PC to make your own voice.";
  const S = {
    app: "murmur-app", voice: "", voices: [], problem: "", mp3: true,
    engine: { state: "novoice", message: "", installed: false, nvidia: true, where: {}, device: "auto",
              install: { phase: "", fraction: 0, error: "", folder: "C:\\Murmur\\engine", size: 5744891255,
                         unpacked: 10900000000, have: 0, free: 120e9, need: 16644891255 } },
    clean: { phase: "", error: "", done: "" },
    settings: { format: "mp3", keep: false, say_as: {} },
    library: { path: "", drive: false, drive_path: "", pc_path: "C:\\Users\\you\\Murmur Library" },
  };
  const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  let prompts;
  const real = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    if (url.origin !== location.origin || !url.pathname.startsWith("/api/")) return real(input, init);
    const path = url.pathname.slice(5);
    if (path === "state") return json(S);
    if (path === "prompts") { prompts ||= await (await real("/prompts.json")).json(); return json(prompts); }
    if (path === "danger/sizes") return json({ engine: null, models: 0, audio: 0, audio_files: 0 });
    if (path === "settings" && typeof init.body === "string") {      // looks and choices still change, but only in this tab
      const body = JSON.parse(init.body); Object.assign(S.settings, body); if (body.device) S.engine.device = body.device;
      return json({ ok: true });
    }
    return json({ error: NOT_HERE }, 400);
  };
  document.addEventListener("DOMContentLoaded", () => {
    const bar = document.createElement("p");
    bar.className = "preview-bar";
    bar.innerHTML = "You're looking at a preview of Murmur. Nothing here records, trains or speaks. <a href=\"https://github.com/iamthoufic/murmur\" target=\"_blank\" rel=\"noopener\">Get Murmur for your PC</a>";
    document.body.prepend(bar);
    const tag = document.createElement("a");
    tag.className = "preview-tag"; tag.textContent = "Preview"; tag.title = "A preview of Murmur. Nothing here records, trains or speaks.";
    tag.href = "https://github.com/iamthoufic/murmur"; tag.target = "_blank"; tag.rel = "noopener";
    const brand = document.querySelector(".brand"), row = document.createElement("div");      // keep the header's three columns intact
    row.className = "brand-row"; brand.before(row); row.append(brand, tag);
  });
})();
