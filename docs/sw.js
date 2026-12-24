/* App layer (workstream E): lets saubag install as an app and open without a connection.
   Network first for everything, so each website deploy reaches the app on its next open;
   the saved copy is used only when there is no connection.
   products.json (all products, very large) is never saved here: offline shows products-first.json. */
const CACHE = "saubag-app-1";
const SHELL = ["./", "css/site.css", "css/filters.css", "css/golive.css", "js/filters.js", "js/layout.js", "js/core.js",
  "js/site-config.js", "js/golive.js", "js/app.js", "products-first.json", "brands.json", "crafts.json", "icons/icon-192.png"];
const ROOT = new URL("./", self.location).pathname;

self.addEventListener("install", e => {
  // one missing file must not stop the install
  e.waitUntil(caches.open(CACHE).then(c => Promise.allSettled(SHELL.map(u => c.add(u)))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith("saubag-app-") && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

async function networkFirst(req, key) {
  const c = await caches.open(CACHE);
  try {
    const r = await fetch(req);
    if (r.ok) c.put(key, r.clone()).catch(() => {});
    return r;
  } catch (err) {
    const hit = await c.match(key);
    if (hit) return hit;
    throw err;
  }
}

self.addEventListener("fetch", e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== "GET") return;
  if (/^fonts\.(googleapis|gstatic)\.com$/.test(url.hostname)) {   // fonts never change: saved copy first
    e.respondWith(caches.match(req).then(hit => hit || fetch(req).then(r => {
      if (r.ok || r.type === "opaque") { const copy = r.clone(); caches.open(CACHE).then(c => c.put(req, copy)).catch(() => {}); }
      return r;
    })));
    return;
  }
  if (url.origin !== location.origin) return;                      // brand photos: straight from the brand
  const path = url.pathname.slice(ROOT.length);
  if (req.mode === "navigate") {
    if (path === "" || path === "index.html") e.respondWith(networkFirst(req, "./"));
    else e.respondWith(fetch(req).catch(() => Response.redirect(ROOT)));  // category/brand pages offline: open home
    return;
  }
  if (SHELL.includes(path)) e.respondWith(networkFirst(req, path));
});
