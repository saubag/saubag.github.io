# saubag – handoff notes (read this first)

Site: https://saubag.in/ (custom domain, from Dec 2026; saubag.github.io redirects there)  ·  Repo: saubag/saubag.github.io (main)
Moved 22 Nov 2026 from Garginjin/kurta-set (old site address garginjin.github.io/kurta-set no longer used).
Every chat: re-clone from saubag/saubag.github.io; old clones/remotes point at the old name.
Owner: Garima. Wants direct, list-format answers, tool-verified facts, no invented data.
Show a preview/mockup BEFORE changing the live site's look.

## How it works
- `scraper.py` – scrapes ~350 brands (Shopify /products.json, WooCommerce Store API, Zlaata HTML).
  Brand list = `SOURCES`. Adds categories, colours, sizes, Indian-wear attributes
  (work, print, fabric, shape, bottom, dupatta, neck, sleeve, occasion, stitching), groups colour versions.
- `.github/workflows/refresh.yml` – every 6 h (and manual; about 3 runs a day really happen): scrape → save the product record (see "Saved product record"),
  `data/brands.json` (logo + About text, weekly) → build `docs/products.json`, `docs/brands.json` → deploy Pages.
  A push runs `scraper.py --renormalise` only (no scraping, ~15 min; skipped when neither scraper.py nor data/ changed).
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
- Test locally: get the product record (command below), `python3 scraper.py --renormalise`, `python3 golive.py`, then serve `_site/`.
  Needs ~8 GB memory. For a design or text change you don't need any of this data: push and check saubag.in.

## Workstreams
A. Design/layout – LIVE 4 Nov: Garima's palette (bg #FFFBFA, card #FFF, banner #FFF3F1, main #AA1D5F, gold #E69B0F,
   arch #3C05A3, text #24121A, soft #66505A, lines #E3D8F8; Cormorant Garamond + Manrope). Colours are the 9 vars at the top of
   `css/site.css`; the rest derive from them. The Diwali banner is gone; its unused styles were removed 25 Dec.
   Design previews go in `docs/preview/` (own site.css + layout.js; uses the live ../js/core.js since 25 Dec, so don't copy core.js back in; noindex) before changing live files.
B. Filters/search UX – filters in `compute()`/`renderAttrs()`; Similar styles in `similar()`; search: see "Central fix batch".
   TODO (Garima, 22 Nov, asked in chat A): every Shop filter must look like the Category filter – a collapsible
   dropdown (`<details class="fs" data-g=…><summary>Name <span class="sel">…</span> chevron</summary><fieldset class="fbody">…`).
   Applies to ALL groups (brand, price, colour, size, craft, fabric, occasion, discount and every attribute group).
   Closed by default except Category; summary shows the selected count/value; same spacing, chevron and font as Category.
   She finds the current filter look "horrible". Build it in a preview first, then ask her before going live.
   23 Nov (B): built in docs/preview-b (https://saubag.github.io/preview-b/): every section closed except Category,
   summary shows the picked value (one) or "N selected" (several), incl. Price/Discount labels. Waiting for Garima's OK;
   DON'T copy docs/preview-b/filters.js over the live file: it is an old copy without Gender, stitching, part fabrics and the small data files.
   Removed brands: Style Union, Hunar Hatti (REMOVED_SOURCES). Men's and kids' wear are shown, see "Gender".
   Crafts: fixed ids in CRAFT_RULES (scraper.py); every clothing style gets 1+ crafts or exactly one bucket
   (Embroidered/Printed/Solid/Not specified). Title + type first, description only if the title names none.
   No brand tags, no brand-wide defaults (Garima: check every style). "Bandhani print" etc. -> Printed (other).
   Hand fixes: data/craft_overrides.json. Write-ups: data/crafts.json (casual, <=100 words, sourced) -> docs/crafts.json.
   Craft pages = #/shop?a=craft:<Name>; craft pages need 20+ in-stock styles.
   22 Nov: product identification rewritten (_what() in scraper.py): blocks first (Innerwear, Home & gifts: hidden via
   EXCLUDED_CATEGORIES; men's and kids' garments: gender), then category from garment words (saree add-ons, saree blouses,
   multipacks, kurta set = kurta/suit + bottom/dupatta or dress material, co-ord = top + bottom, no kurta).
   Kids: "kidswear" word, brand tags (kids-only, Boys, or kids-tagged with no adult size) -> gender Kids.
   Hand fixes: data/category_overrides.json {url: category}. Per-brand "keep" regex in SOURCES (Sikh Accessories: whole shop, no kirpans or other blades).
   C: add brands by the section Garima sends (use "keep"), and check the new brand's category mix before it goes live.
   22 Nov CATEGORY NAMES (exact strings in products.json; A: use these in HOME_CATS / menus):
   "Kurta sets", "Co-ord sets", "Kurtas", "Dresses", "Tops & shirts", "Pants", "Skirts", "Lehengas", "Sarees",
   "Jackets & overlays", "Dupattas", "Fabrics & unstitched suits", "Footwear", "Jewellery", "Bags", "Nightwear & loungewear", "Accessories", "Other".
   "Bottoms" no longer exists (split into Pants / Skirts). Dupattas = dupattas, stoles, shawls, phulkari baghs.
   Bags = bags, potlis, clutches, wallets, pouches, slings, laptop sleeves. Accessories = hair, bows, neck warmers, belts, caps/hats, spectacle cases etc. Hidden: Innerwear, Home & gifts (incl. rakhis,
   beauty, decor, promo freebies, test listings). core.js CATEGORY_ORDER has all of them.
   17 Dec ACCESSORIES (C, scraper.py): Type (atype) split finer - Sunglasses, Spectacle cases & pouches, Spectacle chains &
   lanyards, Keychains, Bag charms, Socks & stockings, Gloves. New second-level groups, only on products of that Type:
   "hair" (Hair accessory: Scrunchies, Rubber bands & ties, Claw clips, Hair clips, Hairbands & headbands, Bows, Hair pins &
   bun sticks, Gajras & hair flowers, Parandis, Hair jewellery & chains), "belt" (Belt style), "hat" (Hat style).
   They reach the filter panel through groups_for / attr_labels in products.json; filters.js needs no change.
   Other -> placed by description first line ("cat:" in desc_attrs, from next scrape) then photo >= 90% (image check cache).
   Men by photo: data/image_gender.json.gz (man/woman/no person per photo); >= 85% man and title not "women" -> gender Men.
   Image check: image_check.py + .github/workflows/image-check.yml (free CLIP, daily) ->
   data/image_review.csv, data/image_check_summary.md.
   6 Nov: crafts only for CRAFT_CATEGORIES (Kurtas, Kurta sets, Sarees, Co-ord sets, Dresses, Tops & shirts, Lehengas).
   LIVE 4 Nov (Garima approved): craft pages, grouped Craft filter (replaces Work/Print groups), 36 home craft tiles.
   Home craft tiles are drawn once, in renderHome() (layout.js).
C. Going live – custom domain saubag.in (Hostinger suggested; needs 4 A records 185.199.108-111.153 + CNAME www,
   `docs/CNAME`, Enforce HTTPS), affiliate links in `site_config.json` (Cuelinks/vCommission/Shopify Collabs),
   About/privacy/disclosure/takedown pages, SEO pages + sitemap, analytics.
   Brands with no products (25 Dec): Koskii, Shobitam, Kalki Fashion, Aarke, Trendia, Ensemble, Aramya, Soch, Global Desi, Calmna, Gaatha,
   Gulbhahar, Odhni, Fabcurate, G3+, House of Mist.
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
- "Other" is emptied by `place_other`: clothes sorted (polos, frocks, pavadais...), services hidden. Furniture, decor and gift items that land here STAY VISIBLE in Other (Garima, 25 and 28 Dec: "don't hide them, put them in others"). Swimwear and activewear stay on the site, in Other (Garima, 25 Dec: do not hide).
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
- Search uses the word files wi/ and wo/ (rules: "Central fix batch"). Luxe still loads luxe.json whole, only when Luxe opens.
- Local docs/ without d/ still works from products.json. To test the real thing: python3 golive.py, then serve _site/.
- docs/preview works with this. docs/preview-b/filters.js is an old copy of filters.js and does not: copy docs/js/filters.js over it before using it.

## Central fix batch (25 Dec) - what changed and the rules that came out of it
- **One reset:** `resetFilters()` lives only in core.js and doesn't redraw. Opening any page starts with clean filters. Never give two files a function with the same name.
- **Search:** whole words, or the start of a word from 4 letters; "men" never finds "women". `words()` in core.js and split_data.py must stay the same.
- **Header** is drawn by `drawHeader()` on every page (not by Home). **Compare** saves the product details, so Shop and Luxe picks can be mixed.
- **Phones:** filters open full screen with "Show N styles" (`filterPanel()`); only the logo, search and tabs stay fixed.
- **Price and MRP** come from the same size: the cheapest one in stock. An MRP above 10x the price is ignored (`MRP_MAX_TIMES`).
- **Sizes:** shoes get "Shoe size" and men's pants "Waist (inches)", from `sizes_num`, filled by the next full refresh. Until then they show no sizes.
- **Brands not read for 7 days** show "Price last checked <date>" on every card (`old` in brands.json).
- **Category and gender** of one product are settled in `settle()`. Garima's decisions: blouse pieces go to Fabrics; "his & hers" sets have gender Women and Men;
  swimwear is always in Other. Adult sizes beat "girl" or "bib" in a name; "Kids" in a name beats the photo; a saree, gown or kurti is never Men on a tag or photo alone.

## Saved product record (25 Dec)
- `data/listings.json.gz` moves out of git into the GitHub release "product-data" (each refresh added 58 MB; the repo is 2.7 GB). The first refresh after this change
  creates the release and removes the file from git. Never delete that release: every build starts from it, and builds stop if it can't be read.
- To work on the data: `curl -L -o data/listings.json.gz https://github.com/saubag/saubag.github.io/releases/download/product-data/listings.json.gz`
- Clone with `git clone --depth 1`: the full history is the 2.7 GB.
- A refresh re-applies the rules if scraper.py or data/ changed while it was running, so it no longer publishes old categories over new ones.

## Google pages by occasion, colour, fabric and price (25 Dec, workstream C)
- golive.py builds /c/<category>/<colour|fabric|occasion|under-price>/ for 6 categories and /occasion/<name>/ (haldi, sangeet, bridal...). Lists: FIND_* at the top.
  A page is built only with 100+ in-stock styles from 8+ brands (occasion pages: 50+). They link from category pages and /brands/, and are in the sitemap.
- "Filter all" opens the shop with the same filters: route() in core.js accepts `colour=Red` and `price=u5000` (any "under" limit).
- Occasion pages match the product NAME only. "Mehendi" alone is a shade of green, so it needs a word like "wear" or "ceremony" after it.
## One word never decides (Garima, 25 Dec)
- A word in the name ("Bottle Green", "Cream", "Pen Kalamkari", "Amaranth", "Sandal", "Ring Motif", "Baby Pink") must not hide or move a product by itself.
  `not_home_after_all()` and `type_beats_word()` in scraper.py check the brand's own type and the photo first, for every category (clothes, fabric, footwear, jewellery, bags, accessories).
  Don't add colour or craft exceptions one at a time: extend those two functions.
- "Baby" means a child only next to a child's item, or when the brand's own type says baby (`_BABY`, `_BABY_TYPE`).
- Search: plurals match exactly ("pins" is not pink); test the list in the search section with real words after any change to `wordForms()` / `wantsExact()`.

## Luxe header (A, 25 Dec) - live
- The dark Luxe banner is gone (Garima's option 15): `renderLuxeHead()` in layout.js draws "Luxe" + a row of designers. Order and labels: `LUXE_ORDER`
  (a label shows only once it has in-stock Luxe styles; add new `LUXE_SOURCES` labels there too).
- **Home goods are shown, all in Other, with a Type filter** (Garima, 28 Dec: "show them with type included"). `otype` in scraper.py: Bed linen, Cushions, Kitchen & dining, Rakhis,
  Swimwear, Activewear... One type per product, first match wins; add a type there if "Others" grows. `park_in_other()` decides what is shown.
  Off the site: food, perfume and beauty (`eat_or_apply()`), baby care, innerwear, prayer items and kirpans of Sikh Accessories, and things nobody can buy (`_NOT_BUYABLE`), no price or photo.
- **Colour words never hide clothes** ("Noor Cream Flats", "Coffee Brown Kanchipuram Silk"): `colour_not_home()` reads the name again without the word.
- Products in Other come last in the default order (`write_site_data`), so "all styles" opens with clothes.
- **Refresh only some brands:** Actions > Refresh products > Run workflow > brands = "Fabindia, Tjori" (or `python scraper.py --brands "..."`). The rest keep their saved products.
- **Hidden products stay in the record** since 25 Dec (`"hidden": 1`), so a rule fix brings them back on the next build. Before, every refresh dropped them for good.

## Men's accessories, unisex, missing types (B, 25 Dec)
- `widen_gender`: ties, pocket squares, cufflinks and turbans are Men even if the brand never says so; "unisex" products show under Women and Men.
- New accessory types: ties, pocket squares, cufflinks, turbans, card holders, gift sets, phone cords, kaleeras, bindis. New jewellery types: nose pins, ear chains, watches, charms, brooches.
- If a Type filter's "Others" gets large, add the missing type in ATTR_RULES (atype / jtype / ntype).

## Shops sorted by their own sections (B, 25 Dec)
- Sikh Accessories names products "Tie Product ID: 132", so `_SECTIONS` in scraper.py maps the shop's sections to category + gender. Food, prayer items,
  utensils, beard care, kirpans and gatka gear are hidden. Use the same table for another shop whose names say little but whose sections are clear.
