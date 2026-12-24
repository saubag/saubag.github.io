"""Train our own photo classifier on top of the free CLIP fingerprints (data/emb, from image_check.py).

Labels come for free from titles that leave no doubt ("Saree", "Kurta Set with Dupatta", "Night Suit", "Blouse").
Trains a small softmax classifier (512 -> classes) with numpy, tests it on 20% held back, and writes
  data/photo_model.npz          weights, bias, class names, and per-class precision at each confidence
  data/photo_model_report.md    accuracy per class, and how often photo and text rules disagree
The scraper only lets the photo decide for a class whose tested precision is >= 97% (see scraper.py).
Run on GitHub after image_check.py: python train_photo.py
"""
import gzip, json, re, sys
import numpy as np

EMB_DIR = "data/emb"
# class -> (category it means, title pattern that leaves no doubt, title pattern that rules it out)
CLASSES = {
    "Saree": ("Sarees", r"\bsar(ee|i)s?\b", r"blouse|petticoat|fall|shapewear|lehenga|dupatta"),
    "Saree blouse": ("Tops & shirts", r"\bblouse\b", r"\bsar(ee|i)s?\b(?!\s+blouse)|piece|fabric|material"),
    "Lehenga": ("Lehengas", r"\blehenga", r"skirt\b(?!.*lehenga)|blouse piece"),
    "Kurta set": ("Kurta sets", r"\bkurt[ai]s?\b.*\b(sets?|suits?|with\s+(pants?|palazzos?|pyjamas?|dupatta|sharara|salwar))\b|\bsalwar\s+suits?\b",
                  r"night|lounge|co-?ord"),
    "Kurta": ("Kurtas", r"\bkurt[ai]s?\b", r"\bsets?\b|suits?|with|&|\band\b|pants?|palazzo|pyjama|dupatta|sharara|salwar"),
    "Co-ord set": ("Co-ord sets", r"\bco-?ords?\b", r"kurta|dupatta|night|lounge"),
    "Dress": ("Dresses", r"\b(dress|gown|maxi|midi)\b", r"material|night|kurta|lehenga"),
    "Top": ("Tops & shirts", r"\b(top|shirt|tunic|tee|t-shirt)s?\b", r"kurta|set|co-?ord|night|dress"),
    "Pants": ("Pants", r"\b(pants?|palazzos?|trousers?|sharara|salwar|churidar|leggings)\b", r"kurta|set|co-?ord|top|night|suit"),
    "Skirt": ("Skirts", r"\bskirts?\b", r"set|co-?ord|top|lehenga|blouse"),
    "Jacket": ("Jackets & overlays", r"\b(jacket|shrug|cape|overlay|waistcoat|bandi)s?\b", r"set|kurta|co-?ord"),
    "Nightwear": ("Nightwear & loungewear", r"\bnight\s?(suit|dress|wear|gown)|\bnight(y|ie)\b|pyjama\s?(set|suit)|lounge\s?(set|wear)", r"kurta"),
    "Dupatta": ("Dupattas", r"\b(dupatta|stole|shawl|odhni|chunni)s?\b", r"kurta|suit|set|saree|lehenga"),
    "Fabric": ("Fabrics", r"\b(fabric|by\s+the\s+met(er|re)|per\s+met(er|re)|running)\b", r"kurta|suit|saree|dupatta"),
}


def load():
    keys = json.load(open(f"{EMB_DIR}/keys.json"))
    X = np.load(f"{EMB_DIR}/emb.npy").astype(np.float32)
    rows = json.load(gzip.open("data/listings.json.gz", "rt"))
    rows = rows if isinstance(rows, list) else list(rows.values())
    key = lambda u: re.sub(r"^https?:", "", u or "").split("?")[0]
    pos = {key(k): i for i, k in enumerate(keys)}
    return X, rows, pos, key


def sure_label(title):
    t = title or ""
    hits = [c for c, (_, yes, no) in CLASSES.items() if re.search(yes, t, re.I) and not re.search(no, t, re.I)]
    return hits[0] if len(hits) == 1 else None


def train(X, y, k, epochs=60, lr=0.5, wd=1e-4):
    W = np.zeros((X.shape[1], k), np.float32); b = np.zeros(k, np.float32)
    w_cls = len(y) / (k * np.bincount(y, minlength=k).clip(1))  # balance classes
    rng = np.random.default_rng(0)
    for _ in range(epochs):
        for i in np.array_split(rng.permutation(len(y)), max(1, len(y) // 512)):
            z = X[i] @ W * 20 + b
            p = np.exp(z - z.max(1, keepdims=True)); p /= p.sum(1, keepdims=True)
            p[np.arange(len(i)), y[i]] -= 1
            p *= w_cls[y[i]][:, None]
            W -= lr * (X[i].T @ p * 20 / len(i) + wd * W); b -= lr * p.mean(0)
    return W, b


def main():
    X, rows, pos, key = load()
    names = list(CLASSES)
    idx, y, used = [], [], set()
    for r in rows:
        i = pos.get(key(r.get("image")))
        c = sure_label(r.get("title"))
        if i is None or c is None or i in used:
            continue
        used.add(i); idx.append(i); y.append(names.index(c))
    idx, y = np.array(idx), np.array(y)
    if len(y) < 2000:
        sys.exit(f"only {len(y)} labelled photos with fingerprints so far; wait for more image-check runs")
    rng = np.random.default_rng(1); perm = rng.permutation(len(y)); cut = int(len(y) * 0.8)
    tr, te = perm[:cut], perm[cut:]
    W, b = train(X[idx[tr]], y[tr], len(names))
    z = X[idx[te]] @ W * 20 + b
    p = np.exp(z - z.max(1, keepdims=True)); p /= p.sum(1, keepdims=True)
    pred, conf = p.argmax(1), p.max(1)
    lines = [f"# Photo model ({len(tr):,} training photos, {len(te):,} test photos)", "",
             "| Class | Test photos | Precision (all) | Precision at >= 0.9 conf | Share of its photos >= 0.9 |", "|---|---|---|---|---|"]
    prec90 = {}
    for k, n in enumerate(names):
        m = pred == k
        hi = m & (conf >= 0.9)
        pa = (y[te][m] == k).mean() if m.any() else 0
        ph = (y[te][hi] == k).mean() if hi.any() else 0
        prec90[n] = float(ph)
        lines.append(f"| {n} | {(y[te] == k).sum():,} | {pa:.1%} | {ph:.1%} | {hi.sum() / max(1, m.sum()):.0%} |")
    lines += ["", f"Overall accuracy: {(pred == y[te]).mean():.1%}"]
    np.savez("data/photo_model.npz", W=W, b=b, names=np.array(names),
             cats=np.array([CLASSES[n][0] for n in names]), prec90=np.array([prec90[n] for n in names]))
    open("data/photo_model_report.md", "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
