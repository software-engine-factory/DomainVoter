#!/usr/bin/env python3
"""export_4l_rates.py - 4L price re-export with the unified ECB 2026-10-26 rates (EUR 1.1188, GBP 1.3348), tag 4L-rates-2026-10-28.
Source: frozen backup A-forsale4-final-20261027.db (read-only). Rows: only 4L purchasable names that have a price (best_price),
same app_names columns as final_export.py (3L/5L). Extra table/CSV price_changes = old price_usd (from the files DomainVoter
imported: app_export_purchasable_usd.db [EUR 1.16, GBP 1.34] and app_export_4L-gap-2026-10-26.db [EUR 1.08, GBP 1.27]) vs new.
NOT for automatic import: DomainVoter updates prices from it only if K approves."""
import sqlite3, json, os, csv, hashlib, datetime, sys
H = os.path.expanduser("~"); D = f"{H}/forsale/data"; OUT = sys.argv[1] if len(sys.argv) > 1 else D
SRC = f"{D}/backup-2026-10-27/A-forsale4-final-20261027.db"; TAG = "4L-rates-2026-10-28"
RATES = {"USD": 1.0, "EUR": 1.1188, "GBP": 1.3348}
SETS = ["set_1_loose", "set_2_persian", "set_3_persian_wider_endings", "set_4_recovered", "set_5_multivowel"]; POOL = ("marketplace", "parking", "investor_portfolio")
TZ = datetime.timezone(datetime.timedelta(hours=4))
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def iso(x):
    if not x: return None
    x = str(x).strip().upper(); return {"$": "USD", "US$": "USD", "€": "EUR", "£": "GBP"}.get(x, x)
def num(p):
    try: return float(str(p).replace(",", "").strip())
    except Exception: return None
def shape_of(n): return "".join("V" if ch in "aeiou" else ("Y" if ch == "y" else "C") for ch in n)
cls = {}
for r in json.load(open(f"{H}/forsale/ns_rules.json"))["rules"]: cls.setdefault(r["provider"], r["class"])
gap = {r["name"]: r for r in csv.DictReader(open(f"{D}/candidates_4L_gap.csv"))}
old = {}
for f in ("app_export_purchasable_usd.db", "app_export_4L-gap-2026-10-26.db"):
    o = sqlite3.connect(f"file:{D}/{f}?mode=ro", uri=True)
    for n, bp, pu in o.execute("SELECT name, best_price, price_usd FROM app_names"): old[n] = (bp, pu, f)
s = sqlite3.connect(f"file:{SRC}?mode=ro", uri=True); s.row_factory = sqlite3.Row
pcols = ["name"] + SETS + ["lp_marketplace", "lp_price", "lp_currency", "lp_url", "dns_parking_provider", "dns_ns_class", "best_price",
        "best_source", "evidence", "price_usd", "length", "shape", "set4_part", "import_tag", "best_currency"]
rows, ch = [], []; st = {"purchasable": 0, "priced": 0, "by_currency": {}, "not_in_old_files": 0, "best_price_differs_from_old_file": 0}
for d in s.execute("SELECT * FROM names WHERE length(name)=4 ORDER BY name"):
    k = cls.get(d["dns_parking_provider"]); ev = "sale_page" if d["lp_for_sale"] == 1 else ("nameserver" if k in POOL else None)
    if not ev: continue
    st["purchasable"] += 1
    if d["best_price"] in (None, ""): continue
    cur = iso({"lp": d["lp_currency"], "gd": None, "cf": d["cf_currency"]}.get(d["best_source"]))
    v = num(d["best_price"]); pu = round(v * RATES[cur], 2) if (v is not None and cur in RATES) else None
    g = gap.get(d["name"]); isgap = d["source_db"] == "gap-ccvc-2026-10-26"
    shp, s4 = (g["shape"], g["set4_part"]) if (isgap and g) else (shape_of(d["name"]), None)
    rows.append([d["name"]] + [d[x] or 0 for x in SETS] + [d["lp_marketplace"], d["lp_price"], d["lp_currency"], d["lp_url"], d["dns_parking_provider"], k,
                d["best_price"], d["best_source"], ev, pu, 4, shp, s4, TAG, cur])
    st["priced"] += 1; st["by_currency"][str(cur)] = st["by_currency"].get(str(cur), 0) + 1
    ob = old.get(d["name"])
    if ob is None: st["not_in_old_files"] += 1; ch.append([d["name"], cur, d["best_price"], None, pu, None, None, "not_in_old_files"]); continue
    if str(ob[0]) != str(d["best_price"]): st["best_price_differs_from_old_file"] += 1
    dl = None if (ob[1] is None or pu is None) else round(pu - ob[1], 2)
    if ob[1] != pu: ch.append([d["name"], cur, d["best_price"], ob[1], pu, dl, None if not ob[1] or dl is None else round(100 * dl / ob[1], 2), ob[2]])
os.makedirs(OUT, exist_ok=True); P = f"{OUT}/app_export_{TAG}"
for e in (".db", ".csv", ".manifest.json", ".price_changes.csv"):
    if os.path.exists(P + e): os.remove(P + e)
po = sqlite3.connect(P + ".db")
po.execute("CREATE TABLE app_names(name TEXT PRIMARY KEY, " + ", ".join(f"{x} INT" for x in SETS) +
           ", lp_marketplace TEXT, lp_price TEXT, lp_currency TEXT, lp_url TEXT, dns_parking_provider TEXT, dns_ns_class TEXT, best_price TEXT,"
           " best_source TEXT, evidence TEXT, price_usd REAL, length INT, shape TEXT, set4_part TEXT, import_tag TEXT, best_currency TEXT)")
ccols = ["name", "best_currency", "best_price", "old_price_usd", "new_price_usd", "delta_usd", "delta_pct", "old_file"]
po.execute("CREATE TABLE price_changes(name TEXT PRIMARY KEY, best_currency TEXT, best_price TEXT, old_price_usd REAL, new_price_usd REAL, delta_usd REAL, delta_pct REAL, old_file TEXT)")
po.executemany(f"INSERT INTO app_names VALUES({','.join('?'*len(pcols))})", rows); po.executemany("INSERT INTO price_changes VALUES(?,?,?,?,?,?,?,?)", ch); po.commit()
ic = po.execute("PRAGMA integrity_check").fetchone()[0]; n = po.execute("SELECT count(*) FROM app_names").fetchone()[0]; po.close()
with open(P + ".csv", "w", newline="", encoding="utf-8") as f: w = csv.writer(f); w.writerow(pcols); w.writerows(rows)
with open(P + ".price_changes.csv", "w", newline="", encoding="utf-8") as f: w = csv.writer(f); w.writerow(ccols); w.writerows(ch)
m = {"tag": TAG, "length": 4, "kind": "purchasable_price_update", "table": "app_names", "columns": pcols, "rows": len(rows), "db_rows": n, "integrity": ic,
     "generated_at": datetime.datetime.now(TZ).isoformat(timespec="seconds"), "generator": "tools/forsale/export_4l_rates.py",
     "source": {os.path.basename(SRC): sha(SRC)}, "rule": "4L purchasable (sale_page or pool NS) AND best_price present; price_usd = best_price x rate",
     "rates": RATES, "rates_note": "ECB euro reference rates of 2026-10-26 (same as 3L/5L exports): EUR 1.1188, GBP 1.3348 USD",
     "old_rates": {"app_export_purchasable_usd.db": {"EUR": 1.16, "GBP": 1.34}, "app_export_4L-gap-2026-10-26.db": {"EUR": 1.08, "GBP": 1.27}},
     "stats": st, "price_changes": len(ch), "apply": "NOT applied to prod; DomainVoter updates prices only if K approves",
     "sha256": {"db": sha(P + ".db"), "csv": sha(P + ".csv"), "price_changes_csv": sha(P + ".price_changes.csv")}}
json.dump(m, open(P + ".manifest.json", "w"), indent=1)
print(json.dumps({k: m[k] for k in ("rows", "db_rows", "integrity", "stats", "price_changes", "sha256")}, indent=1)); print("CHANGES", json.dumps(ch))
