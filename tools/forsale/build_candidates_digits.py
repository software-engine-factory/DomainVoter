#!/usr/bin/env python3
"""build_candidates_digits.py - candidate list of n-character .com labels that contain at least one digit.

Alphabet a-z + 0-9, no hyphen. Every label with at least one digit is kept, with no sound filter (pronunciation is
not a criterion here). Output has the same columns as build_candidates.py, so seed_multi.py, final_export.py and the
DomainVoter importer take it unchanged:
  name,length,set_1,set_2,set_3,set_4,set_5,set4_part,shape,ord
  set_* = 0 (the phonetic sets do not apply), set4_part = 'none', shape = L/D per character (e.g. LDL).

  python3 build_candidates_digits.py --length 3 --outdir DIR      # 36^3 - 26^3 = 29,080 names -> candidates_3D
  python3 build_candidates_digits.py --length 2 --all --outdir DIR   # all 36^2 = 1,296 (letters-only too) -> candidates_2C
Writes DIR/candidates_<n>D|<n>C.{csv,db,manifest.json}. Stdlib only.
"""
import argparse, csv, hashlib, itertools, json, os, sqlite3, string

ap = argparse.ArgumentParser(); ap.add_argument("--length", type=int, required=True); ap.add_argument("--outdir", required=True)
ap.add_argument("--all", action="store_true", help="keep letters-only labels too")
a = ap.parse_args(); n = a.length; os.makedirs(a.outdir, exist_ok=True)
tag = f"{n}C" if a.all else f"{n}D"; base = os.path.join(a.outdir, f"candidates_{tag}")
alpha = string.ascii_lowercase + string.digits
cols = ["name", "length", "set_1", "set_2", "set_3", "set_4", "set_5", "set4_part", "shape", "ord"]
rows = []
for t in itertools.product(alpha, repeat=n):
    name = "".join(t)
    if not a.all and not any(ch.isdigit() for ch in name): continue
    rows.append((name, n, 0, 0, 0, 0, 0, "none", "".join("D" if ch.isdigit() else "L" for ch in name), len(rows) + 1))
expected = 36 ** n if a.all else 36 ** n - 26 ** n
assert len(rows) == expected, (len(rows), expected)
assert len({r[0] for r in rows}) == len(rows)

with open(base + ".csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(cols); w.writerows(rows)
if os.path.exists(base + ".db"): os.remove(base + ".db")
c = sqlite3.connect(base + ".db")
c.execute("CREATE TABLE candidates(name TEXT PRIMARY KEY, length INT, set_1 INT, set_2 INT, set_3 INT, set_4 INT, set_5 INT,"
          " set4_part TEXT, shape TEXT, ord INT)")
c.executemany("INSERT INTO candidates VALUES (?,?,?,?,?,?,?,?,?,?)", rows); c.commit(); c.close()

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
shapes = {}
for r in rows: shapes[r[8]] = shapes.get(r[8], 0) + 1
m = {"tag": tag, "length": n, "rows": len(rows), "expected": (f"36^{n} = {expected}" if a.all else f"36^{n} - 26^{n} = {expected}"), "alphabet": "a-z0-9, no hyphen",
     "rule": ("all labels" if a.all else "at least one digit") + "; no sound filter; set_1..set_5 = 0", "by_shape": dict(sorted(shapes.items())),
     "csv_sha256": sha(base + ".csv"), "generator": "tools/forsale/build_candidates_digits.py"}
json.dump(m, open(base + ".manifest.json", "w"), indent=1)
print(json.dumps(m))
