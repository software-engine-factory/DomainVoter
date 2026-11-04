#!/usr/bin/env python3
"""reconcile_unified.py UNIFIED.db - second, independent pass: per-length counts from the unified DB vs the per-length
export DBs and stage backups (name-level set differences)."""
import sqlite3, sys, os, json
H = os.path.expanduser("~"); D = f"{H}/forsale/data"; BK = f"{D}/backup-2026-10-27"
u = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
def names(db, where="1"):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    t = [r[0] for r in c.execute("select name from sqlite_master where type='table'")][0]
    return t, {r[0] for r in c.execute(f"select name from {t} where {where}")}
R = {"integrity": u.execute("PRAGMA integrity_check").fetchone()[0],
     "rows_by_length": dict(u.execute("select length,count(*) from names group by 1")),
     "len_mismatch": u.execute("select count(*) from names where length(name)<>length").fetchone()[0],
     "rows_by_batch": dict(u.execute("select batch_tag,count(*) from names group by 1")),
     "null_shape_by_length": dict(u.execute("select length,count(*) from names where shape is null group by 1")),
     "purch_and_free": u.execute("select count(*) from names where purchasable=1 and cf_free=1").fetchone()[0]}
def cmp(label, L, kind, ref):
    col = "purchasable" if kind == "p" else "cf_free"
    us = {r[0] for r in u.execute(f"select name from names where length=? and {col}=1", (L,))}
    R[label] = {"unified": len(us), "ref": len(ref), "only_unified": len(us - ref), "only_ref": len(ref - us),
                "sample_only_unified": sorted(us - ref)[:5], "sample_only_ref": sorted(ref - us)[:5]}
cmp("3L_purchasable_vs_app_export_3L", 3, "p", names(f"{D}/app_export_3L-2026-10-26.db")[1])
cmp("3L_free_vs_registrable_3L", 3, "f", names(f"{D}/registrable_3L-2026-10-26.db")[1])
cmp("5L_purchasable_vs_app_export_5L", 5, "p", names(f"{D}/app_export_5L-2026-10-26.db")[1])
cmp("5L_free_vs_registrable_5L", 5, "f", names(f"{D}/registrable_5L-2026-10-26.db")[1])
old = names(f"{D}/app_export_purchasable_usd.db")[1]; gap = names(f"{D}/app_export_4L-gap-2026-10-26.db")[1]
R["4L_prod_exports"] = {"app_export_purchasable_usd": len(old), "app_export_4L-gap": len(gap), "overlap": len(old & gap)}
cmp("4L_purchasable_vs_prod_exports_(orig+gap)", 4, "p", old | gap)
# stage-level recount (independent of unified build logic: raw columns + rules)
rules = {}
for r in json.load(open(f"{H}/forsale/ns_rules.json"))["rules"]: rules.setdefault(r["provider"], r["class"])
pool = {p for p, c in rules.items() if c in ("marketplace", "parking", "investor_portfolio")}
for L, files in ((3, ["A-forsale3-final-20261027.db"]), (4, ["A-forsale4-final-20261027.db"]),
                 (5, ["A-forsale5-final-20261027.db", "fromB/B-forsale5-final-20261027.db"])):
    n = p = f = 0
    for fn in files:
        c = sqlite3.connect(f"file:{BK}/{fn}?mode=ro", uri=True)
        for lp, prov, reg in c.execute("select lp_for_sale, dns_parking_provider, cf_registrable from names"):
            n += 1; p += (lp == 1 or prov in pool); f += (reg == 1)
    R[f"{L}L_stage_recount"] = {"rows": n, "purchasable": p, "free": f,
        "unified_rows": u.execute("select count(*) from names where length=?", (L,)).fetchone()[0],
        "unified_purchasable": u.execute("select sum(purchasable) from names where length=?", (L,)).fetchone()[0],
        "unified_free": u.execute("select sum(cf_free) from names where length=?", (L,)).fetchone()[0]}
print(json.dumps(R, indent=1))
