// Murmur preview: the page exactly as a brand-new user first sees it, with no
// voice, no library and no engine. It answers the page's /api/ calls inside the
// browser, so nothing is recorded, saved, uploaded or sent anywhere, and the
// buttons that would do real work explain that this is only a preview.
(() => {
  const NOT_HERE = "This is only a preview of Murmur, so nothing here records, saves or speaks. Get Murmur for your computer to make your own voice.";
  const ua = navigator.userAgent, OS_ID = /Win/.test(ua) ? "windows" : /Mac/.test(ua) ? "mac" : "linux";      // the visitor's own system, read in their browser only
  const APPS = { drive: ["Google Drive", "wm"], icloud: ["iCloud Drive", "wm"], onedrive: ["OneDrive", "wml"], dropbox: ["Dropbox", "wml"], proton: ["Proton Drive", "wm"],
    idrive: ["IDrive", "wm"], box: ["Box", "wm"], mega: ["MEGA", "wml"], pcloud: ["pCloud", "wml"], nextcloud: ["Nextcloud", "wml"] };
  const SIZE = { windows: [5744891255, 10900000000, 16644891255], mac: [3e9, 3e9, 4.8e9], linux: [7e9, 7e9, 11.2e9] }[OS_ID];
  const S = {
    app: "murmur-app", voice: "", voices: [], problem: "", mp3: true,
    system: { id: OS_ID, name: { windows: "Windows", mac: "macOS", linux: "Linux" }[OS_ID] },
    engine: { state: "novoice", message: "", installed: false, nvidia: OS_ID !== "mac", where: {}, device: "auto",
              install: { phase: "", fraction: 0, error: "", folder: "", size: SIZE[0], unpacked: SIZE[1], have: 0, free: 120e9, need: SIZE[2], system: OS_ID } },
    clean: { phase: "", error: "", done: "" },
    settings: { format: "mp3", keep: false, say_as: {} },
    library: { path: "", drive: false, drive_path: "", pc_path: "", cloud: "", cloud_name: "",
               clouds: Object.entries(APPS).map(([id, [name, on]]) => ({ id, name, found: false, app: on.includes(OS_ID[0]), colab: id === "drive" })) },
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
    bar.innerHTML = `<span>A preview of Murmur. Nothing here records, trains or speaks.</span><span class="get">Get it for ${[["windows", "Windows"], ["mac", "macOS"], ["linux", "Linux"]].map(([id, name]) =>
      `<a href="https://github.com/iamthoufic/murmur#install-on-${id}" target="_blank" rel="noopener"${id === OS_ID ? ' class="mine" title="Your system"' : ""}>${brand(id, 15)}${name}</a>`).join("")}</span>`;
    document.body.prepend(bar);
    const tag = document.createElement("a");
    tag.className = "preview-tag"; tag.textContent = "Preview"; tag.title = "A preview of Murmur. Nothing here records, trains or speaks.";
    tag.href = "https://github.com/iamthoufic/murmur"; tag.target = "_blank"; tag.rel = "noopener";
    const logo = document.querySelector(".brand"), row = document.createElement("div");      // keep the header's three columns intact
    row.className = "brand-row"; logo.before(row); row.append(logo, tag);
  });
})();
