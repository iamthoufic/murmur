// Runs before the first paint: theme, font and icon.
const MARKS = { coral: "Coral", paper: "Paper", ink: "Ink", globe: "Globe" };
{
  const root = document.documentElement.dataset, get = k => { try { return localStorage.getItem(k); } catch { return null; } };
  const t = get("theme"), f = get("font"), m = get("mark");
  root.theme = ["light", "dark"].includes(t) ? t : matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  root.font = ["clean", "soft", "editorial", "mono"].includes(f) ? f : "clean";
  root.mark = MARKS[m] ? m : "coral";
  document.getElementById("favicon").href = `/icons/tab-${root.mark}.png`;
}
