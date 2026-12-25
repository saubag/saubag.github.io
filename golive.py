"""Build the published site (workstream C: going live).

Copies docs/ to _site/ and adds, using only real data from docs/products.json and docs/brands.json:
  - js/site-config.js + golive.js/golive.css hooked into index.html (affiliate links, footer links)
  - canonical / Open Graph / JSON-LD tags and optional analytics in index.html
  - info pages: about, disclosure (always); privacy, takedown (only once contact_email is set)
  - crawlable landing pages: /c/<category>/, /c/<category>/<craft>/, /brand/<brand>/,
    and what people search for: /c/<category>/<colour | fabric | occasion | under-price>/, /occasion/<occasion>/
  - app layer: icons/manifest/app.js on every page, .well-known/assetlinks.json (once android_app is filled in)
  - sitemap.xml, robots.txt, CNAME (only once a domain is set), 404.html

Settings: site_config.json. Nothing under docs/ is changed.
Run after scraper.py:  python golive.py   (then serve _site/ to preview)
"""
import html
import json
import os
import re
import shutil
import sys
from datetime import datetime
from urllib.parse import quote

import split_data
from scraper import slugify

SRC, OUT = "docs", "_site"
PER_PAGE = 60            # products shown on each landing page
MIN_CRAFT = 30           # a category + craft page needs at least this many in-stock styles
MIN_CAT = 20             # a category page needs at least this many in-stock styles
# Pages for real searches ("red lehenga", "cotton kurta set", "saree under 2000"), 25 Dec. A page is built only with enough choice.
MIN_FIND, MIN_FIND_BRANDS = 100, 8
FIND_COLOURS = ["Red", "Pink", "Yellow", "Green", "Blue", "Black", "White", "Purple", "Orange", "Maroon"]
FIND_FABRICS = ["Silk", "Cotton", "Cotton silk", "Linen", "Georgette", "Chiffon", "Organza", "Rayon & viscose", "Velvet", "Muslin"]
FIND_OCCASIONS = {"Wedding & bridal": ("wedding", "{} for weddings"), "Festive": ("festive", "Festive {}"),
                  "Party": ("party-wear", "Party wear {}"), "Office": ("office-wear", "Office wear {}")}
FIND_IN = {   # category: price limits
    "Kurta sets": [1000, 2000, 3000, 5000], "Kurtas": [500, 1000, 2000], "Sarees": [1000, 2000, 5000, 10000],
    "Lehengas": [5000, 10000, 20000, 50000], "Co-ord sets": [1000, 2000, 3000], "Dresses": [1000, 2000, 3000]}
# Occasions people name; matched on the product name only, across all clothing categories
WORN = {"Kurta sets", "Kurtas", "Sarees", "Lehengas", "Co-ord sets", "Dresses", "Tops & shirts", "Fabrics & unstitched suits", "Jackets & overlays", "Skirts"}
FIND_EVENTS = [("haldi", "Haldi outfits", r"\bhaldi\b"), ("mehendi", "Mehendi outfits", r"\bmeh[ea]?ndi\s+(?:wear|ceremony|function|special|night|party|outfit|look)|haldi\W+(?:and\W+)?meh[ea]?ndi"),
               ("sangeet", "Sangeet outfits", r"\bsangeet\b"), ("bridal", "Bridal wear", r"\bbrid(?:al|e)\b"),
               ("navratri", "Navratri outfits", r"\b(?:navratri|garba|dandiya)\b"), ("diwali", "Diwali outfits", r"\bdiwali\b"),
               ("eid", "Eid outfits", r"\beid\b"), ("onam", "Onam outfits", r"\b(?:onam|kasavu)\b")]
e = html.escape


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


CFG = load_json("site_config.json", {})
DOMAIN = (CFG.get("domain") or "").strip().lower().removeprefix("https://").removeprefix("http://").strip("/")
BASE = f"https://{DOMAIN}" if DOMAIN else (CFG.get("github_pages_url") or "").rstrip("/")
EMAIL = (CFG.get("contact_email") or "").strip()
AFF = CFG.get("affiliate") or {}
AFF_ON = bool(AFF.get("url_template") or AFF.get("per_brand"))
ANALYTICS = CFG.get("analytics") or {}
SITE_NAME = "saubag"
ANDROID = CFG.get("android_app") or {}


def app_head(root):
    """Makes the page installable as an app (same tags on every page)."""
    return (f'<link rel="manifest" href="{root}manifest.webmanifest">\n'
            f'<link rel="icon" type="image/png" sizes="192x192" href="{root}icons/icon-192.png">\n'
            f'<link rel="apple-touch-icon" href="{root}icons/apple-touch-icon.png">\n'
            f'<meta name="apple-mobile-web-app-title" content="{SITE_NAME}">\n'
            f'<meta name="theme-color" content="#FFFBFA">\n'
            f'<script defer src="{root}js/app.js"></script>')


def asset_links():
    """Proof for Android that the Play Store app and this site are the same owner (hides the browser bar)."""
    pkg, prints = (ANDROID.get("package") or "").strip(), ANDROID.get("sha256_fingerprints") or []
    if not (pkg and prints):
        return None
    for f in prints:
        if not re.fullmatch(r"([0-9A-F]{2}:){31}[0-9A-F]{2}", f):
            sys.exit(f"android_app fingerprint {f!r} is not a SHA-256 fingerprint (AA:BB:...)")
    return [{"relation": ["delegate_permission/common.handle_all_urls"],
             "target": {"namespace": "android_app", "package_name": pkg, "sha256_cert_fingerprints": prints}}]


def out_link(url, source):
    """Same rule as golive.js, so static pages and the app send people to identical links."""
    if not re.match(r"^https?://", url or "", re.I):
        return url
    tpl = (AFF.get("per_brand") or {}).get(source) or AFF.get("url_template") or ""
    if not tpl:
        return url
    return tpl.replace("{url_enc}", quote(url, safe="")).replace("{url}", url)


def img_url(u):
    if not u:
        return ""
    if u.startswith("//"):
        u = "https:" + u
    if re.search(r"/cdn/shop/|cdn\.shopify\.com", u) and "width=" not in u:
        u += ("&" if "?" in u else "?") + "width=500"
    return u


def rs(n):
    """Indian digit grouping: 125000 -> ₹1,25,000"""
    s = str(int(round(n)))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = head + "," + tail
    return "₹" + s


def analytics_tag():
    p, i = (ANALYTICS.get("provider") or "").lower(), (ANALYTICS.get("id") or "").strip()
    if not (p and i):
        return ""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", i):
        sys.exit(f"analytics id {i!r} has unexpected characters")
    if p == "cloudflare":
        return f"""<script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='{{"token": "{i}"}}'></script>"""
    if p == "ga4":
        return (f'<script async src="https://www.googletagmanager.com/gtag/js?id={i}"></script>'
                f"<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}"
                f"gtag('js',new Date());gtag('config','{i}');</script>")
    if p == "goatcounter":
        return f'<script data-goatcounter="https://{i}.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>'
    sys.exit(f"unknown analytics provider {p!r} (use cloudflare, ga4 or goatcounter)")


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------
def products(fname="products.json", required=True):
    d = load_json(os.path.join(SRC, fname))
    if not d:
        if not required:
            return None, []
        sys.exit("docs/products.json missing: run python scraper.py --renormalise first")
    attrs = d.get("attrs", [])
    rows = []
    for si, ci, title, url, price, mrp, co, mask, stock, image, ai, vs in d["p"]:
        src = d["sources"][si]
        rows.append({
            "source": src["n"], "cat": d["cats"][ci], "title": title,
            "url": url if url.startswith("http") else src["b"] + url,
            "price": price, "mrp": mrp or price, "stock": stock == 1 or any(v[3] for v in vs),
            "image": img_url(image), "attrs": [attrs[k] for k in ai if k < len(attrs)],
            "colour": d["colours"][co],
            # colour -> (link, photo) of that colour's version, in stock ones only
            "colours": {d["colours"][c]: (u if u.startswith("http") else src["b"] + u, img_url(im))
                        for c, u, im, st in [*vs, [co, url, image, stock]] if st == 1},
        })
    return d, rows


# ---------------------------------------------------------------------------
# page shell
# ---------------------------------------------------------------------------
def shell(path, title, desc, body, root, extra_head="", noindex=False):
    canon = f"{BASE}/{path}" if BASE else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
{f'<link rel="canonical" href="{e(canon)}">' if canon else ''}
{'<meta name="robots" content="noindex">' if noindex else ''}
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:type" content="website">
{f'<meta property="og:url" content="{e(canon)}">' if canon else ''}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600;700&family=Manrope:wght@400;500;600;700&display=swap">
<link rel="stylesheet" href="{root}css/site.css">
<link rel="stylesheet" href="{root}css/golive.css">
{app_head(root)}
{extra_head}
{analytics_tag()}
</head>
<body class="golive-page">
<header>
  <div class="wrap bar">
    <a class="logo" href="{root}#/">{SITE_NAME}</a>
    <nav class="top" aria-label="Main">
      <a href="{root}#/">Home</a><a href="{root}#/shop">Shop</a><a href="{root}#/brands">Brands</a>
    </nav>
  </div>
</header>
<main class="wrap gl-main">
{body}
</main>
<footer>
  <div class="wrap">
    <span class="logo">{SITE_NAME}</span><br>
    Prices and stock are refreshed several times a day. Always check the final price on the brand's site.
    <div class="golive-links">
      {f'<p class="golive-disc">Some links are affiliate links: {SITE_NAME} may earn a commission at no extra cost to you. <a href="{root}disclosure.html">How this works</a></p>' if AFF_ON else ''}
      <nav aria-label="About {SITE_NAME}">{"".join(f'<a href="{root}{p["href"]}">{e(p["label"])}</a>' for p in INFO_LINKS)}</nav>
    </div>
  </div>
</footer>
</body>
</html>
"""


def card(p):
    off = round((p["mrp"] - p["price"]) / p["mrp"] * 100) if p["mrp"] > p["price"] else 0
    price = f'<b>{rs(p["price"])}</b>' + (f' <s>{rs(p["mrp"])}</s> <span class="gl-off">{off}% off</span>' if off else "")
    return f"""<li class="gl-card">
  <a href="{e(out_link(p["url"], p["source"]))}" target="_blank" rel="nofollow sponsored noopener">
    <span class="gl-img">{f'<img src="{e(p["image"])}" alt="{e(p["title"])}" loading="lazy" decoding="async">' if p["image"] else ''}</span>
    <span class="gl-src">{e(p["source"])}</span>
    <span class="gl-t">{e(p["title"])}</span>
    <span class="gl-p">{price}</span>
  </a>
</li>"""


def landing(path, h1, intro, items, total, app_href, app_label, root, chips_html="", top_html=""):
    show = items[:PER_PAGE]
    body = f"""<nav class="gl-crumbs" aria-label="Breadcrumb"><a href="{root}#/">Home</a> / <span>{e(h1)}</span></nav>
{top_html}
<h1 class="gl-h1">{e(h1)}</h1>
<p class="gl-intro">{intro}</p>
<p><a class="gl-cta" href="{e(app_href)}">{e(app_label)}</a></p>
{chips_html}
<ul class="gl-grid">{"".join(card(p) for p in show)}</ul>
{f'<p class="gl-more"><a class="gl-cta" href="{e(app_href)}">See all {total:,} with filters</a></p>' if total > len(show) else ''}"""
    og = f'<meta property="og:image" content="{e(show[0]["image"])}">' if show and show[0]["image"] else ""
    return body, og


def price_line(items):
    ps = sorted(p["price"] for p in items)
    return f"{rs(ps[0])} to {rs(ps[-1])}" if ps else ""


def find_facts(ps, cat=None):
    """One line of real numbers about the styles on a page, so each page says something of its own."""
    prices = sorted(p["price"] for p in ps)
    n = {}
    for p in ps:
        n[p["source"]] = n.get(p["source"], 0) + 1
    top = [b for b, _ in sorted(n.items(), key=lambda x: -x[1])[:3]]
    crafts = {}
    for p in ps:
        for a in p["attrs"]:
            if a.startswith("craft:") and a[6:] in CRAFT_BY_NAME and "(other)" not in a:
                crafts[a[6:]] = crafts.get(a[6:], 0) + 1
    seen = [c for c, k in sorted(crafts.items(), key=lambda x: -x[1])[:3] if k >= 10]
    return (f"Half of them cost {rs(prices[len(prices) // 2])} or less. The widest choice is from {e(', '.join(top[:-1]))} and {e(top[-1])}."
            + (f" Crafts you will see most: {e(', '.join(seen))}." if seen else ""))


def find_pages(cat, items):
    """[(group, slug, heading, chip label, app filter, products)] for one category."""
    low, out = cat.lower(), []
    for c in FIND_COLOURS:
        ps = [dict(p, url=p["colours"][c][0], image=p["colours"][c][1] or p["image"]) for p in items if c in p["colours"]]
        ps.sort(key=lambda p: (c.lower() not in p["title"].lower(), p["colour"] != c))   # named after this colour first
        out.append(("colour", slugify(c), f"{c} {low}", c, f"colour={quote(c)}", ps))
    for f in FIND_FABRICS:
        g = next((g for g in ("fabric", "topfab") if any(f"{g}:{f}" in p["attrs"] for p in items)), None)
        if g:
            out.append(("fabric", slugify(f), f"{f} {low}", f, f"a={quote(f'{g}:{f}')}", [p for p in items if f"{g}:{f}" in p["attrs"]]))
    for v, (slug, name) in FIND_OCCASIONS.items():
        h1 = name.format(low)
        out.append(("occasion", slug, h1[0].upper() + h1[1:], v, f"a={quote(f'occasion:{v}')}", [p for p in items if f"occasion:{v}" in p["attrs"]]))
    for m in FIND_IN[cat]:
        out.append(("price", f"under-{m}", f"{cat} under {rs(m)}", f"Under {rs(m)}", f"price=u{m}", [p for p in items if p["price"] < m]))
    return [x for x in out if len(x[5]) >= MIN_FIND and len({p["source"] for p in x[5]}) >= MIN_FIND_BRANDS]


def chips(pairs, root):
    if not pairs:
        return ""
    return '<ul class="gl-chips">' + "".join(f'<li><a href="{root}{e(h)}">{e(t)}</a></li>' for t, h in pairs) + "</ul>"


# ---------------------------------------------------------------------------
# info pages (facts only: what the site actually does)
# ---------------------------------------------------------------------------
def info_pages(n_brands, n_styles, updated):
    pages = {}
    analytics = (ANALYTICS.get("provider") or "").lower() if ANALYTICS.get("id") else ""
    an_name = {"cloudflare": "Cloudflare Web Analytics", "ga4": "Google Analytics", "goatcounter": "GoatCounter"}.get(analytics, "")
    mail = f'<a href="mailto:{e(EMAIL)}">{e(EMAIL)}</a>' if EMAIL else ""

    pages["about.html"] = ("About", f"About {SITE_NAME}", f"What {SITE_NAME} is and how it works.", f"""
<h1 class="gl-h1">About {SITE_NAME}</h1>
<div class="gl-prose">
<p>{SITE_NAME} puts Indian ethnic wear from {n_brands} brands in one place: {n_styles:,} styles you can filter by category, colour, size, price, fabric and craft, and compare side by side.</p>
<p>{SITE_NAME} does not sell anything. Every product links to the brand's own website, and you buy there, at the brand's price, under the brand's shipping, return and exchange policies.</p>
<h2>Where the information comes from</h2>
<ul>
<li>Product names, prices, sizes, stock and photos are read from each brand's public online store and refreshed several times a day.</li>
<li>Categories, colours and details such as fabric or work are worked out automatically from the brand's own product name and description, so they can occasionally be wrong. The brand's page is always the final word.</li>
</ul>
<p>Last refreshed: {e(updated)}.</p>
<h2>For brands</h2>
<p>{'To correct a listing or have your brand removed, see <a href="takedown.html">Brand corrections and removal</a>.' if EMAIL else 'A page for brands to request corrections or removal is coming soon.'}</p>
</div>""")

    pages["disclosure.html"] = ("Affiliate disclosure", "Affiliate disclosure", f"How {SITE_NAME} earns money from links.", f"""
<h1 class="gl-h1">Affiliate disclosure</h1>
<div class="gl-prose">
{f'''<p>Some links on {SITE_NAME} are affiliate links. If you click one and buy something, {SITE_NAME} may earn a small commission from the brand or from an affiliate network.</p>
<ul><li>You pay the same price as you would going to the brand directly.</li>
<li>Commissions do not decide which products are shown or in what order.</li>
<li>Links that may earn a commission are marked as sponsored in the page code, as search engines require.</li></ul>'''
  if AFF_ON else
f'''<p>Right now, links on {SITE_NAME} go straight to each brand's website and {SITE_NAME} earns nothing from them.</p>
<p>{SITE_NAME} may add affiliate links in future. If it does, you will still pay the same price, commissions will not decide which products are shown, and this page will be updated to say so.</p>'''}
</div>""")

    if EMAIL:
        pages["privacy.html"] = ("Privacy", "Privacy policy", f"What {SITE_NAME} collects and why.", f"""
<h1 class="gl-h1">Privacy policy</h1>
<div class="gl-prose">
<p>{SITE_NAME} has no accounts, no sign-up and no forms. It does not ask for your name, phone number, email or address.</p>
<h2>What is stored on your device</h2>
<ul><li>Styles you add to Compare are saved in your browser's local storage, so they are still there when you come back. They never leave your device. Clearing your browser data removes them.</li>
{f'<li>{an_name} sets cookies to tell a returning visitor from a new one.</li>' if analytics == "ga4" else f'<li>{SITE_NAME} itself sets no cookies.</li>'}</ul>
<h2>Other services your browser talks to</h2>
<ul>
<li><b>GitHub Pages</b> hosts the site and, like any web host, receives your IP address and browser details when pages load.</li>
<li><b>Google Fonts</b> serves the typefaces.</li>
<li><b>Brand websites and their image servers</b> supply product photos, and you go to the brand's site when you click a product. Their privacy policies apply there.</li>
{f'<li><b>{an_name}</b> counts visits, pages viewed, searches typed, filters used, app installs and clicks to brand sites, to see what is useful. {SITE_NAME} does not send it your name, phone number or email.</li>' if an_name else '<li>No analytics or tracking tools are used at the moment. This page will be updated before any are added.</li>'}
{f'<li><b>Affiliate networks</b>: some product links pass through an affiliate network, which may set its own cookie to record that the visit came from {SITE_NAME}.</li>' if AFF_ON else ''}
</ul>
<h2>Contact</h2>
<p>For any question about privacy, or to raise a grievance, write to {mail}.</p>
</div>""")

        pages["takedown.html"] = ("Brand corrections and removal", "Brand corrections and removal",
                                  f"How brands can correct or remove their listings on {SITE_NAME}.", f"""
<h1 class="gl-h1">Brand corrections and removal</h1>
<div class="gl-prose">
<p>{SITE_NAME} lists products from brands' public online stores and sends shoppers to the brand's own site to buy.</p>
<p>If you represent a brand and want to:</p>
<ul><li>correct a listing, logo or brand story,</li><li>change how your products are linked, or</li><li>have your brand removed from {SITE_NAME},</li></ul>
<p>email {mail} from an address at your brand's domain, with your brand name and what you would like changed.</p>
<p>A removed brand is taken out of the next refresh and stops being collected.</p>
<p>For anything else, such as a copyright concern about a photo or text, write to the same address with a link to the page.</p>
</div>""")
    return pages


INFO_LINKS = []
BUILT_CATS, BUILT_BRANDS = [], []
CRAFT_BY_NAME = {}


def main():
    if not os.path.isdir(SRC):
        sys.exit("run from the repo root")
    d, rows = products()
    bd = load_json(os.path.join(SRC, "brands.json"), {"brands": []})
    CRAFT_BY_NAME.clear()
    CRAFT_BY_NAME.update({c["name"]: c for c in (load_json(os.path.join(SRC, "crafts.json"), {}) or {}).get("crafts", [])
                          if not c.get("bucket")})   # skip catch-alls like "Printed (other)"
    brands = {b["n"]: b for b in bd.get("brands", [])}
    updated = d.get("updated", "")
    try:
        updated_h = datetime.fromisoformat(updated.replace("Z", "+00:00")).strftime("%d %b %Y")
    except ValueError:
        updated_h = updated[:10]
    lastmod = updated[:10]
    # Luxe products live in luxe.json since 25 Dec: without this the designer brands' pages vanish (they were 404 for a morning)
    luxe_rows = products("luxe.json", required=False)[1]
    luxe_only = {p["source"] for p in luxe_rows} - {p["source"] for p in rows}

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT)
    n_files = split_data.build(d, OUT, sum(1 for p in luxe_rows if p["stock"] and p["price"]))          # small files for phones instead of one 140 MB file
    os.remove(os.path.join(OUT, "products.json"))
    print(f"golive: products split into {n_files} small files")

    live = [p for p in rows if p["stock"]]
    n_brands = len({p["source"] for p in rows} | luxe_only)
    urls = [("", "daily")]

    info = info_pages(n_brands, len(rows), updated_h)
    INFO_LINKS[:] = [{"href": "brands/", "label": "All brands"}] + [{"href": k, "label": v[0]} for k, v in info.items()]

    # ---- site-config.js for the app + hook into index.html
    cfg_js = {"affiliate": {"url_template": AFF.get("url_template") or "", "per_brand": AFF.get("per_brand") or {}},
              "affiliate_on": AFF_ON, "pages": INFO_LINKS}
    with open(os.path.join(OUT, "js", "site-config.js"), "w", encoding="utf-8") as fh:
        fh.write("window.SAUBAG_CFG = " + json.dumps(cfg_js, ensure_ascii=False).replace("</", "<\\/") + ";\n")
    idx_path = os.path.join(OUT, "index.html")
    with open(idx_path, encoding="utf-8") as fh:
        idx = fh.read()
    desc = re.search(r'<meta name="description" content="([^"]*)"', idx)
    head = [f'<link rel="canonical" href="{e(BASE)}/">' if BASE else "",
            f'<meta property="og:site_name" content="{SITE_NAME}">',
            f'<meta property="og:title" content="{SITE_NAME} | India\'s ethnic-wear brands, in one place">',
            f'<meta property="og:description" content="{desc.group(1) if desc else ""}">',
            '<meta property="og:type" content="website">',
            f'<meta property="og:url" content="{e(BASE)}/">' if BASE else "",
            '<link rel="stylesheet" href="css/golive.css">',
            app_head(""),
            '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@type": "WebSite",
                                                                "name": SITE_NAME, "url": BASE + "/"}) + "</script>",
            analytics_tag()]
    if "</head>" not in idx or '<script src="js/core.js"></script>' not in idx:
        sys.exit("index.html layout changed: can't find </head> or the core.js script tag")
    idx = idx.replace("</head>", "\n".join(h for h in head if h) + "\n</head>", 1)
    idx = idx.replace('<script src="js/core.js"></script>',
                      '<script src="js/core.js"></script>\n<script src="js/site-config.js"></script>\n<script src="js/golive.js"></script>', 1)
    with open(idx_path, "w", encoding="utf-8") as fh:
        fh.write(idx)

    # ---- info pages
    for fname, (label, title, desc_, body) in info.items():
        with open(os.path.join(OUT, fname), "w", encoding="utf-8") as fh:
            fh.write(shell(fname, f"{title} | {SITE_NAME}", desc_, body, ""))
        urls.append((fname, "monthly"))

    def write(rel, page_html):
        os.makedirs(os.path.join(OUT, rel), exist_ok=True)
        with open(os.path.join(OUT, rel, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(page_html)
        urls.append((rel + "/", "daily"))

    # ---- category pages + category x craft pages
    root2, root3 = "../../", "../../../"
    n_cat = n_craft = n_find = 0
    for cat in d["cats"]:
        items = [p for p in live if p["cat"] == cat]
        if cat == "Other" or len(items) < MIN_CAT:
            continue
        cslug = slugify(cat)
        by_brand = {}
        for p in items:
            by_brand[p["source"]] = by_brand.get(p["source"], 0) + 1
        crafts = {}
        for p in items:
            for a in p["attrs"]:
                g, v = a.split(":", 1)
                if g == "craft" and v in CRAFT_BY_NAME:   # the site's own craft list (crafts.json)
                    crafts.setdefault((a, v), []).append(p)
        craft_pages = [(a, v, ps) for (a, v), ps in sorted(crafts.items(), key=lambda x: -len(x[1])) if len(ps) >= MIN_CRAFT]
        top_brands = sorted(by_brand.items(), key=lambda x: -x[1])[:12]
        intro = (f"{len(items):,} {e(cat.lower())} in stock from {len(by_brand)} Indian brands, "
                 f"{price_line(items)}. Updated {e(updated_h)}. Buy straight from each brand.")
        chip_html = ""
        if craft_pages:
            chip_html += '<h2 class="gl-h2">By craft</h2>' + chips([(f"{v} ({len(ps)})", f"c/{cslug}/{CRAFT_BY_NAME[v]['id']}/") for a, v, ps in craft_pages], root2)
        finds = find_pages(cat, items) if cat in FIND_IN else []
        clash = {x[1] for x in finds} & {CRAFT_BY_NAME[v]["id"] for a, v, ps in craft_pages}
        if clash:
            sys.exit(f"{cat}: a colour/fabric/occasion page has the same address as a craft page: {clash}")
        find_html = lambda here, r: "".join(
            f'<h2 class="gl-h2">By {g}</h2>' + chips([(f"{x[3]} ({len(x[5]):,})", f"c/{cslug}/{x[1]}/") for x in finds if x[0] == g and x[1] != here], r)
            for g in ("occasion", "colour", "fabric", "price") if any(x[0] == g and x[1] != here for x in finds))
        chip_html += find_html("", root2)
        chip_html += '<h2 class="gl-h2">Top brands</h2>' + chips([(f"{b} ({n})", f"brand/{slugify(b)}/") for b, n in top_brands if b in brands], root2)
        app = f"{root2}#/shop?cat={quote(cat)}"
        body, ld = landing(f"c/{cslug}/", cat, intro, items, len(items), app, f"Filter all {len(items):,} {cat.lower()}", root2, chip_html)
        write(f"c/{cslug}", shell(f"c/{cslug}/", f"{cat} from {len(by_brand)} Indian brands | {SITE_NAME}",
                                  f"Shop {len(items):,} {cat.lower()} from {len(by_brand)} Indian ethnic-wear brands in one place. Prices {price_line(items)}.",
                                  body, root2, ld))
        n_cat += 1
        BUILT_CATS.append((cat, f"c/{cslug}/", len(items)))
        for a, v, ps in craft_pages:
            nb = len({p["source"] for p in ps})
            h1 = f"{v} {cat.lower()}"
            cr = CRAFT_BY_NAME[v]
            intro = (f"{len(ps):,} {e(h1.lower())} in stock from {nb} brands, {price_line(ps)}. "
                     f"Craft is detected from each brand's product name and description. Updated {e(updated_h)}.")
            if cr.get("blurb"):
                intro += f'</p><p class="gl-story">{e(cr["blurb"])}' + (f' <span class="gl-region">{e(cr["region"])}</span>' if cr.get("region") else "")
            app = f"{root3}#/shop?cat={quote(cat)}&a={quote(a)}"
            crumbs = f'<nav class="gl-crumbs" aria-label="Breadcrumb"><a href="{root3}#/">Home</a> / <a href="{root3}c/{cslug}/">{e(cat)}</a> / <span>{e(v)}</span></nav>'
            body, ld = landing("", h1, intro, ps, len(ps), app, f"Filter all {len(ps):,}", root3)
            body = re.sub(r'^<nav class="gl-crumbs".*?</nav>', crumbs, body, count=1, flags=re.S)
            rel = f"c/{cslug}/{cr['id']}"
            write(rel, shell(rel + "/", f"{h1[0].upper() + h1[1:]} from {nb} brands | {SITE_NAME}",
                             f"{len(ps):,} {h1.lower()} from {nb} Indian brands in one place. Prices {price_line(ps)}.",
                             body, root3, ld))
            n_craft += 1

        for g, slug, h1, label, flt, ps in finds:
            nb = len({p["source"] for p in ps})
            intro = f"{len(ps):,} {e(h1[0].lower() + h1[1:])} in stock from {nb} Indian brands. {find_facts(ps)} Updated {e(updated_h)}."
            body, ld = landing("", h1, intro, ps, len(ps), f"{root3}#/shop?cat={quote(cat)}&{flt}", f"Filter all {len(ps):,}", root3)
            body += find_html(slug, root3)   # links below the products, so shoppers see styles first
            body = re.sub(r'^<nav class="gl-crumbs".*?</nav>', lambda _: f'<nav class="gl-crumbs" aria-label="Breadcrumb"><a href="{root3}#/">Home</a> / '
                          f'<a href="{root3}c/{cslug}/">{e(cat)}</a> / <span>{e(label)}</span></nav>', body, count=1, flags=re.S)
            rel = f"c/{cslug}/{slug}"
            write(rel, shell(rel + "/", f"{h1} from {nb} Indian brands | {SITE_NAME}",
                             f"Compare {len(ps):,} {h1[0].lower() + h1[1:]} from {nb} Indian brands in one place. Prices {price_line(ps)}. Buy straight from the brand.",
                             body, root3, ld))
            n_find += 1

    # ---- occasion pages across categories (haldi, sangeet, Eid...)
    worn = [p for p in live if p["cat"] in WORN]
    events = []
    for slug, h1, rx in FIND_EVENTS:
        ps = [p for p in worn if re.search(rx, p["title"], re.I)]
        if len(ps) >= MIN_FIND // 2 and len({p["source"] for p in ps}) >= MIN_FIND_BRANDS:
            events.append((slug, h1, ps))
    for slug, h1, ps in events:
        nb, n = len({p["source"] for p in ps}), {}
        for p in ps:
            n[p["cat"]] = n.get(p["cat"], 0) + 1
        mix = ", ".join(f"{k:,} {c.lower()}" for c, k in sorted(n.items(), key=lambda x: -x[1])[:4])
        intro = (f"{len(ps):,} in-stock styles from {nb} Indian brands with {e(h1.rsplit(' ', 1)[0])} in the name: {e(mix)}. {find_facts(ps)} Updated {e(updated_h)}.")
        chip_html = '<h2 class="gl-h2">Other occasions</h2>' + chips([(f"{h} ({len(q):,})", f"occasion/{s}/") for s, h, q in events if s != slug], root2)
        body, ld = landing("", h1, intro, ps, 0, f"{root2}#/shop?q={slug}", f"Search {slug} on {SITE_NAME}", root2)
        body += chip_html
        write(f"occasion/{slug}", shell(f"occasion/{slug}/", f"{h1} from {nb} Indian brands | {SITE_NAME}",
                                        f"{h1}: {mix} from {nb} Indian brands in one place. Prices {price_line(ps)}. Buy straight from the brand.",
                                        body, root2, ld))
        n_find += 1

    # ---- Luxe page
    lx_live = [p for p in luxe_rows if p["stock"] and p["price"]]
    if len(lx_live) >= MIN_CAT:
        nb = len({p["source"] for p in lx_live})
        names = sorted(luxe_only)
        intro = (f"{len(lx_live):,} styles in stock from Indian designer labels and high-end handloom and occasion wear, "
                 f"{price_line(lx_live)}. Updated {e(updated_h)}. Buy straight from each label.")
        chip_html = '<h2 class="gl-h2">Designer labels</h2>' + chips([(n, f"brand/{brands[n]['slug']}/") for n in names if n in brands], "../")
        body, ld = landing("luxe/", "Luxe: Indian designer labels", intro, [p for p in lx_live if p["source"] in luxe_only] or lx_live,
                           len(lx_live), "../#/luxe", "Browse Luxe with filters", "../", chip_html)
        write("luxe", shell("luxe/", f"Indian designer wear online: {len(names)} labels | {SITE_NAME}",
                            f"Designer lehengas, sarees and kurta sets from {', '.join(names[:4])} and more. {len(lx_live):,} styles in one place.",
                            body, "../", ld))
        BUILT_CATS.append(("Luxe", "luxe/", len(lx_live)))

    # ---- old category address -> new one (Fabrics was merged with unstitched suits on 25 Dec)
    for old, new in (("fabrics", "fabrics-unstitched-suits"),):
        if os.path.isdir(os.path.join(OUT, "c", new)) and not os.path.exists(os.path.join(OUT, "c", old)):
            os.makedirs(os.path.join(OUT, "c", old))
            with open(os.path.join(OUT, "c", old, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(f'<!doctype html><meta charset="utf-8"><title>Moved</title><link rel="canonical" href="{BASE}/c/{new}/">'
                         f'<meta http-equiv="refresh" content="0; url=../{new}/"><a href="../{new}/">This page has moved</a>')

    # ---- brand pages
    n_brand = 0
    by_src = {}
    for p in rows + [p for p in luxe_rows if p["source"] in luxe_only and p["price"]]:
        by_src.setdefault(p["source"], []).append(p)
    for name, b in brands.items():
        is_lx = name in luxe_only
        items = by_src.get(name, [])
        stock = [p for p in items if p["stock"]]
        if not items:
            continue
        cats = {}
        for p in stock:
            cats[p["cat"]] = cats.get(p["cat"], 0) + 1
        facts = []
        story_l = (b.get("story") or "").lower()
        if b.get("based") and str(b["based"]).lower() not in story_l:   # don't repeat what the story already says
            facts.append(f"Based in {e(b['based'])}")
        if b.get("founded") and str(b["founded"]) not in story_l:
            facts.append(f"Founded {e(str(b['founded']))}")
        top = ""
        if b.get("logo"):
            top += f'<img class="gl-logo" src="{e(img_url(b["logo"]))}" alt="{e(name)} logo">'
        intro = (f"{len(stock):,} {name} styles in stock, {price_line(stock or items)}. Updated {e(updated_h)}."
                 + (f" {' · '.join(facts)}." if facts else ""))
        if b.get("story"):
            intro += f'</p><p class="gl-story">{e(b["story"])}' + (
                f' <a href="{e(b["story_source"])}" rel="nofollow noopener" target="_blank">From the brand\'s site</a>' if b.get("story_source") else "")
        chip_html = '<h2 class="gl-h2">Categories</h2>' + chips(
            [(f"{c} ({n})", f"#/{'luxe' if is_lx else 'shop'}?cat={quote(c)}&brand={quote(name)}") for c, n in sorted(cats.items(), key=lambda x: -x[1]) if c != "Other"], root2) if cats else ""
        if b.get("site"):
            chip_html += f'<p class="gl-site">Shop the full range on <a href="{e(out_link(b["site"], name))}" rel="nofollow sponsored noopener" target="_blank">{e(re.sub(r"^https?://(www\.)?", "", b["site"]).rstrip("/"))}</a></p>'
        app = f"{root2}#/luxe?brand={quote(name)}" if is_lx else f"{root2}#/brand/{b['slug']}"
        body, ld = landing(f"brand/{b['slug']}/", name, intro, stock or items, len(items), app,
                           f"Filter all {len(items):,} {name} styles", root2, chip_html, top)
        write(f"brand/{b['slug']}", shell(f"brand/{b['slug']}/", f"{name}: {len(stock):,} styles in stock | {SITE_NAME}",
                                          f"Browse {len(stock):,} {name} styles ({', '.join(list(cats)[:3]).lower()}) and compare with other Indian brands on {SITE_NAME}.",
                                          body, root2, ld))
        n_brand += 1
        BUILT_BRANDS.append((name, f"brand/{b['slug']}/", len(stock)))

    # ---- crawlable entry points: /brands/ directory page + static links in the homepage footer
    ev = chips([(f"{h} ({len(q):,})", f"occasion/{s}/") for s, h, q in events], "../")
    body = (f'<nav class="gl-crumbs" aria-label="Breadcrumb"><a href="../#/">Home</a> / <span>All brands</span></nav>'
            f'<h1 class="gl-h1">All brands</h1><p class="gl-intro">{len(BUILT_BRANDS)} Indian ethnic-wear brands on {SITE_NAME}, '
            f'with the number of styles in stock. Updated {e(updated_h)}.</p>'
            '<h2 class="gl-h2">Categories</h2>' + chips([(f"{c} ({n:,})", h) for c, h, n in BUILT_CATS], "../") +
            ('<h2 class="gl-h2">Occasions</h2>' + ev if ev else "") +
            '<h2 class="gl-h2">Brands</h2>' + chips([(f"{b} ({n:,})", h) for b, h, n in sorted(BUILT_BRANDS, key=lambda x: x[0].lower())], "../"))
    os.makedirs(os.path.join(OUT, "brands"), exist_ok=True)
    with open(os.path.join(OUT, "brands", "index.html"), "w", encoding="utf-8") as fh:
        fh.write(shell("brands/", f"All {len(BUILT_BRANDS)} brands | {SITE_NAME}",
                       f"Every Indian ethnic-wear brand on {SITE_NAME}: {len(BUILT_BRANDS)} brands, browse by category or brand.", body, "../"))
    urls.append(("brands/", "daily"))
    with open(idx_path, encoding="utf-8") as fh:
        idx = fh.read()
    nav = ('<nav class="golive-browse" aria-label="Browse"><b>Browse:</b> '
           + " · ".join(f'<a href="{h}">{e(c)}</a>' for c, h, n in BUILT_CATS) + ' · <a href="brands/">All brands</a></nav>')
    marker = "  </div>\n</footer>"
    if marker not in idx:
        sys.exit("index.html footer layout changed: can't add browse links")
    idx = idx.replace(marker, "    " + nav + "\n" + marker, 1)
    with open(idx_path, "w", encoding="utf-8") as fh:
        fh.write(idx)

    # ---- 404, sitemap, robots, CNAME
    with open(os.path.join(OUT, "404.html"), "w", encoding="utf-8") as fh:
        # GitHub serves 404.html at any depth, so links must start from the site root
        sub = BASE.split("/", 3)[3].strip("/") if not DOMAIN and BASE.count("/") >= 3 else ""
        root = f"/{sub}/" if sub else "/"
        fh.write(shell("404.html", f"Page not found | {SITE_NAME}", "This page doesn't exist.",
                       f'<h1 class="gl-h1">Page not found</h1><p class="gl-intro">This page has moved or never existed.</p><p><a class="gl-cta" href="{root}#/shop">Browse all styles</a></p>',
                       root, noindex=True))
    if BASE:
        sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for u, freq in urls:
            sm.append(f"  <url><loc>{e(BASE)}/{e(u)}</loc><lastmod>{lastmod}</lastmod><changefreq>{freq}</changefreq></url>")
        sm.append("</urlset>")
        # Same list under two XML names (Google has been stuck on sitemap.xml since 23 Nov) plus a plain-text copy
        for name in ("sitemap.xml", "sitemap-pages.xml"):
            with open(os.path.join(OUT, name), "w", encoding="utf-8") as fh:
                fh.write("\n".join(sm) + "\n")
        with open(os.path.join(OUT, "sitemap.txt"), "w", encoding="utf-8") as fh:
            fh.write("".join(f"{BASE}/{u}\n" for u, _ in urls))
        with open(os.path.join(OUT, "robots.txt"), "w", encoding="utf-8") as fh:
            fh.write(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap-pages.xml\nSitemap: {BASE}/sitemap.txt\nSitemap: {BASE}/sitemap.xml\n")
    links = asset_links()
    if links:
        os.makedirs(os.path.join(OUT, ".well-known"), exist_ok=True)
        with open(os.path.join(OUT, ".well-known", "assetlinks.json"), "w", encoding="utf-8") as fh:
            json.dump(links, fh, indent=2)
    if DOMAIN:
        with open(os.path.join(OUT, "CNAME"), "w") as fh:
            fh.write(DOMAIN + "\n")

    print(f"golive: {OUT}/ built for {BASE or '(no base URL)'}: {n_cat} category, {n_craft} category+craft, "
          f"{n_find} colour/fabric/occasion/price, {n_brand} brand pages, {len(info)} info pages ({', '.join(info)}), {len(urls)} URLs in sitemap")
    if not EMAIL:
        print("golive: NOTE privacy.html and takedown.html are not published until contact_email is set in site_config.json")
    if not AFF_ON:
        print("golive: NOTE no affiliate template set; product links go straight to brands")


if __name__ == "__main__":
    main()
