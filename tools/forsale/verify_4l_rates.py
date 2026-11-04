#!/usr/bin/env python3
"""verify_4l_rates.py - independent check of app_export_4L-rates-2026-10-28 against the unified DB (built separately by build_unified.py)
and the two 4L files DomainVoter imported. Read-only."""
import sqlite3, csv, json, hashlib, os
D = os.path.expanduser("~/forsale/data"); P = f"{D}/app_export_4L-rates-2026-10-28"
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
e = sqlite3.connect(f"file:{P}.db?mode=ro", uri=True)
exp = {n: (bp, pu, cur) for n, bp, pu, cur in e.execute("SELECT name, best_price, price_usd, best_currency FROM app_names")}
u = sqlite3.connect(f"file:{D}/backup-2026-10-27/forsale_unified_3-4-5L.db?mode=ro", uri=True)
uni = {n: (bp, pu, cur) for n, bp, pu, cur in u.execute("SELECT name, best_price, price_usd, best_currency FROM names WHERE length=4 AND purchasable=1 AND coalesce(best_price,'')<>''")}
old = {}
for f in ("app_export_purchasable_usd.db", "app_export_4L-gap-2026-10-26.db"):
    for n, pu in sqlite3.connect(f"file:{D}/{f}?mode=ro", uri=True).execute("SELECT name, price_usd FROM app_names WHERE coalesce(best_price,'')<>''"): old[n] = pu
ch = sorted([n, exp[n][2], exp[n][0], old.get(n), exp[n][1]] for n in exp if old.get(n) != exp[n][1])
csvrows = list(csv.DictReader(open(f"{P}.csv", newline="", encoding="utf-8")))
pc = list(csv.DictReader(open(f"{P}.price_changes.csv", newline="", encoding="utf-8")))
m = json.load(open(f"{P}.manifest.json"))
r = dict(export_rows=len(exp), csv_rows=len(csvrows), unified_priced_4l=len(uni), names_equal=set(exp) == set(uni),
         value_mismatch_vs_unified=sum(1 for n in exp if n in uni and (str(exp[n][0]), exp[n][1], exp[n][2]) != (str(uni[n][0]), uni[n][1], uni[n][2])),
         csv_names_equal=set(x["name"] for x in csvrows) == set(exp), tag_ok=all(x["import_tag"] == "4L-rates-2026-10-28" for x in csvrows),
         price_changes_recomputed=ch, price_changes_file=[[x["name"], x["old_price_usd"], x["new_price_usd"]] for x in pc],
         sha256=dict(db=sha(P + ".db"), csv=sha(P + ".csv"), manifest=sha(P + ".manifest.json"), price_changes_csv=sha(P + ".price_changes.csv")),
         manifest_sha256=m.get("sha256"))
print(json.dumps(r))
