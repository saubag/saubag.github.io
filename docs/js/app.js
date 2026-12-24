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
