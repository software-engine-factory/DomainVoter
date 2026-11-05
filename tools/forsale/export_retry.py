#!/usr/bin/env python3
"""export_retry.py - supplementary DomainVoter export after the 2026-10-28 landing-page retry (tags 3L-retry-2026-10-28 / 5L-retry-2026-10-28).
Input: retry-rows-<label>.db files from retry_extract.py (post-retry rows of the names whose lp check had errored), the candidates DB,
ns_rules.json and the export DomainVoter already imported (--existing, opened read-only, never modified).
Rule and columns are exactly final_export.py's: purchasable = lp_for_sale=1 (sale_page) OR ns_rules class in marketplace/parking/
investor_portfolio (nameserver). Only NEW purchasable names (not in --existing) go into app_export_<tag>.{db,csv}; names already in
--existing whose evidence or price changed are listed in app_export_<tag>.upgrades.csv (information only, not for import)."""
import argparse, csv, json, os, sqlite3, hashlib, datetime
RATES = {"USD": 1.0, "EUR": 1.1188, "GBP": 1.3348}
SETS = ["set_1_loose", "set_2_persian", "set_3_persian_wider_endings", "set_4_recovered", "set_5_multivowel"]; POOL = ("marketplace", "parking", "investor_portfolio")
ap = argparse.ArgumentParser(); ap.add_argument("--rows", action="append", required=True); ap.add_argument("--cands", required=True)
ap.add_argument("--rules", required=True); ap.add_argument("--existing", required=True); ap.add_argument("--tag", required=True)
ap.add_argument("--length", type=int, required=True); ap.add_argument("--outdir", required=True); a = ap.parse_args()
TZ = datetime.timezone(datetime.timedelta(hours=4))
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def iso(x):
    if not x: return None
    x = str(x).strip().upper(); return {"$": "USD", "US$": "USD", "USD": "USD", "?": "EUR", "EUR": "EUR", "?": "GBP", "GBP": "GBP"}.get(x, x)
def num(p):
    try: return float(str(p).replace(",", "").strip())
    except Exception: return None
cls = {}
for r in json.load(open(a.rules))["rules"]: cls.setdefault(r["provider"], r["class"])
c = sqlite3.connect(f"file:{a.cands}?mode=ro", uri=True)
c.execute(f"ATTACH 'file:{a.existing}?mode=ro' AS ex")
for i, s in enumerate(a.rows): c.execute(f"ATTACH 'file:{s}?mode=ro' AS r{i}")
c.execute("CREATE TEMP VIEW allr AS " + " UNION ALL ".join(f"SELECT * FROM r{i}.names" for i in range(len(a.rows))))
src = ["name"] + SETS + ["lp_marketplace", "lp_price", "lp_currency", "lp_url", "dns_parking_provider", "best_price", "best_source", "lp_for_sale", "cf_currency", "lp_status"]
q = (f"SELECT {','.join('s.'+x for x in src)}, k.length, k.shape, k.set4_part, k.ord, e.evidence, e.best_price, e.price_usd, e.name IS NOT NULL "
     "FROM allr s JOIN candidates k ON k.name=s.name LEFT JOIN ex.app_names e ON e.name=s.name ORDER BY k.ord")
pcols = ["name"] + SETS + ["lp_marketplace", "lp_price", "lp_currency", "lp_url", "dns_parking_provider", "dns_ns_class", "best_price",
        "best_source", "evidence", "price_usd", "length", "shape", "set4_part", "import_tag", "best_currency"]
os.makedirs(a.outdir, exist_ok=True); P = os.path.join(a.outdir, f"app_export_{a.tag}")
for e in (".db", ".csv", ".manifest.json", ".upgrades.csv"):
    if os.path.exists(P + e): os.remove(P + e)
st = dict(retried_rows=0, distinct=0, lp_status={}, sale_page=0, purchasable_now=0, already_in_existing=0, new_purchasable=0,
          new_by_evidence={}, new_by_currency={}, new_with_price_usd=0, upgrades=0, not_purchasable=0, by_set={x: 0 for x in SETS})
def bump(d, k): d[str(k)] = d.get(str(k), 0) + 1
rows, ups, seen = [], [], set()
for r in c.execute(q):
    d = dict(zip(src + ["clen", "shape", "set4_part", "ord", "e_ev", "e_bp", "e_pu", "in_ex"], r))
    st["retried_rows"] += 1
    if d["name"] in seen: continue
    seen.add(d["name"]); st["distinct"] += 1; bump(st["lp_status"], d["lp_status"])
    k = cls.get(d["dns_parking_provider"]); ev = "sale_page" if d["lp_for_sale"] == 1 else ("nameserver" if k in POOL else None)
    if d["lp_for_sale"] == 1: st["sale_page"] += 1
    if not ev: st["not_purchasable"] += 1; continue
    st["purchasable_now"] += 1
    cur = iso({"lp": d["lp_currency"], "gd": None, "cf": d["cf_currency"]}.get(d["best_source"])) if d["best_price"] not in (None, "") else None
    v = num(d["best_price"]); pu = round(v * RATES[cur], 2) if (v is not None and cur in RATES) else None
    if d["in_ex"]:
        st["already_in_existing"] += 1
        if d["e_ev"] != ev or str(d["e_bp"] or "") != str(d["best_price"] or ""):
            st["upgrades"] += 1; ups.append([d["name"], d["e_ev"], ev, d["e_bp"], d["best_price"], cur, d["e_pu"], pu, d["lp_marketplace"], d["lp_url"]])
        continue
    rows.append([d["name"]] + [d[x] or 0 for x in SETS] + [d["lp_marketplace"], d["lp_price"], d["lp_currency"], d["lp_url"], d["dns_parking_provider"], k,
                d["best_price"], d["best_source"], ev, pu, d["clen"], d["shape"], d["set4_part"], a.tag, cur])
    st["new_purchasable"] += 1; bump(st["new_by_evidence"], ev); bump(st["new_by_currency"], cur); st["new_with_price_usd"] += pu is not None
    for x in SETS: st["by_set"][x] += 1 if d[x] == 1 else 0
po = sqlite3.connect(P + ".db")
po.execute("CREATE TABLE app_names(name TEXT PRIMARY KEY, " + ", ".join(f"{x} INT" for x in SETS) +
           ", lp_marketplace TEXT, lp_price TEXT, lp_currency TEXT, lp_url TEXT, dns_parking_provider TEXT, dns_ns_class TEXT, best_price TEXT,"
           " best_source TEXT, evidence TEXT, price_usd REAL, length INT, shape TEXT, set4_part TEXT, import_tag TEXT, best_currency TEXT)")
po.executemany(f"INSERT INTO app_names VALUES({','.join('?'*len(pcols))})", rows); po.execute("CREATE INDEX ix_app_evidence ON app_names(evidence)"); po.commit()
integ = po.execute("PRAGMA integrity_check").fetchone()[0]; dbn = po.execute("SELECT count(*) FROM app_names").fetchone()[0]; po.close()
with open(P + ".csv", "w", newline="", encoding="utf-8") as f: w = csv.writer(f); w.writerow(pcols); w.writerows(rows)
ucols = ["name", "old_evidence", "new_evidence", "old_best_price", "new_best_price", "best_currency", "old_price_usd", "new_price_usd", "lp_marketplace", "lp_url"]
with open(P + ".upgrades.csv", "w", newline="", encoding="utf-8") as f: w = csv.writer(f); w.writerow(ucols); w.writerows(ups)
m = dict(tag=a.tag, length=a.length, kind="purchasable_supplement", table="app_names", columns=pcols, rows=len(rows), db_rows=dbn, integrity=integ,
         generated_at=datetime.datetime.now(TZ).isoformat(timespec="seconds"), generator="tools/forsale/export_retry.py",
         rule="final_export.py rule (sale_page OR nameserver pool class); only names NOT in the existing export",
         existing_export=os.path.basename(a.existing), existing_sha256=sha(a.existing), sources={os.path.basename(s): sha(s) for s in a.rows},
         candidates=os.path.basename(a.cands), stats=st, rates=RATES, upgrades_file=os.path.basename(P + ".upgrades.csv"),
         sha256={"csv": sha(P + ".csv"), "db": sha(P + ".db"), "upgrades_csv": sha(P + ".upgrades.csv")})
json.dump(m, open(P + ".manifest.json", "w"), indent=1)
print(json.dumps({k: m[k] for k in ("tag", "rows", "db_rows", "integrity", "stats", "sha256")}))
