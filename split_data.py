"""Cut docs/products.json into small files for phones (workstream E). Called by golive.py; writes only into _site/.

  d/now.json              {"v": version, "n": in-stock styles, "o": out-of-stock styles}
  d/<v>/in.json, out.json what filters, counts and sorting need for every style (no names, links, photos)
  d/<v>/i|o/<cat>-<k>.json  names, links, photos and colour versions, BLOCK styles per file, in site order within a category
  d/<v>/wi|wo/<ab>.json   search: words in product names starting with "ab" -> styles; all.json: every word (one-letter searches)
  d/<v>/u/<00-ff>.json    product link -> style (keeps Compare picks after a refresh)

The version changes only when the data does, so phones keep their saved copy across design-only deploys.
core.js reads these; without them (local docs/) it falls back to products.json.
"""
import hashlib
import json
import os
import re
import zlib
from collections import Counter, defaultdict

BLOCK = 100


def dump(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def words(s):
    """Search words: the same rules as words() in docs/js/core.js."""
    s = re.sub(r"['’]", "", s.lower())
    s = re.sub(r"\bt[\s-]shirt", "tshirt", re.sub(r"\bco[\s-]?ord", "coord", s))
    return re.findall(r"[^\W_]+", s)


def ids_by_use(keys):
    return {k: i for i, (k, _) in enumerate(Counter(keys).most_common())}


def index(d, rows):
    combo = [(r[1], *r[10]) for r in rows]                                # category + details, shared by many styles
    # main colour first, then the other versions a shopper can buy (all of them once everything is sold out)
    cols = [(r[6], *sorted({v[0] for v in r[11] if v[3] or r[8] != 1} - {r[6]})) for r in rows]
    ci, li = ids_by_use(combo), ids_by_use(cols)
    return {"combos": list(ci), "cols": list(li), "s": [r[0] for r in rows], "p": [r[4] for r in rows],
            "m": [r[5] or 0 for r in rows], "z": [r[7] for r in rows], "a": [ci[c] for c in combo], "c": [li[c] for c in cols]}


def build(d, out, luxe=0):
    rows_in, rows_out = [r for r in d["p"] if r[8] == 1], [r for r in d["p"] if r[8] != 1]
    head = {k: v for k, v in d.items() if k not in ("p", "updated")}
    files = {"in.json": dump({**head, **index(d, rows_in)}), "out.json": dump({**head, **index(d, rows_out)})}
    attr_words = [set(words(a.split(":", 1)[1])) for a in d["attrs"]]
    links = defaultdict(dict)
    for side, rows, base in (("i", rows_in, 0), ("o", rows_out, len(rows_in))):
        by_cat, words_ = defaultdict(list), defaultdict(lambda: defaultdict(list))
        for k, r in enumerate(rows):
            by_cat[r[1]].append([r[2], r[3], r[9] or "", r[11] or 0])
            src = d["sources"][r[0]]
            # words already in the brand, category, colour or details are matched from in.json, so they aren't stored again
            known = set(words(f'{src["n"]} {d["cats"][r[1]]} {d["colours"][r[6]]}')).union(*(attr_words[a] for a in r[10]))
            for w in set(words(r[2])) - known:
                words_[w[:2] if re.fullmatch("[a-z0-9]{2}", w[:2]) else "_"][w].append(k)
            url = r[3] if r[3].startswith("http") else src["b"] + r[3]
            h = zlib.crc32(url.encode())
            links[f"{h & 255:02x}"][str(h)] = base + k
        for c, items in by_cat.items():
            for k in range(0, len(items), BLOCK):
                files[f"{side}/{c}-{k // BLOCK}.json"] = dump(items[k:k + BLOCK])
        every = {}
        for key, ws in words_.items():
            part = {w: [b - a for a, b in zip([0] + v, v)] for w, v in ws.items()}
            files[f"w{side}/{key}.json"] = dump(part)
            every.update(part)
        files[f"w{side}/all.json"] = dump(every)
    for key, v in links.items():
        files[f"u/{key}.json"] = dump(v)
    h = hashlib.sha256()
    for name in sorted(files):
        h.update(name.encode()); h.update(files[name].encode())
    v = h.hexdigest()[:10]
    for name, text in files.items():
        path = os.path.join(out, "d", v, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    with open(os.path.join(out, "d", "now.json"), "w") as fh:
        fh.write(dump({"v": v, "n": len(rows_in), "o": len(rows_out), "lx": luxe, "updated": d.get("updated", "")}))
    return len(files)
