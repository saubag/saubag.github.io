/* Shared core: settings, data loading, compare, routing. Change with care; both workstreams depend on it. */
/* ------------------------------------------------------------------
   SETTINGS - edit these
------------------------------------------------------------------- */
const SITE_NAME = "saubag";
// Order the categories appear in the filter (must match the scraper's names)
const CATEGORY_ORDER = ["Kurta sets", "Fabrics & unstitched suits", "Co-ord sets", "Kurtas", "Dresses", "Tops & shirts", "Pants", "Skirts",
  "Lehengas", "Sarees", "Jackets & overlays", "Dupattas", "Footwear", "Jewellery", "Bags", "Nightwear & loungewear", "Accessories", "Other"];
const PAGE_SIZE = 48;
// When you get affiliate links, wrap product URLs here, e.g.
// return "https://your-network.example/track?url=" + encodeURIComponent(url);
function outLink(url, product) { return url; }

const COLOUR_HEX = {
  Black: "#1B1B1F", White: "#FFFFFF", Beige: "#E8D9BC", Brown: "#7B4A2D", Red: "#C62828",
  Maroon: "#7A1F2B", Pink: "#E58FAE", Orange: "#F08A3C", Yellow: "#E8B931", Green: "#2E7D4F",
  Blue: "#2F4A9E", Purple: "#6B3FA0", Grey: "#9096A3", Gold: "#C9A23F",
  Multicolour: "conic-gradient(#E58FAE, #E8B931, #2E7D4F, #2F4A9E, #6B3FA0, #E58FAE)", Other: "#EEF0F6"
};
/* ------------------------------------------------------------------ */
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const BLANK_IMG = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";  // shown until a photo's address arrives
const safeUrl = u => /^https?:\/\//i.test(u || "") ? u : String(u || "").startsWith("wait:") ? BLANK_IMG : "#";
const rs = n => "₹" + Math.round(n).toLocaleString("en-IN");
const split = s => (s || "").split("|").map(x => x.trim()).filter(Boolean);

let ALL = [];
let NOW = null, PARTIAL = true;   // NOW = site totals (d/now.json); PARTIAL = only the first 1,500 styles are here, so don't show counts
// Luxe (25 Dec): designer list loaded only when #/luxe opens; ALL/BY_I point at whichever list is on screen
let MAIN = [], LUXE = null, LUXE_LOADING = null, LUXE_FAILED = false, LUXE_META = null, MODE = "main";
const st = { cats: new Set(), brands: new Set(), price: "all", disc: 0, sizes: new Set(), colours: new Set(), stock: true, q: "", sort: "rel", shown: PAGE_SIZE, bq: "", allBrands: false, attr: {} };
let META = { labels: {}, order: {}, groupsFor: {} };  // Indian-wear detail groups, from products.json
// Shopify images can be resized by the CDN: ask for ~500px instead of full size
function imgUrl(u) {
  if (!u) return "";
  if (u.startsWith("//")) u = "https:" + u;
  if (/\/cdn\/shop\/|cdn\.shopify\.com/.test(u) && !/[?&]width=/.test(u)) u += (u.includes("?") ? "&" : "?") + "width=500";
  return u;
}

// [3, 7] -> { work: ["Chikankari"], fabric: ["Cotton"] }
function attrGroups(ai, AT) {
  const A = {};
  for (const k of ai || []) { const [g, v] = AT[k] || []; if (g) (A[g] || (A[g] = [])).push(v); }
  return A;
}

/* ---- search words: same rules as words() in split_data.py ----
   A search word matches whole words, or the start of a word from 4 letters ("chikan" finds chikankari); "men" never finds "women". */
const words = s => String(s).toLowerCase().replace(/['’]/g, "").replace(/\bco[\s-]?ord/g, "coord").replace(/\bt[\s-]shirt/g, "tshirt").match(/[\p{L}\p{N}]+/gu) || [];
const FILLER = new Set(["a", "an", "the", "for", "with", "and", "in", "of", "on", "by", "to"]);
const SPELLINGS = [["saree", "sari"], ["lehenga", "lehnga", "lehanga", "lahenga", "lengha"], ["kanjeevaram", "kanjivaram", "kanchipuram"], ["jewellery", "jewelry"],
  ["ikat", "ikkat"], ["leheriya", "lehariya", "leheria"]];
function searchWords(q) { const ws = words(q), keep = ws.filter(w => !FILLER.has(w)); return [...new Set(keep.length ? keep : ws)]; }
function wordForms(w) {   // "kurtis" -> kurti; "sari" -> sari, saree
  const base = w.length > 4 && /(ss|sh|ch|x)es$/.test(w) ? w.slice(0, -2) : w.length > 3 && /[^s]s$/.test(w) ? w.slice(0, -1) : w;
  return [...new Set([base, ...(SPELLINGS.find(g => g.includes(base)) || [])])];
}
// short words and plurals must match exactly ("pins" is not pink, "boots" is not boota), unless no product has that word (someone is still typing)
const wantsExact = w => w.length <= 3 || wordForms(w)[0] !== w;
const wordTest = (forms, exact) => t => forms.some(f => exact ? t === f || t === f + "s" || t === f + "es" : t.startsWith(f));

function finish(p, i) {
  p.i = i;
  p.colours = [...new Set([p.colour, ...(p.vers || []).filter(v => v.inStock || !p.inStock).map(v => v.colour)])];  // colours you can buy
  p.disc = p.mrp > p.price ? Math.round((p.mrp - p.price) / p.mrp * 100) : 0;
  p.q = " " + words([p.title, p.source, p.colour, p.category, ...Object.values(p.A || {}).flat()].join(" ")).join(" ");
  return p;
}

function parseCompact(d) {
  if (d.attr_labels) META = { labels: d.attr_labels, order: d.attr_order || {}, groupsFor: d.groups_for || {} };
  const AT = (d.attrs || []).map(a => { const k = a.indexOf(":"); return [a.slice(0, k), a.slice(k + 1)]; });
  return d.p.map(([si, ci, title, url, price, mrp, co, mask, stock, image, ai, vs], i) => {
    const src = d.sources[si];
    const sizes = [];
    for (let k = 0; k < d.sizes.length; k++) if (mask & (1 << k)) sizes.push(d.sizes[k]);
    return finish({ source: src.n, category: d.cats[ci], title, url: url.startsWith("http") ? url : src.b + url,
      price, mrp: mrp || price, colour: d.colours[co] || "Other", sizes, inStock: stock === 1, image: imgUrl(image),
      A: attrGroups(ai, AT),
      vers: (vs || []).map(([vc, vu, vi, vst]) => ({ colour: d.colours[vc] || "Other", url: vu.startsWith("http") ? vu : src.b + vu, image: imgUrl(vi), inStock: vst === 1 })) }, i);
  });
}

/* ---------------- small data files (workstream E, 25 Dec; made by split_data.py) ----------------
   The phone loads one compact list of every in-stock style (price, brand, category, colours, sizes, details), so filters,
   counts and sorting cover the whole site. Names, links and photos arrive in batches of 100, only for styles on screen.
   A Style looks like the plain product object the rest of the code expects. Reading .title/.url/.image/.vers of one that
   hasn't arrived gives a blank and notes it in NEED; hydrate() then fetches those and redraws.
   So: never read those four fields in a loop over ALL. Use findUrl() to find a style by link. */
const BLOCK = 100, NEED = new Set(), BY_URL = new Map();
let DV = "", IDX = null, OUT = null, OUT_LOADING = null, HITS = {};
class Style {
  constructor(X, k) { this.X = X; this.k = k; }
  get i() { return this.X.base + this.k; }
  get source() { return this.X.d.sources[this.X.d.s[this.k]].n; }
  get price() { return this.X.d.p[this.k]; }
  get mrp() { return this.X.d.m[this.k] || this.price; }
  get disc() { const m = this.X.d.m[this.k], p = this.price; return m > p ? Math.round((m - p) / m * 100) : 0; }
  get category() { return this.X.d.cats[this.X.d.combos[this.X.d.a[this.k]][0]]; }
  get A() { return this.X.groups(this.X.d.a[this.k]); }
  get colours() { return this.X.colours(this.X.d.c[this.k]); }
  get colour() { return this.colours[0]; }
  get sizes() { return this.X.sizes(this.X.d.z[this.k]); }
  get inStock() { return this.X.side === "i"; }
  get D() { const d = this.X.det.get(this.k); if (!d) NEED.add(this); return d; }
  get title() { const d = this.D; return d ? d.title : ""; }
  get url() { const d = this.D; return d ? d.url : ""; }
  get image() { const d = this.D; return d ? d.image : "wait:" + this.i; }
  get vers() { const d = this.D; return d ? d.vers : []; }
}
function makeList(d, side, base) {
  const X = { d, side, base, det: new Map(), at: new Int32Array(d.s.length), blocks: {} };
  const AT = d.attrs.map(a => { const k = a.indexOf(":"); return [a.slice(0, k), a.slice(k + 1)]; });
  const g = [], c = [], z = new Map(), same = new Map(), used = {};
  const share = a => { const k = a.join("|"); if (!same.has(k)) same.set(k, a); return same.get(k); };
  X.groups = n => { if (!g[n]) { g[n] = attrGroups(d.combos[n].slice(1), AT); for (const k in g[n]) g[n][k] = share(g[n][k]); } return g[n]; };
  X.colours = n => c[n] || (c[n] = [...new Set(d.cols[n].map(k => d.colours[k] || "Other"))]);
  X.sizes = m => { if (!z.has(m)) z.set(m, d.sizes.filter((_, k) => m & (1 << k))); return z.get(m); };
  // place of each style inside its category = which batch its name and photo are in
  d.a.forEach((a, k) => { const cat = d.combos[a][0]; X.at[k] = used[cat] = (used[cat] ?? -1) + 1; });
  X.list = d.s.map((_, k) => new Style(X, k));
  return X;
}
const getJson = (u, opts) => fetch(u, opts).then(r => r.ok ? r.json() : null).catch(() => null);
let RELOADING = null;
async function part(name) {   // one small file; if the site was refreshed meanwhile, switch to the new list
  const v = DV, d = await getJson(`d/${v}/${name}`);
  if (d || !navigator.onLine) return d;
  const now = await getJson("d/now.json", { cache: "no-cache" });
  if (now && now.v !== v && !RELOADING) RELOADING = loadIndex(now).finally(() => { RELOADING = null; });
  return null;
}
function loadDetails(styles) {
  const jobs = new Map();
  for (const p of styles) {
    const X = p.X, cat = X.d.combos[X.d.a[p.k]][0], name = `${cat}-${Math.floor(X.at[p.k] / BLOCK)}`, key = X.side + name;
    if (!jobs.has(key)) jobs.set(key, { X, name, ps: [] });
    jobs.get(key).ps.push(p);
    if (jobs.size >= 150) break;
  }
  return Promise.all([...jobs.values()].map(async ({ X, name, ps }) => {
    const rows = await (X.blocks[name] || (X.blocks[name] = part(`${X.side}/${name}.json`)));
    if (!rows) { delete X.blocks[name]; return; }
    for (const p of ps) {
      if (X.det.has(p.k)) continue;
      const [title, url, image, vs] = rows[X.at[p.k] % BLOCK], b = X.d.sources[X.d.s[p.k]].b, full = u => u.startsWith("http") ? u : b + u;
      X.det.set(p.k, { title, url: full(url), image: imgUrl(image),
        vers: (vs || []).map(([vc, vu, vi, vst]) => ({ colour: X.d.colours[vc] || "Other", url: full(vu), image: imgUrl(vi), inStock: vst === 1 })) });
      BY_URL.set(full(url), p);
    }
  }));
}
// Fetch what the last drawing was missing, then draw again
function hydrate(redraw, tries = 6) {
  if (!NEED.size || !tries) { NEED.clear(); return; }
  const want = [...NEED]; NEED.clear();
  loadDetails(want).then(() => { if (want.some(p => p.X.det.has(p.k))) redraw(tries - 1); });
}
function drawHome(tries = 6) { NEED.clear(); renderHome(); hydrate(t => { if (VIEW === "home") drawHome(t); }, tries); }
const findUrl = url => IDX && MODE === "main" ? BY_URL.get(url) : ALL.find(p => p.url === url);
let CRC = null;
function crc32(s) {
  CRC = CRC || Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xEDB88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
  let c = -1; for (const b of new TextEncoder().encode(s)) c = CRC[(c ^ b) & 255] ^ (c >>> 8);
  return (c ^ -1) >>> 0;
}
async function lookUp(url) {   // saved Compare pick -> today's style
  if (BY_URL.has(url)) return BY_URL.get(url);
  const h = crc32(url), t = await part(`u/${(h & 255).toString(16).padStart(2, "0")}.json`), i = t ? t[h] : undefined;
  if (i === undefined) return null;
  if (i >= IDX.list.length) await loadOut();
  const p = MAIN[i]; if (!p) return null;
  await loadDetails([p]);
  return p.X.det.has(p.k) && p.url === url ? p : null;
}
function loadOut() {   // out-of-stock styles: only when "in stock only" is unticked or a saved pick sold out
  return OUT_LOADING || (OUT_LOADING = part("out.json").then(d => {
    if (!d) { OUT_LOADING = null; return; }
    OUT = makeList(d, "o", IDX.list.length);
    MAIN = IDX.list.concat(OUT.list);
    if (MODE === "main") { ALL = MAIN; BY_I = MAIN; }
  }));
}
async function wordHits(side, forms, test, base, hit) {   // styles with a matching word in their name (word files made by split_data.py)
  const files = new Set(forms.map(f => f.length < 2 ? "all" : /^[a-z0-9]{2}/.test(f) ? f.slice(0, 2) : "_"));
  const parts = await Promise.all([...files].map(f => part(`w${side}/${f}.json`)));
  for (const t of parts) for (const k in t || {}) if (test(k)) { let n = base; for (const x of t[k]) hit.add(n += x); }
}
async function loadWord(w) {
  const forms = wordForms(w);
  for (const exact of wantsExact(w) ? [true, false] : [false]) {
    const test = wordTest(forms, exact), hit = new Set();
    await Promise.all([wordHits("i", forms, test, 0, hit), OUT && wordHits("o", forms, test, IDX.list.length, hit)]);
    const h = s => words(s).some(test), fields = d => ({ s: d.sources.map(s => h(s.n)), c: d.cats.map(h), l: d.colours.map(h), a: d.attrs.map(x => h(x.slice(x.indexOf(":") + 1))) });
    const f = fields(IDX.d), g = OUT ? fields(OUT.d) : f;   // each list has its own numbering
    if (exact && !hit.size && ![f.s, f.c, f.l, f.a].some(l => l.includes(true))) continue;
    return p => { if (hit.has(p.i)) return true; const X = p.X, d = X.d, F = X === IDX ? f : g, m = d.combos[d.a[p.k]];
      if (F.s[d.s[p.k]] || F.c[m[0]] || F.l[d.cols[d.c[p.k]][0]]) return true;
      for (let k = 1; k < m.length; k++) if (F.a[m[k]]) return true;
      return false; };
  }
}
// false = still loading what this search/filter needs; `again` runs once it's here
function dataReady(again) {
  if (!IDX || MODE !== "main") return true;
  if (!st.stock && !OUT) { loadOut().then(() => { if (OUT) { HITS = {}; again(); } }); return false; }
  const missing = searchWords(st.q).filter(w => !HITS[w]);
  if (!missing.length) return true;
  const q = st.q;
  Promise.all(missing.map(async w => { const f = await loadWord(w); HITS[w] = f; })).then(() => { if (st.q === q) again(); });
  return false;
}
function textMatch() {   // test for the words in the search box
  const ws = searchWords(st.q);
  if (!ws.length) return null;
  if (IDX && MODE === "main") { const fs = ws.map(w => HITS[w]).filter(Boolean); return p => fs.every(f => f(p)); }
  const fs = ws.map(w => {
    const forms = wordForms(w), at = e => p => forms.some(f => (e ? [" " + f + " ", " " + f + "s ", " " + f + "es "] : [" " + f]).some(x => (p.q + " ").includes(x)));
    return wantsExact(w) && ALL.some(at(true)) ? at(true) : at(false);
  });
  return p => fs.every(f => f(p));
}
let START = null;
async function loadIndex(now) {
  const d = await getJson(`d/${now.v}/in.json`);
  if (!d) return false;
  DV = now.v; OUT = null; OUT_LOADING = null; HITS = {}; BY_URL.clear(); NEED.clear();
  const meta = { labels: d.attr_labels || {}, order: d.attr_order || {}, groupsFor: d.groups_for || {} };
  if (MODE === "main") META = meta; else MAIN_META = meta;
  IDX = makeList(d, "i", 0);
  NOW = now; PARTIAL = false;
  START(IDX.list);
  showUpdated(now.updated);
  return true;
}

function showUpdated(u) {
  if (u) $("updated").textContent = "Last updated " + new Date(u).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) + ". ";
}

async function load() {
  $("filters").innerHTML = FILTERS_HTML;
  $("logo").textContent = SITE_NAME;
  const opts = { cache: "no-cache" };  // reuse the browser's copy unless the file changed
  const nowP = getJson("d/now.json", opts);
  try {
    const bd = await fetch("brands.json", opts).then(r => r.ok ? r.json() : null);
    if (bd) { BRANDS = bd.brands; BRAND_BY = Object.fromEntries(BRANDS.map(b => [b.slug, b]));
      BRAND_OLD = Object.fromEntries(BRANDS.filter(b => b.old).map(b => [b.n, new Date(b.old).toLocaleDateString("en-IN", { day: "numeric", month: "short" })])); }
  } catch (e) {}
  NOW = await nowP;
  let started = false;
  const start = list => {
    MAIN = list;
    if (MODE === "main") { ALL = list; BY_I = list; }
    if (!started) {
      started = true;
      bind(); cmpBind(); simBind();
      window.addEventListener("hashchange", route);
      route();
    } else if (MODE === "luxe") {}
    else if (VIEW === "home") drawHome();
    else if (VIEW === "shop") render();
    cmpRestore();
    drawHeader();
  };
  START = start;
  try {
    // 1) small first part: shows products straight away
    const first = await fetch("products-first.json", opts).then(r => r.ok ? r.json() : null).catch(() => null);
    if (first && first.p.length) {
      PARTIAL = first.total > first.p.length;
      start(parseCompact(first));
      showUpdated(first.updated);
      $("loading").hidden = !PARTIAL;
    }
    // 2) everything
    const now = NOW;
    if (now && await loadIndex(now)) { $("loading").hidden = true; return; }
    const d = now ? null : await getJson("products.json", opts);   // local docs/ without the small files
    if (d) { PARTIAL = false; start(parseCompact(d)); showUpdated(d.updated); }
    else if (!started) throw new Error("no product file");
  } catch (e) {
    if (!started) { $("title").textContent = "Couldn't load products"; $("sub").textContent = "The product file is missing or unreadable."; }
  }
  $("loading").hidden = true;
}

/* ---------------- Luxe: separate product list ---------------- */
function resetFilters() {   // the only one: clears every filter, doesn't redraw
  st.cats.clear(); st.brands.clear(); st.sizes.clear(); st.colours.clear(); st.attr = {}; st.price = "all"; st.disc = 0;
  st.q = ""; $("q").value = ""; st.bq = ""; $("bq").value = ""; st.shown = PAGE_SIZE;
}
let LUXE_DONE = false, MAIN_META = null;   // each list has its own filter labels
function setMode(m) {
  if (m === MODE) return;
  MODE = m;
  if (m === "main") MAIN_META && (META = MAIN_META); else { MAIN_META = META; if (LUXE_META) META = LUXE_META; }
  const list = m === "luxe" ? (LUXE || []) : MAIN;
  ALL = list; BY_I = list;
  resetFilters();
  cmpRestore();
  if (m === "luxe") loadLuxe();
}
const luxeHead = () => { if (typeof renderLuxeHead === "function") renderLuxeHead(); };   // only the preview's layout.js has one
function loadLuxe() {
  if (LUXE_LOADING) return LUXE_LOADING;
  const opts = { cache: "no-cache" };
  const use = d => { if (!d || !d.p) return; const meta = META; LUXE = parseCompact(d); LUXE_META = META; if (MODE !== "luxe") META = meta; if (MODE === "luxe") { ALL = LUXE; BY_I = LUXE; cmpRestore(); if (VIEW === "shop") { render(); luxeHead(); document.title = `Luxe | ${SITE_NAME}`; } } };
  LUXE_LOADING = (async () => {
    const full = fetch("luxe.json", opts).then(r => r.ok ? r.json() : null).catch(() => null);
    use(await fetch("luxe-first.json", opts).then(r => r.ok ? r.json() : null).catch(() => null));
    const all = await full;
    LUXE_DONE = true;
    use(all);
    if (!LUXE) { LUXE_LOADING = null; if (MODE === "luxe" && VIEW === "shop") { LUXE_FAILED = true; render(); LUXE_FAILED = false; } }
  })();
  return LUXE_LOADING;
}

/* ---------------- compare (up to 4 styles) ---------------- */
const CMP_MAX = 4, CMP_KEY = "saubag-compare";
let CMP = new Map();  // url -> product
const cmpSnap = p => p.snap ? p : { snap: 1, lx: MODE === "luxe" ? 1 : 0, url: p.url, source: p.source, category: p.category, title: p.title, price: p.price, mrp: p.mrp,
  disc: p.disc, colours: p.colours, sizes: p.sizes, inStock: p.inStock, image: p.image, A: { shoe: p.A.shoe, waist: p.A.waist } };
// Saved with their details, so picks from Shop and Luxe can sit side by side; refreshed from today's list whenever theirs is open
function cmpSave() { try { localStorage.setItem(CMP_KEY, JSON.stringify([...CMP.values()].map(cmpSnap))); } catch (e) {} }
async function cmpRestore() {
  let saved = [];
  try { saved = JSON.parse(localStorage.getItem(CMP_KEY) || "[]"); } catch (e) {}
  saved = saved.map(x => typeof x === "string" ? { url: x, old: 1 } : x).slice(0, CMP_MAX);   // before 25 Dec only links were saved
  const mode = MODE, luxe = mode === "luxe", full = luxe ? !!LUXE && LUXE_DONE : !PARTIAL, next = new Map();
  for (const s of saved) {
    let p = null;
    if (s.old || !!s.lx === luxe) {
      p = IDX && !luxe ? await lookUp(s.url) : ALL.find(x => x.url === s.url);
      if (!p && !s.old && !full) p = s;   // its list is still loading
    } else p = s;
    if (p) next.set(s.url, p);
  }
  if (mode !== MODE) return;
  for (const [u, p] of CMP) if (!saved.some(s => s.url === u) && next.size < CMP_MAX) next.set(u, p);   // added meanwhile
  CMP = next;
  cmpBar();
}
function cmpToggle(url) {
  if (CMP.has(url)) CMP.delete(url);
  else {
    if (CMP.size >= CMP_MAX) { cmpBar(`Up to ${CMP_MAX} styles. Remove one first.`); clearTimeout(cmpBar.t); cmpBar.t = setTimeout(() => cmpBar(), 3000); return; }
    const p = url && findUrl(url); if (p) CMP.set(url, cmpSnap(p));
  }
  cmpSave(); cmpBar();
  document.querySelectorAll(`.cmpbtn[data-cmp="${CSS.escape(url)}"]`).forEach(b => {
    const on = CMP.has(url), t = CMP.get(url)?.title || "";
    b.setAttribute("aria-pressed", on); b.innerHTML = (on ? ICON_TICK : ICON_PLUS) + `<span>${on ? "Added" : "Compare"}</span>`;
  });
  if ($("cmp").open) cmpRender();
}
function cmpBar(msg) {
  const n = CMP.size;
  $("cmpbar").hidden = n === 0;
  const thumbs = [...CMP.values()].map(p => p.image ? `<img src="${esc(p.image)}" alt="" onerror="this.style.visibility='hidden'">` : '<span class="empty-slot"></span>');
  while (thumbs.length < CMP_MAX) thumbs.push('<span class="empty-slot" aria-hidden="true"></span>');
  $("cmpthumbs").innerHTML = thumbs.join("");
  $("cmpmsg").textContent = msg || (n < 2 ? "Add one more style to compare" : `${n} styles selected`);
  $("cmpgo").disabled = n < 2;
  $("cmpgo").textContent = n >= 2 ? `Compare ${n}` : "Compare";
}
function cmpRender() {
  const ps = [...CMP.values()];
  if (ps.length < 2) { $("cmp").close(); return; }
  const low = Math.min(...ps.map(p => p.price));
  const cell = (fn) => ps.map(p => `<td>${fn(p)}</td>`).join("");
  const rows = [
    ["", p => p.image ? `<img src="${esc(p.image)}" alt="${esc(p.title)}" onerror="this.style.visibility='hidden'">` : ""],
    ["Brand", p => `<span class="src">${esc(p.source)}</span>`],
    ["Style", p => `<div class="cname">${esc(p.title)}</div>`],
    ["Price", p => `<div class="cprice">${rs(p.price)}</div>${p.price === low ? '<span class="best">Lowest price</span>' : ""}`],
    ["MRP", p => p.disc > 0 ? `<s>${rs(p.mrp)}</s>` : rs(p.mrp)],
    ["Discount", p => p.disc > 0 ? `${p.disc}% off` : "—"],
    ["Category", p => esc(p.category)],
    ["Colour", p => p.colours.map(c => `<span style="display:inline-flex;align-items:center;gap:6px;margin-right:10px"><span class="dot" style="background:${COLOUR_HEX[c] || COLOUR_HEX.Other}"></span>${esc(c)}</span>`).join("")],
    ["Sizes", p => esc([...p.sizes, ...(p.A.shoe || []), ...(p.A.waist || []).map(w => w + '"')].join(", ")) || "See brand's site"],
    ["Stock", p => p.inStock ? "In stock" : "Out of stock"],
    ["", p => `<a class="go" href="${esc(safeUrl(outLink(p.url, p)))}" target="_blank" rel="noopener sponsored">View on ${esc(p.source)}</a>
      <button type="button" class="linkbtn rm" data-cmp="${esc(p.url)}">Remove</button>`]
  ];
  $("cmptable").innerHTML = `<table class="ctable"><tbody>${rows.map(([h, fn]) => `<tr><th scope="row">${h}</th>${cell(fn)}</tr>`).join("")}</tbody></table>`;
}
function cmpBind() {
  for (const id of ["cards", "hnew"]) $(id).addEventListener("click", e => { const b = e.target.closest(".cmpbtn"); if (b) cmpToggle(b.dataset.cmp); });
  $("cmptable").addEventListener("click", e => { const b = e.target.closest(".rm"); if (b) cmpToggle(b.dataset.cmp); });
  $("cmpclear").addEventListener("click", () => { const urls = [...CMP.keys()]; urls.forEach(u => cmpToggle(u)); });
  $("cmpgo").addEventListener("click", () => { cmpRender(); $("cmp").showModal(); });
  $("cmpclose").addEventListener("click", () => $("cmp").close());
  $("cmp").addEventListener("click", e => { if (e.target === $("cmp")) $("cmp").close(); });
}

// #/  #/shop?cat=..&a=work:Chikankari&price=..&brand=..&q=..  #/brands  #/brand/<slug>
let VIEW = "";
function route() {
  const h = location.hash.replace(/^#\/?/, "");
  const [path, qs] = h.split("?");
  const params = new URLSearchParams(qs || "");
  let view = "home", brand = null;
  if (path.startsWith("brand/")) { try { brand = BRAND_BY[decodeURIComponent(path.slice(6))] || null; } catch (e) {} }
  const luxe = path === "luxe" || !!(brand && brand.lx);  // designer labels live only in the Luxe list
  setMode(luxe ? "luxe" : "main");
  if (path === "shop" || luxe) view = "shop";
  else if (path === "brands") view = "brands";
  else if (path.startsWith("brand/")) view = brand ? "shop" : "brands";   // unknown brand: show them all
  else if (new URLSearchParams(location.search).get("category")) { view = "shop"; params.set("cat", new URLSearchParams(location.search).get("category")); }
  VIEW = view;
  filterPanel(false);
  ["home", "brands", "shop"].forEach(v => $("view-" + v).hidden = v !== view);
  const cur = luxe ? "luxe" : brand ? "brands" : view;
  $("luxehead").hidden = !luxe;
  $("view-shop").classList.toggle("luxe-on", luxe);
  document.querySelectorAll("nav.top a").forEach(a => a.dataset.nav === cur ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  if (view === "shop") {
    resetFilters();   // a new page starts clean: filters from the last one don't carry over
    for (const c of params.getAll("cat")) st.cats.add(c === "Fabrics" || c === "Unstitched suits" ? "Fabrics & unstitched suits" : c);  // merged 25 Dec
    for (const b of params.getAll("brand")) st.brands.add(b);
    if (brand) st.brands.add(brand.n);
    for (const a of params.getAll("a")) { const k = a.indexOf(":"); if (k > 0) (st.attr[a.slice(0, k)] || (st.attr[a.slice(0, k)] = new Set())).add(a.slice(k + 1)); }
    for (const c of params.getAll("colour")) if (COLOUR_HEX[c]) st.colours.add(c);
    const pr = params.get("price"), under = /^u(\d{3,6})$/.exec(pr || "");   // price=u5000 from a Google page: add "Under ₹5,000" to the list
    if (under && !PRICE_BUCKETS.some(b => b.k === pr)) PRICE_BUCKETS.push({ k: pr, label: `Under ${rs(+under[1])}`, test: p => p.price < +under[1] });
    if (PRICE_BUCKETS.some(b => b.k === pr)) st.price = pr;
    if (params.get("q")) { st.q = params.get("q"); $("q").value = st.q; }
    renderBrandHead(brand);
    render();
    if (luxe) { document.title = `Luxe | ${SITE_NAME}`; luxeHead(); }
  } else if (view === "home") { drawHome(); document.title = `${SITE_NAME} | India's ethnic-wear brands, in one place`; }
  else { renderBrandsPage(); document.title = `Brands | ${SITE_NAME}`; }
  if (route.last !== location.hash) window.scrollTo(0, 0);
  route.last = location.hash;
}


load();