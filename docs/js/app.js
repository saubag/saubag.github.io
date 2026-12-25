/* App layer (workstream E): turns on installing, adds the footer "Get the app" link, shows when offline.
   Hooked into every page by golive.py. The app is this same website, so nothing else is app-specific. */
(function () {
  const root = new URL("../", document.currentScript.src).href;
  if ("serviceWorker" in navigator) window.addEventListener("load", () => navigator.serviceWorker.register(root + "sw.js").catch(() => {}));

  const inApp = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true || document.referrer.startsWith("android-app://");
  const iPhone = /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Mac/.test(navigator.platform) && navigator.maxTouchPoints > 1);
  let ask = null;   // Android/desktop Chrome's own install prompt

  function ready(fn) { if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", fn); else fn(); }
  function addLink() {
    const box = document.querySelector("footer .wrap");
    if (inApp || !box || document.getElementById("getapp")) return;
    const p = document.createElement("p");
    p.className = "getapp"; p.id = "getapp";
    p.innerHTML = '<button type="button">Get the app</button><span role="status"></span>';
    p.firstChild.addEventListener("click", async () => {
      if (ask) { const a = ask; ask = null; a.prompt(); const c = await a.userChoice; if (c.outcome === "accepted") p.remove(); else p.hidden = true; }
      else p.lastChild.textContent = "In Safari, tap Share, then Add to Home Screen.";
    });
    box.appendChild(p);
  }
  window.addEventListener("beforeinstallprompt", e => { ask = e; ready(() => { addLink(); const p = document.getElementById("getapp"); if (p) p.hidden = false; }); });
  window.addEventListener("appinstalled", () => { const p = document.getElementById("getapp"); if (p) p.remove(); });
  if (iPhone) ready(addLink);

  /* Usage counts for Google Analytics. Only runs when golive.py has added the GA tag (site_config.json > analytics). */
  const track = (name, data) => { if (typeof gtag === "function") gtag("event", name, data || {}); };
  if (inApp) track("app_open");
  window.addEventListener("appinstalled", () => track("app_installed"));
  function seen() {   // which category, brand or craft page was opened
    const [path, qs] = location.hash.replace(/^#\/?/, "").split("?"), q = new URLSearchParams(qs || "");
    const list = path.startsWith("brand/") ? "Brand: " + decodeURIComponent(path.slice(6)) : [...q.getAll("cat"), ...q.getAll("a")].join(" + ") || path;
    if (list) track("view_item_list", { item_list_name: list.slice(0, 100) });
  }
  seen(); window.addEventListener("hashchange", seen);
  let typing, last = "";
  document.addEventListener("input", e => {
    if (e.target.id !== "q") return;
    clearTimeout(typing);
    typing = setTimeout(() => {   // count the finished word, not every letter; skip anything that looks like an email or phone number
      const t = e.target.value.trim().toLowerCase();
      if (t.length > 1 && t !== last && !/@|\d{6,}/.test(t)) { last = t; track("search", { search_term: t.slice(0, 100) }); }
    }, 1500);
  });
  document.addEventListener("change", e => {
    if (e.target.name && e.target.closest("#filters")) track("filter_" + e.target.name.replace(/^a-/, "").replace(/\W/g, "_").slice(0, 30));
    else if (e.target.id === "sort") track("sort_used");
  }, true);   // before filters.js redraws the list and removes the ticked box
  document.addEventListener("click", e => {
    if (e.target.closest("#cmpgo")) track("compare_open");
    const a = e.target.closest(".card a[target=_blank], .gl-card a, #cmptable a.go");   // going to a brand's site
    if (!a) return;
    const box = a.closest(".card, .gl-card"), text = q => box && box.querySelector(q) ? box.querySelector(q).textContent.trim() : "";
    const key = box ? box.querySelector(".cmpbtn") : a.parentElement.querySelector("[data-cmp]");
    const p = key && typeof ALL !== "undefined" ? ALL.find(x => x.url === key.dataset.cmp) : null;
    track("select_item", { items: [p ? { item_name: p.title.slice(0, 100), item_brand: p.source, item_category: p.category, price: p.price }
      : { item_name: text("h3, .gl-t").slice(0, 100), item_brand: text(".src, .gl-src") }] });
  });

  function net() {
    let bar = document.getElementById("offline");
    if (navigator.onLine) { if (bar) bar.remove(); return; }
    if (bar) return;
    bar = document.createElement("div");
    bar.id = "offline"; bar.setAttribute("role", "status");
    bar.textContent = "You're offline. Showing saved styles; prices may have changed.";
    document.body.prepend(bar);
  }
  ready(net);
  window.addEventListener("online", net); window.addEventListener("offline", net);
})();
