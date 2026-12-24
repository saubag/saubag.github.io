"""Train the photo check on our own catalogue and test it where it matters (25 Dec). One run, nothing stored but results.

Answer key: the BRAND's own label for the product (its product type, or Nicobar-style "Filterclass_" tags), never our title rules.
1. Disputed = in-stock clothing where the free photo check (data/image_checks.json.gz) and our title rules disagree.
2. Train: up to 1,500 brand-labelled photos per category (not disputed). Test: every disputed product that has a brand label.
3. On the disputed set, compare photo vs title rules against the brand label, per pair (rule said A, photo said B).
4. Write data/photo_fix.json {product url: category} ONLY for pairs where the photo beat the title rules
   (>= 30 test products and the photo right >= 90% of the time); scraper.py applies it.
   data/photo_train_report.md has the numbers.
"""
import gzip, json, random, re, sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np
sys.argv = sys.argv[:1]
import scraper as S
from image_check import fetch

CLOTHING = ["Kurta sets", "Kurtas", "Co-ord sets", "Dresses", "Tops & shirts", "Pants", "Skirts", "Lehengas", "Sarees",
            "Jackets & overlays", "Nightwear & loungewear", "Dupattas", "Fabrics"]
PHOTO_CAT = {"Kurta set": "Kurta sets", "Kurta": "Kurtas", "Saree": "Sarees", "Lehenga": "Lehengas", "Dress": "Dresses",
             "Co-ord set": "Co-ord sets", "Top": "Tops & shirts", "Bottom": "Pants", "Jacket": "Jackets & overlays",
             "Dupatta / stole": "Dupattas", "Fabric": "Fabrics"}
PER_CAT, MAX_TEST, MIN_TEST, MIN_RIGHT = 1500, 8000, 30, 0.90
key = lambda u: re.sub(r"^https?:", "", u or "").split("?")[0]


def brand_label(r):
    """The brand's own category: its product type, else its class tags. None if it doesn't say."""
    for text in (r.get("product_type"), " ".join(re.findall(r"(?i)filter\s?class[_:]([^|]+)", r.get("tags") or ""))):
        c = S._what(text or "")
        if c in CLOTHING:
            return c
    return None


def main():
    rows = json.load(gzip.open("data/listings.json.gz", "rt"))
    rows = rows if isinstance(rows, list) else list(rows.values())
    photo = {key(k): v for k, v in json.load(gzip.open("data/image_checks.json.gz", "rt")).items()}
    train, test, unl = defaultdict(list), [], []
    for r in rows:
        if not r.get("in_stock") or not r.get("image"):
            continue
        rule = S.classify(r["title"], r.get("product_type") or "", r.get("tags") or "")
        brand = brand_label(r)
        if rule not in CLOTHING:
            continue
        p = photo.get(key(r["image"]))
        pc = PHOTO_CAT.get(p[0]) if p and p[1] >= 0.6 else None
        item = {"url": r["url"], "image": r["image"], "rule": rule, "brand": brand, "title": r["title"]}
        if not brand:
            if pc and pc != rule:
                unl.append(item)  # disputed, brand doesn't say: the trained photo decides if its pair passed the test
            continue
        if pc and pc != rule:
            test.append(item)
        else:
            train[brand].append(item)
    random.seed(7)
    tr = [x for c in CLOTHING for x in random.sample(train[c], min(PER_CAT, len(train[c])))]
    test = random.sample(test, min(MAX_TEST, len(test)))  # keeps the run under an hour
    print(f"train {len(tr):,} photos, test (disputed, brand-labelled) {len(test):,}, disputed without label {len(unl):,}", flush=True)

    import torch, open_clip
    torch.set_num_threads(4)
    model, _, prep = open_clip.create_model_and_transforms("ViT-B-32", pretrained="laion2b_s34b_b79k")
    model.eval()

    def embed(items):
        out = {}
        with ThreadPoolExecutor(24) as ex:
            for i in range(0, len(items), 64):
                got = [(u, im) for u, im in ex.map(fetch, [x["image"] for x in items[i:i + 64]]) if im is not None]
                if got:
                    with torch.no_grad():
                        f = model.encode_image(torch.stack([prep(im) for _, im in got]))
                        f = (f / f.norm(dim=-1, keepdim=True)).numpy()
                    out.update({u: v for (u, _), v in zip(got, f)})
                if i % 3200 == 0:
                    print(f"  {i:,}/{len(items):,}", flush=True)
        return out

    E = embed(tr + test + unl)
    tr, test, unl = ([x for x in L if x["image"] in E] for L in (tr, test, unl))
    from sklearn.linear_model import LogisticRegression
    clf = LogisticRegression(max_iter=2000, C=2.0, class_weight="balanced")
    clf.fit(np.stack([E[x["image"]] for x in tr]), [x["brand"] for x in tr])
    pred = clf.predict(np.stack([E[x["image"]] for x in test])) if test else []

    pairs = defaultdict(lambda: Counter())
    for x, pc in zip(test, pred):
        x["photo"] = pc
        k = (x["rule"], pc)
        pairs[k]["n"] += 1
        pairs[k]["photo_right"] += pc == x["brand"]
        pairs[k]["rule_right"] += x["rule"] == x["brand"]
    allowed = {k for k, c in pairs.items() if k[0] != k[1] and c["n"] >= MIN_TEST
               and c["photo_right"] / c["n"] >= MIN_RIGHT and c["photo_right"] > c["rule_right"]}
    fix = {x["url"]: x["photo"] for x in test if (x["rule"], x["photo"]) in allowed and x["photo"] == x["brand"]}
    if unl:  # no brand label: the trained photo moves it only for a pair that passed the test
        for x, pc in zip(unl, clf.predict(np.stack([E[x["image"]] for x in unl]))):
            if (x["rule"], pc) in allowed:
                fix[x["url"]] = pc
    lines = [f"# Photo check trained on our catalogue ({len(tr):,} training photos)", "",
             f"Tested on {len(test):,} products where photo and title rules disagree, against the brand's own label.", "",
             "| Title rules said | Trained photo says | Products | Photo right | Title rules right | Photo allowed to move |",
             "|---|---|---|---|---|---|"]
    for k, c in sorted(pairs.items(), key=lambda kv: -kv[1]["n"]):
        if k[0] == k[1]:
            continue
        lines.append(f"| {k[0]} | {k[1]} | {c['n']} | {c['photo_right'] / c['n']:.0%} | {c['rule_right'] / c['n']:.0%} | "
                     f"{'yes' if k in allowed else 'no'} |")
    same = sum(c["n"] for k, c in pairs.items() if k[0] == k[1])
    lines += ["", f"Trained photo agrees with the title rules on {same:,} of the {len(test):,} disputed products.",
              f"Moves applied: {len(fix):,} (pairs marked yes only; brand-labelled ones where photo = brand label, "
              f"and products with no brand label where the trained photo says the same)."]
    open("data/photo_train_report.md", "w").write("\n".join(lines) + "\n")
    json.dump(fix, open("data/photo_fix.json", "w"), indent=0)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
