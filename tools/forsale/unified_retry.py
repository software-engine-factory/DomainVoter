#!/usr/bin/env python3
"""unified_retry.py <src_unified.db> <dst_unified.db> <rules.json> <rows_db:server:length:tag> ... - new dated copy of the unified
3/4/5L DB with the 2026-10-28 landing-page retry applied. Copies src (online sqlite backup, src read-only), then for each retried
name (rows from retry-rows-<label>.db, matched on name AND server) overwrites the pipeline columns with the post-retry values and
recomputes ns_class, evidence, purchasable, best_currency, price_usd (final_export.py rules). export_tag is set to <tag> only for
names that were not purchasable before and are now. meta gets retry_2026_10_28 and refreshed counts (old ones kept as counts_2026_10_27)."""
import sqlite3, sys, json, datetime, os
RATES = {"USD": 1.0, "EUR": 1.1188, "GBP": 1.3348}; POOL = ("marketplace", "parking", "investor_portfolio")
src, dst, rules = sys.argv[1:4]; specs = [x.split(":") for x in sys.argv[4:]]
TZ = datetime.timezone(datetime.timedelta(hours=4))
def iso(x):
    if not x: return None
    x = str(x).strip().upper(); return {"$": "USD", "US$": "USD", "USD": "USD", "?": "EUR", "EUR": "EUR", "?": "GBP", "GBP": "GBP"}.get(x, x)
def num(p):
    try: return float(str(p).replace(",", "").strip())
    except Exception: return None
cls = {}
for r in json.load(open(rules))["rules"]: cls.setdefault(r["provider"], r["class"])
if os.path.exists(dst): os.remove(dst)
s = sqlite3.connect(f"file:{src}?mode=ro", uri=True); d = sqlite3.connect(dst); s.backup(d); s.close()
ucols = [r[1] for r in d.execute("PRAGMA table_info(names)")]
def counts():
    out = {}
    for L in (3, 4, 5):
        q = lambda w: d.execute(f"SELECT count(*) FROM names WHERE length={L} AND {w}").fetchone()[0]
        out[str(L)] = dict(rows=q("1"), purchasable=q("purchasable=1"), sale_page=q("evidence='sale_page'"), nameserver=q("evidence='nameserver'"),
                           priced=q("purchasable=1 AND coalesce(best_price,'')<>''"), price_usd=q("purchasable=1 AND price_usd IS NOT NULL"),
                           free=q("cf_free=1"), both=q("cf_free=1 AND purchasable=1"), lp_error=q("lp_status='error'"))
    return out
before = counts(); rep = {}
for rows_db, server, L, tag in specs:
    d.execute(f"ATTACH 'file:{rows_db}?mode=ro' AS r"); rc = [x[1] for x in d.execute("PRAGMA r.table_info(names)")]
    common = [x for x in rc if x in ucols and x != "name"]
    st = dict(rows=0, matched=0, newly_purchasable=0, evidence_changed=0, price_changed=0, lp_status={})
    for row in d.execute(f"SELECT {','.join(['name'] + common)} FROM r.names").fetchall():
        st["rows"] += 1; v = dict(zip(['name'] + common, row))
        old = d.execute("SELECT purchasable, evidence, best_price, export_tag FROM names WHERE name=? AND server=? AND length=?", (v["name"], server, int(L))).fetchone()
        if old is None: continue
        st["matched"] += 1; st["lp_status"][v["lp_status"]] = st["lp_status"].get(v["lp_status"], 0) + 1
        k = cls.get(v["dns_parking_provider"]); ev = "sale_page" if v["lp_for_sale"] == 1 else ("nameserver" if k in POOL else None)
        cur = iso({"lp": v["lp_currency"], "gd": None, "cf": v["cf_currency"]}.get(v["best_source"])) if v["best_price"] not in (None, "") else None
        n = num(v["best_price"]); pu = round(n * RATES[cur], 2) if (n is not None and cur in RATES) and ev else None
        pur = 1 if ev else 0; et = old[3]
        if pur and not old[0]: st["newly_purchasable"] += 1; et = tag
        if ev != old[1]: st["evidence_changed"] += 1
        if str(old[2] or "") != str(v["best_price"] or ""): st["price_changed"] += 1
        sets = common + ["ns_class", "evidence", "purchasable", "best_currency", "price_usd", "export_tag"]
        vals = [v[x] for x in common] + [k, ev, pur, cur if ev else None, pu, et]
        d.execute(f"UPDATE names SET {','.join(x+'=?' for x in sets)} WHERE name=? AND server=? AND length=?", vals + [v["name"], server, int(L)])
    d.commit(); d.execute("DETACH r"); rep[os.path.basename(rows_db)] = dict(server=server, length=int(L), tag=tag, **st)
after = counts()
old_counts = d.execute("SELECT value FROM meta WHERE key='counts'").fetchone()
d.execute("INSERT OR REPLACE INTO meta VALUES('counts_2026_10_27', ?)", (old_counts[0] if old_counts else None,))
d.execute("INSERT OR REPLACE INTO meta VALUES('counts', ?)", (json.dumps(after),))
d.execute("INSERT OR REPLACE INTO meta VALUES('retry_2026_10_28', ?)", (json.dumps(dict(applied_at=datetime.datetime.now(TZ).isoformat(timespec="seconds"),
          source=os.path.basename(src), generator="tools/forsale/unified_retry.py", per_source=rep, counts_before=before)),))
d.commit(); integ = d.execute("PRAGMA integrity_check").fetchone()[0]; d.execute("VACUUM"); d.close()
print(json.dumps(dict(integrity=integ, per_source=rep, before=before, after=after)))
