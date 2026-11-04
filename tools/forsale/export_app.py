#!/usr/bin/env python3
"""export_app.py - export the app dataset (for-sale pool) and the registrable (free) list from a fspipe DB.

Pool = lp_for_sale=1 OR the nameserver provider's class (ns_rules.json) is marketplace / parking / investor_portfolio.
  evidence = 'sale_page'  when lp_for_sale=1 (the landing page says it is for sale)
             'nameserver' when it is in the pool only through its NS class
Columns (app_export_purchasable schema + multi-length additions):
  name, set_1..set_5 flags, lp_marketplace, lp_price, lp_currency, lp_url, dns_parking_provider, dns_ns_class,
  best_price, best_source, evidence, length, import_tag, best_currency, price_usd
best_currency = currency of best_price (lp_currency / gd_currency / cf_currency by best_source), normalised to ISO.
price_usd = best_price converted with FIXED basic rates (not live): USD 1.0, EUR 1.08, GBP 1.27; any other currency -> NULL.
Free list (--free-out): cf_registrable=1 names with Cloudflare registration/renewal cost.
Writes <out>.csv, <out>.db (table app_names, PRIMARY KEY name), <out>.manifest.json; and <free-out>.csv/.manifest.json.

Usage (inside the image):
  docker run --rm -v ~/forsale/data:/data -v ~/forsale:/w --entrypoint python fspipe:local /w/export_app.py \
     --db /data/forsale.db --out /data/app_export_4L-gap-2026-10-26 --length 4 --tag 4L-gap-2026-10-26 \
     --where "source_db='gap-ccvc-2026-10-26'" --free-out /data/registrable_4L-gap-2026-10-26
  (no --length/--tag/--where -> the original 4L export, same rows as before)
"""
import argparse, csv, json, os, sqlite3, hashlib, datetime
RATES = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27}; RATES_NOTE = "fixed basic rates set 2026-10-26: 1 EUR=1.08 USD, 1 GBP=1.27 USD; others NULL"
ap = argparse.ArgumentParser()
ap.add_argument("--db", default="/data/forsale.db"); ap.add_argument("--rules", default="/app/ns_rules.json")
ap.add_argument("--out", default="/data/app_export_purchasable"); ap.add_argument("--length", type=int)
ap.add_argument("--tag"); ap.add_argument("--where", default=""); ap.add_argument("--free-out"); a = ap.parse_args()
cls = {}
for r in json.load(open(a.rules))["rules"]: cls.setdefault(r["provider"], r["class"])
POOL = ("marketplace", "parking", "investor_portfolio")
def iso(x):
    if not x: return None
    x = str(x).strip().upper()
    return {"$": "USD", "US$": "USD", "USD": "USD", "€": "EUR", "EUR": "EUR", "£": "GBP", "GBP": "GBP"}.get(x, x)
def num(p):
    try: return float(str(p).replace(",", "").strip())
    except Exception: return None
c = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
W = (" WHERE " + a.where) if a.where else ""
SETS = ["set_1_loose", "set_2_persian", "set_3_persian_wider_endings", "set_4_recovered", "set_5_multivowel"]
src = ["name"] + SETS + ["lp_marketplace", "lp_price", "lp_currency", "lp_url", "dns_parking_provider", "best_price", "best_source", "lp_for_sale",
       "gd_currency", "cf_currency", "cf_registrable", "cf_reg_cost", "cf_renew_cost", "cf_tier", "dns_has_ns"]
rows, free = [], []
for r in c.execute(f"SELECT {','.join(src)} FROM names{W} ORDER BY ord"):
    d = dict(zip(src, r)); k = cls.get(d["dns_parking_provider"])
    if d["cf_registrable"] == 1:
        free.append({"name": d["name"], "length": a.length or len(d["name"]), "cf_reg_cost": d["cf_reg_cost"], "cf_renew_cost": d["cf_renew_cost"],
                     "cf_currency": d["cf_currency"], "cf_tier": d["cf_tier"], "import_tag": a.tag})
    if d["lp_for_sale"] == 1: ev = "sale_page"
    elif k in POOL: ev = "nameserver"
    else: continue
    bs = d["best_source"]; cur = iso({"lp": d["lp_currency"], "gd": d["gd_currency"], "cf": d["cf_currency"]}.get(bs)) if d["best_price"] is not None else None
    v = num(d["best_price"]); pu = round(v * RATES[cur], 2) if (v is not None and cur in RATES) else None
    d.update(dns_ns_class=k, evidence=ev, length=a.length or len(d["name"]), import_tag=a.tag, best_currency=cur, price_usd=pu); rows.append(d)
cols = ["name"] + SETS + ["lp_marketplace", "lp_price", "lp_currency", "lp_url", "dns_parking_provider", "dns_ns_class", "best_price", "best_source", "evidence",
        "length", "import_tag", "best_currency", "price_usd"]
with open(a.out + ".csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
if os.path.exists(a.out + ".db"): os.remove(a.out + ".db")
o = sqlite3.connect(a.out + ".db")
o.execute("CREATE TABLE app_names(name TEXT PRIMARY KEY, " + ", ".join(f"{s} INT" for s in SETS) +
          ", lp_marketplace TEXT, lp_price TEXT, lp_currency TEXT, lp_url TEXT, dns_parking_provider TEXT, dns_ns_class TEXT, best_price TEXT, best_source TEXT, evidence TEXT,"
          " length INT, import_tag TEXT, best_currency TEXT, price_usd REAL)")
o.executemany(f"INSERT INTO app_names VALUES({','.join('?'*len(cols))})", [[d[k] for k in cols] for d in rows])
o.execute("CREATE INDEX ix_app_evidence ON app_names(evidence)"); o.commit()
def cnt(key): 
    z = {}
    for d in rows: z[str(d[key])] = z.get(str(d[key]), 0) + 1
    return z
sh = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
man = {"tag": a.tag, "length": a.length, "db": a.db, "where": a.where, "at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
       "rows": len(rows), "by_evidence": cnt("evidence"), "by_best_currency": cnt("best_currency"),
       "price_usd_null_with_price": sum(1 for d in rows if d["best_price"] is not None and d["price_usd"] is None),
       "sets": {s: sum(1 for d in rows if d[s] == 1) for s in SETS}, "rates": RATES, "rates_note": RATES_NOTE,
       "integrity": o.execute("PRAGMA integrity_check").fetchone()[0], "sha256": {"csv": sh(a.out + ".csv"), "db": sh(a.out + ".db")}}
o.close(); json.dump(man, open(a.out + ".manifest.json", "w"), indent=1)
if a.free_out:
    fc = ["name", "length", "cf_reg_cost", "cf_renew_cost", "cf_currency", "cf_tier", "import_tag"]
    with open(a.free_out + ".csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fc); w.writeheader(); w.writerows(free)
    json.dump({"tag": a.tag, "rows": len(free), "sha256": sh(a.free_out + ".csv"), "note": "Cloudflare cf_registrable=1; admin-only, not for the voter pool"}, open(a.free_out + ".manifest.json", "w"), indent=1)
    man["free_rows"] = len(free)
print(json.dumps(man))