#!/usr/bin/env python3
"""build_unified.py - one SQLite backup DB with every checked 3L/4L/5L name (all stage columns + derived fields).
usage: build_unified.py OUT.db  (paths below are server A's layout; sources opened read-only)"""
import sqlite3, json, os, sys, csv, hashlib, datetime
H = os.path.expanduser("~"); BK = f"{H}/forsale/data/backup-2026-10-27"; OUT = sys.argv[1]
if os.path.exists(OUT): sys.exit("exists: " + OUT)
RATES = {"USD": 1.0, "EUR": 1.1188, "GBP": 1.3348}
POOL = ("marketplace", "parking", "investor_portfolio")
SRC = [  # (file, length, server, batch rule)
    (f"{BK}/A-forsale3-final-20261027.db", 3, "A", f"{H}/forsale3/data/candidates_3L.db"),
    (f"{BK}/A-forsale4-final-20261027.db", 4, "A", None),
    (f"{BK}/A-forsale5-final-20261027.db", 5, "A", f"{H}/forsale5/data/candidates_5L.db"),
    (f"{BK}/fromB/B-forsale5-final-20261027.db", 5, "B", f"{H}/forsale5/data/candidates_5L.db")]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def shape_of(n): return "".join("V" if ch in "aeiou" else ("Y" if ch == "y" else "C") for ch in n)
def iso(x):
    if not x: return None
    x = str(x).strip().upper(); return {"$": "USD", "US$": "USD", "€": "EUR", "£": "GBP"}.get(x, x)
def num(p):
    try: return float(str(p).replace(",", "").strip())
    except Exception: return None
cls = {}
for r in json.load(open(f"{H}/forsale/ns_rules.json"))["rules"]: cls.setdefault(r["provider"], r["class"])
gap = {r["name"]: r for r in csv.DictReader(open(f"{H}/forsale/data/candidates_4L_gap.csv"))}
o = sqlite3.connect(OUT); o.execute("PRAGMA journal_mode=OFF"); o.execute("PRAGMA synchronous=OFF")
cols = None; shape_check = {}
for path, L, srv, cands in SRC:
    s = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    sc = [r[1] for r in s.execute("PRAGMA table_info(names)")]
    if cols is None:
        cols = sc
        o.execute("CREATE TABLE names(" + ", ".join(f'"{c}"' + (" TEXT PRIMARY KEY" if c == "name" else "") for c in cols) +
                  ", length INT, server TEXT, source_file TEXT, batch_tag TEXT, shape TEXT, set4_part TEXT, cand_ord INT, ns_class TEXT,"
                  " evidence TEXT, purchasable INT, cf_free INT, best_currency TEXT, price_usd REAL, export_tag TEXT)")
    assert sc == cols, (path, sc)
    kd = {}
    if cands:
        k = sqlite3.connect(f"file:{cands}?mode=ro", uri=True)
        kd = {r[0]: r[1:] for r in k.execute("SELECT name, shape, set4_part, ord FROM candidates")}
    tag = {3: "3L-2026-10-26", 5: "5L-2026-10-26"}.get(L)
    batch = []; n = 0
    for r in s.execute("SELECT * FROM names"):
        d = dict(zip(cols, r)); nm = d["name"]
        if L == 4:
            g = gap.get(nm)
            bt = "4L-gap-2026-10-26" if d["source_db"] == "gap-ccvc-2026-10-26" else "4L-original"
            if g: shp, s4, od = g["shape"], g["set4_part"], int(g["ord"])
            else: shp, s4, od = shape_of(nm), None, None
            et = "4L-gap-2026-10-26" if bt == "4L-gap-2026-10-26" else "4L-original"
        else:
            shp, s4, od = kd.get(nm, (None, None, None)); bt = et = tag
        if shp is not None: shape_check[L] = shape_check.get(L, [0, 0]); shape_check[L][0] += 1; shape_check[L][1] += shp != shape_of(nm)
        k = cls.get(d["dns_parking_provider"])
        ev = "sale_page" if d["lp_for_sale"] == 1 else ("nameserver" if k in POOL else None)
        free = 1 if d["cf_registrable"] == 1 else 0
        cur = pu = None
        if ev and d["best_price"] not in (None, ""):
            cur = iso({"lp": d["lp_currency"], "gd": d["gd_currency"] or "USD", "cf": d["cf_currency"]}.get(d["best_source"]))
            v = num(d["best_price"]); pu = round(v * RATES[cur], 2) if (v is not None and cur in RATES) else None
        batch.append(list(r) + [L, srv, os.path.basename(path), bt, shp, s4, od, k, ev, 1 if ev else 0, free, cur, pu, et if (ev or free) else None])
        n += 1
        if len(batch) >= 50000: o.executemany(f"INSERT INTO names VALUES({','.join('?' * (len(cols) + 14))})", batch); batch = []
    o.executemany(f"INSERT INTO names VALUES({','.join('?' * (len(cols) + 14))})", batch); o.commit()
    print(path, n, flush=True)
for ix in ("length", "purchasable", "cf_free", "evidence", "batch_tag", "shape"): o.execute(f"CREATE INDEX ix_{ix} ON names({ix})")
counts = {str(L): dict(zip(("rows", "purchasable", "sale_page", "nameserver", "priced", "price_usd", "free", "both"),
          o.execute("SELECT count(*), sum(purchasable), sum(evidence='sale_page'), sum(evidence='nameserver'), sum(purchasable AND best_price IS NOT NULL AND best_price<>''),"
                    " sum(price_usd IS NOT NULL), sum(cf_free), sum(purchasable AND cf_free) FROM names WHERE length=?", (L,)).fetchone())) for L in (3, 4, 5)}
counts["4_by_batch"] = {b: dict(zip(("rows", "purchasable", "free"), r)) for b, *r in o.execute("SELECT batch_tag, count(*), sum(purchasable), sum(cf_free) FROM names WHERE length=4 GROUP BY 1")}
counts["total"] = o.execute("SELECT count(*) FROM names").fetchone()[0]
meta = {"built_at": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=4))).isoformat(timespec="seconds"),
        "sources": {os.path.basename(p): sha(p) for p, *_ in SRC}, "rates": RATES,
        "rates_note": "ECB reference 2026-10-26: 1 EUR=1.1188 USD, 1 GBP=1.1188/0.83820=1.3348 USD (prod 4L import used 1.16/1.34)",
        "rules": "purchasable = lp_for_sale=1 (sale_page) OR ns_rules class in marketplace/parking/investor_portfolio (nameserver); cf_free = cf_registrable=1",
        "shape_rule_check_vs_candidates": shape_check,
        "notes": "4L-original rows: shape computed (a/e/i/o/u=V, y=Y, else C; rule verified against 3L/5L/4L-gap candidates), set4_part and cand_ord NULL.",
        "counts": counts}
o.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
o.executemany("INSERT INTO meta VALUES(?,?)", [(k, json.dumps(v)) for k, v in meta.items()]); o.commit()
meta["integrity"] = o.execute("PRAGMA integrity_check").fetchone()[0]
meta["distinct_names"] = o.execute("SELECT count(DISTINCT name) FROM names").fetchone()[0]
o.close(); meta["sha256"] = sha(OUT); meta["bytes"] = os.path.getsize(OUT)
print(json.dumps(meta, indent=1))
