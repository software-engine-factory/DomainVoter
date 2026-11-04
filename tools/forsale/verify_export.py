#!/usr/bin/env python3
"""verify_export.py - pass 2, independent of final_export.py: plain SQL over the stage DBs + re-reading the written files.
usage: verify_export.py --stage A.db [--stage B.db] --rules ns_rules.json [--cands c.db --exp app_export_X.db --reg registrable_X.db --length N]"""
import argparse, sqlite3, json, csv, hashlib, os
ap = argparse.ArgumentParser(); ap.add_argument("--stage", action="append", required=True); ap.add_argument("--rules", required=True)
ap.add_argument("--cands"); ap.add_argument("--exp"); ap.add_argument("--reg"); ap.add_argument("--length", type=int); a = ap.parse_args()
c = sqlite3.connect(":memory:")
c.execute("CREATE TABLE nsc(provider TEXT PRIMARY KEY, class TEXT)")
for r in json.load(open(a.rules))["rules"]: c.execute("INSERT OR IGNORE INTO nsc VALUES(?,?)", (r["provider"], r["class"]))
for i, s in enumerate(a.stage): c.execute(f"ATTACH 'file:{s}?mode=ro' AS s{i}")
c.execute("CREATE TEMP TABLE st AS SELECT name, lp_for_sale, cf_registrable, dns_parking_provider, best_price, best_source, lp_currency FROM (" +
          " UNION ALL ".join(f"SELECT * FROM s{i}.names" for i in range(len(a.stage))) + ")")
c.execute("""CREATE TEMP TABLE cls AS SELECT st.name,
  CASE WHEN lp_for_sale=1 THEN 'sale_page' WHEN nsc.class IN ('marketplace','parking','investor_portfolio') THEN 'nameserver' END ev,
  cf_registrable=1 AS free, (best_price IS NOT NULL AND best_price<>'') AS priced, best_price, lp_currency
  FROM st LEFT JOIN nsc ON nsc.provider=st.dns_parking_provider""")
c.execute("CREATE INDEX t_st ON st(name)"); c.execute("CREATE INDEX t_cls ON cls(name)")
q = lambda s: c.execute(s).fetchone()[0]
R = {"checked": q("SELECT count(*) FROM st"), "distinct": q("SELECT count(DISTINCT name) FROM st"),
     "purchasable": q("SELECT count(*) FROM cls WHERE ev IS NOT NULL"),
     "sale_page": q("SELECT count(*) FROM cls WHERE ev='sale_page'"), "nameserver": q("SELECT count(*) FROM cls WHERE ev='nameserver'"),
     "priced": q("SELECT count(*) FROM cls WHERE ev IS NOT NULL AND priced"),
     "priced_by_currency": dict(c.execute("SELECT coalesce(lp_currency,'?'),count(*) FROM cls WHERE ev IS NOT NULL AND priced GROUP BY 1").fetchall()),
     "free": q("SELECT count(*) FROM cls WHERE free"), "purchasable_and_free": q("SELECT count(*) FROM cls WHERE ev IS NOT NULL AND free")}
if a.cands:
    c.execute(f"ATTACH 'file:{a.cands}?mode=ro' AS k")
    R["stage_not_in_candidates"] = q("SELECT count(*) FROM st WHERE name NOT IN (SELECT name FROM k.candidates)")
    R["candidates_not_in_stage"] = q("SELECT count(*) FROM k.candidates WHERE name NOT IN (SELECT name FROM st)")
if a.exp:
    c.execute(f"ATTACH 'file:{a.exp}?mode=ro' AS e"); c.execute(f"ATTACH 'file:{a.reg}?mode=ro' AS r")
    X = {"exp_rows": q("SELECT count(*) FROM e.app_names"), "exp_distinct": q("SELECT count(DISTINCT name) FROM e.app_names"),
         "exp_by_evidence": dict(c.execute("SELECT evidence,count(*) FROM e.app_names GROUP BY 1").fetchall()),
         "exp_priced": q("SELECT count(*) FROM e.app_names WHERE best_price IS NOT NULL AND best_price<>''"),
         "exp_price_usd": q("SELECT count(*) FROM e.app_names WHERE price_usd IS NOT NULL"),
         "exp_vs_sql_name_diff": q("SELECT count(*) FROM e.app_names WHERE name NOT IN (SELECT name FROM cls WHERE ev IS NOT NULL)") +
                                 q("SELECT count(*) FROM cls WHERE ev IS NOT NULL AND name NOT IN (SELECT name FROM e.app_names)"),
         "exp_evidence_mismatch": q("SELECT count(*) FROM e.app_names x JOIN cls USING(name) WHERE x.evidence<>cls.ev"),
         "exp_price_usd_bad": q("""SELECT count(*) FROM e.app_names WHERE best_price IS NOT NULL AND best_price<>'' AND (price_usd IS NULL OR abs(price_usd -
              CAST(replace(best_price,',','') AS REAL)*CASE best_currency WHEN 'USD' THEN 1.0 WHEN 'EUR' THEN 1.1188 WHEN 'GBP' THEN 1.3348 END) > 0.006)"""),
         "exp_wrong_tag_or_len": q(f"SELECT count(*) FROM e.app_names WHERE length<>{a.length} OR length(name)<>{a.length} OR import_tag IS NULL OR shape IS NULL OR set4_part IS NULL"),
         "reg_rows": q("SELECT count(*) FROM r.free_names"), "reg_distinct": q("SELECT count(DISTINCT name) FROM r.free_names"),
         "reg_vs_sql_name_diff": q("SELECT count(*) FROM r.free_names WHERE name NOT IN (SELECT name FROM cls WHERE free)") +
                                 q("SELECT count(*) FROM cls WHERE free AND name NOT IN (SELECT name FROM r.free_names)"),
         "reg_price": dict(c.execute("SELECT reg_price_usd||' '||reg_registrar,count(*) FROM r.free_names GROUP BY 1").fetchall()),
         "reg_bad_fields": q(f"SELECT count(*) FROM r.free_names WHERE cf_free<>1 OR cf_checked_at NOT LIKE '%+04:00' OR length<>{a.length} OR shape IS NULL OR set_2<>0 OR name LIKE '%.%'"),
         "exp_reg_overlap": q("SELECT count(*) FROM e.app_names JOIN r.free_names USING(name)"),
         "exp_not_in_candidates": q("SELECT count(*) FROM e.app_names WHERE name NOT IN (SELECT name FROM k.candidates)") if a.cands else None,
         "reg_not_in_candidates": q("SELECT count(*) FROM r.free_names WHERE name NOT IN (SELECT name FROM k.candidates)") if a.cands else None}
    def sha(p):
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
        return h.hexdigest()
    for key, db in (("exp", a.exp), ("reg", a.reg)):
        base = db[:-3]; m = json.load(open(base + ".manifest.json"))
        with open(base + ".csv", encoding="utf-8", newline="") as f: n = sum(1 for _ in csv.reader(f)) - 1
        X[key + "_csv_rows"] = n; X[key + "_manifest_rows"] = m["rows"]
        X[key + "_sha_ok"] = (sha(base + ".csv") == m["sha256"]["csv"] and sha(db) == m["sha256"]["db"])
    R["exports"] = X
print(json.dumps(R, indent=1))
