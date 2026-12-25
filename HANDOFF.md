# saubag – handoff notes (read this first)

Site: https://saubag.in/ (custom domain, from Dec 2026; saubag.github.io redirects there)  ·  Repo: saubag/saubag.github.io (main)
Moved 22 Nov 2026 from Garginjin/kurta-set (old site address garginjin.github.io/kurta-set no longer used).
Every chat: re-clone from saubag/saubag.github.io; old clones/remotes point at the old name.
Owner: Garima. Wants direct, list-format answers, tool-verified facts, no invented data.
Show a preview/mockup BEFORE changing the live site's look.

## How it works
- `scraper.py` – scrapes ~93 brands (Shopify /products.json, WooCommerce Store API, Zlaata HTML).
  Brand list = `SOURCES`. Adds categories, colours, sizes, Indian-wear attributes
  (work, print, fabric, shape, bottom, dupatta, neck, sleeve, occasion, stitching), groups colour versions.
- `.github/workflows/refresh.yml` – every 6 h (and manual): scrape → save `data/listings.json.gz`,
  `data/brands.json` (logo + About text, weekly) → build `docs/products.json`, `docs/brands.json` → deploy Pages.
  A push runs `scraper.py --renormalise` only (no scraping, ~2 min).
- Site (vanilla JS, hash routes `#/`, `#/shop?...`, `#/brands`, `#/brand/<slug>`), split by owner:

| File | Owner | What's in it |
|---|---|---|
| `docs/index.html` | A design | Page markup: header, banner/home sections, dialogs |
| `docs/css/site.css` | A design | All styles except the filter column |
| `docs/js/layout.js` | A design | Product card, brand card, home page, brands page, brand banner |
| `docs/css/filters.css` | B filters | Filter column styles |
| `docs/js/filters.js` | B filters | Filter column markup (FILTERS_HTML), filter logic and counts, search, sort, results list, Similar styles |
| `docs/js/core.js` | shared, avoid editing | Settings, data loading, compare, routing. Change only if both chats agree |
| `scraper.py` | B (attributes) and C (brands) | Scraping and data building |

  A and B never edit each other's files. If one needs something from the other's file, say so in that chat instead.
- `data/brand_stories.json` – brand stories (written only from each brand's own About page).
- Generated files (`docs/products*.json`, `docs/brands.json`) are NOT committed.

## Rules for every chat
- `git pull` before editing, small commits, push to main. Edit only your own files (table above).
- Test locally: `python3 scraper.py --renormalise` then serve `docs/` and check in a headless browser.

## Workstreams
A. Design/layout – LIVE 4 Nov: Garima's palette (bg #FFFBFA, card #FFF, banner #FFF3F1, main #AA1D5F, gold #E69B0F,
   arch #3C05A3, text #24121A, soft #66505A, lines #E3D8F8; Cormorant Garamond + Manrope). Colours are the 9 vars at the top of
   `css/site.css`; the rest derive from them. Festive banner = canvas option A artwork inlined in index.html (one arch, mandala, diyas, lights, garlands; no buttons);
   brand cards = logo on off-white with lights. Banner copy "Light up your Diwali · Diwali 2026" is seasonal: swap after the festive period.
   Design previews go in `docs/preview/` (own site.css + layout.js, loads shared files from ../, noindex) before changing live files.
B. Filters/search UX – filters in `compute()`/`renderAttrs()`; Similar styles in `similar()`; search is plain substring.
   TODO (Garima, 25 Dec, asked in chat A): bring back men's and kids' wear with GENDER, Myntra-style.
   Data (B): stop excluding "Menswear"/"Kidswear" in scraper.py; give every product a `gender` field = "Women" | "Men" | "Kids"
   (keep the women's logic as today; men's/kids' pieces keep their own category, e.g. Kurtas, Kurta sets). Add a Gender filter
   in Shop (shopLink param `g=Men` etc.) and a `gender` count per category in products-first.json so the home page can show tabs.
   Tell chat A when it's in the data: A then adds Women | Men | Kids tabs in the header, each with its own category thumbnails.
   Preview first, then ask Garima before going live.
   TODO (Garima, 22 Nov, asked in chat A): every Shop filter must look like the Category filter – a collapsible
   dropdown (`<details class="fs" data-g=…><summary>Name <span class="sel">…</span> chevron</summary><fieldset class="fbody">…`).
   Applies to ALL groups (brand, price, colour, size, craft, fabric, occasion, discount and every attribute group).
   Closed by default except Category; summary shows the selected count/value; same spacing, chevron and font as Category.
   She finds the current filter look "horrible". Build it in a preview first, then ask her before going live.
   23 Nov (B): built in docs/preview-b (https://saubag.github.io/preview-b/): every section closed except Category,
   summary shows the picked value (one) or "N selected" (several), incl. Price/Discount labels. Waiting for Garima's OK;
   going live = copy docs/preview-b/filters.js + filters.css over docs/js/filters.js + docs/css/filters.css.
   4 Nov: Kidswear, Menswear, Style Union, Kisah, Kalpraag removed (EXCLUDED_CATEGORIES / REMOVED_SOURCES); styles whose
   own tags say exactly "Men"/"Menswear" (no women tag) are dropped too (tagged_menswear).
   Crafts: fixed ids in CRAFT_RULES (scraper.py); every clothing style gets 1+ crafts or exactly one bucket
   (Embroidered/Printed/Solid/Not specified). Title + type first, description only if the title names none.
   No brand tags, no brand-wide defaults (Garima: check every style). "Bandhani print" etc. -> Printed (other).
   Hand fixes: data/craft_overrides.json. Write-ups: data/crafts.json (casual, <=100 words, sourced) -> docs/crafts.json.
   Craft pages = #/shop?a=craft:<Name>; craft pages need 20+ in-stock styles.
   22 Nov: product identification rewritten (_what() in scraper.py): blocks first (Innerwear, men's garments, baby,
   Home & gifts – all hidden via EXCLUDED_CATEGORIES), then category from garment words (saree add-ons, saree blouses,
   multipacks, kurta set = kurta/suit + bottom/dupatta or dress material, co-ord = top + bottom, no kurta).
   Kids: "kidswear" word, brand tags (kids-only, Boys, or kids-tagged with no adult size) -> hidden.
   Hand fixes: data/category_overrides.json {url: category}. Per-brand "keep" regex in SOURCES (Sikh Accessories: phulkari only).
   C: add brands by the section Garima sends (use "keep"), and check the new brand's category mix before it goes live.
   22 Nov CATEGORY NAMES (exact strings in products.json; A: use these in HOME_CATS / menus):
   "Kurta sets", "Co-ord sets", "Kurtas", "Dresses", "Tops & shirts", "Pants", "Skirts", "Lehengas", "Sarees",
   "Jackets & overlays", "Dupattas", "Fabrics", "Footwear", "Jewellery", "Bags", "Nightwear & loungewear", "Accessories", "Other".
   "Bottoms" no longer exists (split into Pants / Skirts). Dupattas = dupattas, stoles, shawls, phulkari baghs.
   Bags = bags, potlis, clutches, wallets, pouches, slings, laptop sleeves. Accessories = hair, bows, neck warmers, belts, caps/hats, spectacle cases etc. Hidden: Kidswear, Menswear, Innerwear, Home & gifts (incl. rakhis,
   beauty, decor, promo freebies, test listings). core.js CATEGORY_ORDER (shared) still lacks the new names, so the
   filter lists them last: A + B to agree and update it to the order above.
   17 Dec ACCESSORIES (C, scraper.py): Type (atype) split finer - Sunglasses, Spectacle cases & pouches, Spectacle chains &
   lanyards, Keychains, Bag charms, Socks & stockings, Gloves. New second-level groups, only on products of that Type:
   "hair" (Hair accessory: Scrunchies, Rubber bands & ties, Claw clips, Hair clips, Hairbands & headbands, Bows, Hair pins &
   bun sticks, Gajras & hair flowers, Parandis, Hair jewellery & chains), "belt" (Belt style), "hat" (Hat style).
   They reach the filter panel through groups_for / attr_labels in products.json; filters.js needs no change.
   Other -> placed by description first line ("cat:" in desc_attrs, from next scrape) then photo >= 90% (image check cache).
   Men by photo: data/image_gender.json.gz (man/woman/no person per photo); >= 85% man and title not "women" -> hidden.
   Image check: image_check.py + .github/workflows/image-check.yml (free CLIP, daily) ->
   data/image_review.csv, data/image_check_summary.md.
   6 Nov: crafts only for CRAFT_CATEGORIES (Kurtas, Kurta sets, Sarees, Co-ord sets, Dresses, Tops & shirts, Lehengas).
   LIVE 4 Nov (Garima approved): craft pages, grouped Craft filter (replaces Work/Print groups), 36 home craft tiles.
   Home tiles are set by a DOMContentLoaded wrapper of renderHome() at the end of js/filters.js; workstream A may
   move it into renderHome() in layout.js and delete that block. docs/preview-b/ = B's preview folder for next changes.
C. Going live – custom domain saubag.in (Hostinger suggested; needs 4 A records 185.199.108-111.153 + CNAME www,
   `docs/CNAME`, Enforce HTTPS), affiliate links via `outLink()` in index.html (Cuelinks/vCommission/Shopify Collabs),
   About/privacy/disclosure/takedown pages, SEO pages + sitemap, analytics.
   Failing brands: Koskii, Nishorama, Aarke, Ensemble, Aramya, Soch, Garden Vareli, Global Desi (blocked/not Shopify);
   Shobitam, Kalki (non-INR prices); Cilory (unsupported).
D. Accounts and backend (own chat, started 24 Dec) – phone-OTP login, user accounts, saved phone numbers (with consent),
   wishlist synced across devices, notifications (price drop / back in stock; WhatsApp, SMS, email, app push).
   saubag has no server today (static GitHub Pages), so D owns the new server + database and its paid hosting,
   the OTP/SMS provider, and the privacy-policy update for stored phone numbers.
   D owns new files only (a backend folder + `docs/js/account.js`); it asks A for the login screen, account page and
   heart button on cards, B for a Wishlist filter, the app chat for in-app login/push, and C for price/stock change data.
   The same accounts must later serve the app and a possible marketplace checkout.

## Gender (B, 25 Dec)
- Men's and kids' styles are no longer hidden and no brand is removed for selling menswear (Kisah, Kalpraag are back).
- Every product has `gender` Women / Men / Kids. The old hide rules (title words, brand tags, photo check, data/category_overrides.json
  "Menswear"/"Kidswear") now set the gender; the style is filed under its garment category (men's kurta pyjama -> Kurta sets, sherwani ->
  Jackets & overlays, turban/kirpan -> Accessories). It reaches the site as the attr group `gender` ("Gender" filter, first in the column).
- Rows hidden before 25 Dec are not in the saved record, so they come back with the next full scrape, not with a rebuild.

## Stitching, items, closure, fabric by part (B, 25 Dec)
- New attr groups: `stitch`, `items`, `closure`, `topfab`, `botfab`, `dupfab`. `fabric` (label "Fabric") stays only on Sarees, Dresses, Dupattas, Fabrics.
- Stitched garments default to "Ready to wear" (not Sarees/Lehengas). Co-ord sets default to 2 items, single garments to 1. Closure and part fabrics are never guessed.
- Details stated only in descriptions arrive with the next full scrape (`desc_attrs`), not with a rebuild.

## Luxe section (C, 25 Dec) – chat A builds the page
Garima's decisions: Luxe = designer labels + a price floor; Luxe products show ONLY in Luxe; chat A builds the page.
- Data (C, done): `scraper.py` writes `docs/luxe.json` + `docs/luxe-first.json`, same compact format as products.json (`parseCompact` reads it).
  Rule: `LUXE_SOURCES` (25 labels) or price at/above the category floor in `LUXE_MIN_PRICE`
  (Garima: kurtas and kurta sets Rs 25,000, sarees Rs 1,00,000, lehengas Rs 3,00,000; other categories by label only).
- Page (A): `#/luxe` route + a Luxe link in the header; load luxe-first.json, then luxe.json, only when Luxe is opened.
  The Shop grid and filters should work on the Luxe list while Luxe is open and go back to the main list on leaving.
- 25 Dec: Luxe page is live (#/luxe, header tab) and `LUXE_SEPARATE` is now True: Luxe products show only in Luxe.
- (was) `LUXE_SEPARATE` False, so designer pieces stayed on the main pages. Set it to True only once the Luxe page is live.
  Before that, check what reads products.json only: brand pages, compare, similar styles, and golive.py's landing pages.
- Preview first, then ask Garima before going live.

## Category clean-up (C, 25 Dec, from Garima's cheapest-first check)
- New category "Unstitched suits": unstitched suits, dress material, kurta material (`is_unstitched`). Semi-stitched stays in its garment category.
  Listed in CATEGORIES, CATEGORY_ORDER (core.js) and HOME_CATS (layout.js), live and preview.
- Off the site: baby care and the whole "Oh Baby" infant line, slips, perfume, test listings, add-on services, gift wrap (`_NOT_PRODUCT`, `_BABY_CARE`, `_slip_only`).
- Nalli items tagged "International" (London / Dallas stock) are dropped: dollar prices showed as rupees.
- "3 piece" alone no longer means kurta set. A sure photo (>= 90%) of jewellery, footwear or home goods beats noisy tags when the title names no garment (`photo_says_not_clothes`).
- Quick check after any rule change: sort each category by price, low to high, and read the first 10.
- The photo check now acts, not just reports (`item_from_type_or_photo`): brand type naming jewellery/bags/footwear, or a sure photo that agrees
  with an item word in the title/type, overrides the title rule. The photo alone never moves a garment (it reads blouses as innerwear, folded sarees as bags).
- GARIMA'S RULE (told before, repeated 25 Dec): the photo check must ACT, never only report. Its flags get fixed in the rules or in the data the same day.
  Flags left after 25 Dec are photo mistakes (dupattas on models read as kurta sets, skirts as tops): on 8,000 disagreements the title rules beat the photo on every pair.
- "Other" is emptied by `place_other`: clothes sorted (polos, frocks, pavadais...), furniture / food / stationery / services hidden. Swimwear and activewear stay on the site, in Other (Garima, 25 Dec: do not hide).
- Category pages show women, men and kids together by default (Garima, 25 Dec: no women-only default).

## Fabrics + unstitched suits merged; Accessories clean-up (B, 25 Dec, Garima)
- One category "Fabrics & unstitched suits". Type filter (`utype`) keeps Unstitched suits / Fabrics apart. Old ?cat=Fabrics links still work (core.js).
- "Tie & Dye", "Side Tie", "Safa Skirt Set", "... with Belt" are clothes: necktie/turban words only count when no garment is named (`_no_name_words`, `accessory_is_clothing`).
- Accessories tile photo: always a hair accessory or belt (`tileOk` in layout.js).

## App (E, 25 Dec)
E. App (Android + iPhone) - one codebase: the app IS this website, so a normal deploy updates both.
   Files: docs/manifest.webmanifest, docs/sw.js, docs/js/app.js, docs/icons/, "App layer" block in css/golive.css,
   app_head()/asset_links() in golive.py (adds the tags to every page), android_app in site_config.json.
   sw.js is network first: saved copies are used only offline. A new css/js file on the home page must be added to SHELL in sw.js.
   Option 1 (built 24 Dec): installable web app; Play Store = thin wrapper (Trusted Web Activity) that opens saubag.in.
   Option 2 (planned): Capacitor shell (Android + iPhone) with docs/ bundled inside and data read from saubag.in.
   Not server.url: Capacitor says it is not for production.
   Fixed 25 Dec: phones used to load every product (767 MB memory, 30 s). See "Product data in small files".

## Analytics (E, 25 Dec)
- GA4 property "saubag.in" belongs to office@saubag.in (not the personal Gmail accounts). ID is in site_config.json; the website and the app share it.
- Events are in docs/js/app.js: app_open, app_installed, view_item_list (category/brand/craft opened), search, filter_<name>, sort_used, compare_open, select_item (click to a brand).
  Never send names, phone numbers or emails to it (matters once D's logins exist).

## Publishing speed (A, 25 Dec)
- `refresh.yml` keeps a saved build of the site data, keyed by a fingerprint of `scraper.py` + `data/`.
  A push that changes neither (design, text, HANDOFF) reuses it; any change to them rebuilds as before (~15 min).
- So push design changes separately from `scraper.py`/`data/` changes. If `scraper.py` ever reads a new input outside
  `data/`, add that file to both `git ls-files -s` lines in `refresh.yml`, or pushes will reuse old data.

## Product data in small files (E, 25 Dec) - read before touching core.js, filters.js or layout.js
- golive.py calls split_data.py: docs/products.json is still built and used by golive.py / image_check.py, but it is NOT published.
  Phones load d/<version>/in.json (codes for filters, counts, sort) and fetch names, links and photos in batches of 100 for what's on screen.
- In core.js a product is a Style. Reading .title / .url / .image / .vers of one not on screen gives a blank and queues a download, so never read
  those four in a loop over ALL. Test other fields first (see pickImg), use findUrl(url) to find a style, drawHome() instead of renderHome().
- Search matches any part of a word, as before (word files wi/ and wo/). Luxe still loads luxe.json whole, only when Luxe opens.
- Local docs/ without d/ still works from products.json. To test the real thing: python3 golive.py, then serve _site/.
- docs/preview works with this. docs/preview-b/filters.js is an old copy of filters.js and does not: copy docs/js/filters.js over it before using it.

