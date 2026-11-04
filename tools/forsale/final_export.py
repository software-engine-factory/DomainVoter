#!/usr/bin/env python3
"""final_export.py - final multi-length exports for DomainVoter (pass 1).

Purchasable (-> app_export_<tag>.{db,csv,manifest.json}, table app_names):
  pool = lp_for_sale=1 (evidence 'sale_page') OR NS provider class (ns_rules.json) in marketplace/parking/investor_portfolio
  (evidence 'nameserver'), exactly as export_app.py. Columns = app_export_purchasable schema + price_usd, length, shape,
  set4_part, import_tag, best_currency (same order as the 4L-gap file DomainVoter imported, best_currency appended).
Registrable (-> registrable_<tag>.{db,csv,manifest.json}, table free_names):
  cf_registrable=1 (Cloudflare Registrar says the .com can be registered). Columns: name (no .com), length, set_1..set_5,
  shape, set4_part, cf_free=1, cf_checked_at (ISO +04:00), reg_price_usd (Cloudflare cf_reg_cost, USD), reg_registrar, import_tag.
Several --stage DBs (5L: A and B) are merged; rows are written in candidate `ord` order.
"""
import argparse, csv, json, os, sqlite3, hashlib, datetime
RATES = {"USD": 1.0, "EUR": 1.1188, "GBP": 1.3348}
RATES_NOTE = ("ECB euro reference rates of 2026-10-26: 1 EUR = 1.1188 USD; 1 EUR = 0.83820 GBP, so 1 GBP = 1.1188/0.83820 = 1.3348 USD. "
              "Fixed for all lengths (not live). Any other currency -> price_usd NULL.")
SETS = ["set_1_loose", "set_2_persian", "set_3_persian_wider_endings", "set_4_recovered", "set_5_multivowel"]
POOL = ("marketplace", "parking", "investor_portfolio")
ap = argparse.ArgumentParser()
ap.add_argument("--stage", action="append", required=True); ap.add_argument("--cands", required=True)
ap.add_argument("--rules", required=True); ap.add_argument("--tag", required=True); ap.add_argument("--length", type=int, required=True)
ap.add_argument("--outdir", required=True); a = ap.parse_args()
TZ = datetime.timezone(datetime.timedelta(hours=4))
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def iso(x):
    if not x: return None
    x = str(x).strip().upper()
    return {"$": "USD", "US$": "USD", "USD": "USD", "€": "EUR", "EUR": "EUR", "£": "GBP", "GBP": "GBP"}.get(x, x)
def num(p):
    try: return float(str(p).replace(",", "").strip())
    except Exception: return None
cls = {}
for r in json.load(open(a.rules))["rules"]: cls.setdefault(r["provider"], r["class"])

c = sqlite3.connect(f"file:{a.cands}?mode=ro", uri=True)  # main = candidates
for i, s in enumerate(a.stage): c.execute(f"ATTACH 'file:{s}?mode=ro' AS s{i}")
checks = {}
checks["stage_rows"] = {s: c.execute(f"SELECT count(*) FROM s{i}.names").fetchone()[0] for i, s in enumerate(a.stage)}
checks["candidates_rows"] = c.execute("SELECT count(*) FROM candidates").fetchone()[0]
U = " UNION ALL ".join(f"SELECT * FROM s{i}.names" for i in range(len(a.stage)))
c.execute(f"CREATE TEMP VIEW allst AS {U}")
checks["stage_total"] = sum(checks["stage_rows"].values())
checks["stage_distinct"] = c.execute("SELECT count(DISTINCT name) FROM allst").fetchone()[0]
checks["stage_overlap_between_servers"] = checks["stage_total"] - checks["stage_distinct"]
checks["stage_not_in_candidates"] = c.execute("SELECT count(*) FROM allst s LEFT JOIN candidates k ON k.name=s.name WHERE k.name IS NULL").fetchone()[0]
checks["candidates_not_in_stage"] = c.execute("SELECT count(*) FROM candidates k WHERE NOT EXISTS (SELECT 1 FROM allst s WHERE s.name=k.name)").fetchone()[0]
checks["wrong_length"] = c.execute(f"SELECT count(*) FROM allst WHERE length(name)<>{a.length}").fetchone()[0]
checks["set_flag_mismatch_vs_candidates"] = c.execute("""SELECT count(*) FROM allst s JOIN candidates k ON k.name=s.name WHERE
  coalesce(s.set_1_loose,0)<>k.set_1 OR coalesce(s.set_2_persian,0)<>k.set_2 OR coalesce(s.set_3_persian_wider_endings,0)<>k.set_3
  OR coalesce(s.set_4_recovered,0)<>k.set_4 OR coalesce(s.set_5_multivowel,0)<>k.set_5""").fetchone()[0]
checks["not_done"] = dict(c.execute("""SELECT stage, count(*) FROM (SELECT 'cf_'||cf_status stage FROM allst WHERE cf_status IN ('pending','in_flight','error')
  UNION ALL SELECT 'dns_'||dns_status FROM allst WHERE dns_status IN ('pending','in_flight','error')
  UNION ALL SELECT 'lp_'||lp_status FROM allst WHERE lp_status IN ('pending','in_flight','error')) GROUP BY 1""").fetchall())

os.makedirs(a.outdir, exist_ok=True)
P = os.path.join(a.outdir, f"app_export_{a.tag}"); F = os.path.join(a.outdir, f"registrable_{a.tag}")
for p in (P, F):
    for ext in (".db", ".csv", ".manifest.json"):
        if os.path.exists(p + ext): os.remove(p + ext)
pcols = ["name"] + SETS + ["lp_marketplace", "lp_price", "lp_currency", "lp_url", "dns_parking_provider", "dns_ns_class", "best_price",
        "best_source", "evidence", "price_usd", "length", "shape", "set4_part", "import_tag", "best_currency"]
fcols = ["name", "length", "set_1", "set_2", "set_3", "set_4", "set_5", "shape", "set4_part", "cf_free", "cf_checked_at",
         "reg_price_usd", "reg_registrar", "import_tag"]
po = sqlite3.connect(P + ".db"); fo = sqlite3.connect(F + ".db")
po.execute("CREATE TABLE app_names(name TEXT PRIMARY KEY, " + ", ".join(f"{s} INT" for s in SETS) +
           ", lp_marketplace TEXT, lp_price TEXT, lp_currency TEXT, lp_url TEXT, dns_parking_provider TEXT, dns_ns_class TEXT, best_price TEXT,"
           " best_source TEXT, evidence TEXT, price_usd REAL, length INT, shape TEXT, set4_part TEXT, import_tag TEXT, best_currency TEXT)")
fo.execute("CREATE TABLE free_names(name TEXT PRIMARY KEY, length INT, set_1 INT, set_2 INT, set_3 INT, set_4 INT, set_5 INT, shape TEXT,"
           " set4_part TEXT, cf_free INT, cf_checked_at TEXT, reg_price_usd REAL, reg_registrar TEXT, import_tag TEXT)")
pf = open(P + ".csv", "w", newline="", encoding="utf-8"); pw = csv.writer(pf); pw.writerow(pcols)
ff = open(F + ".csv", "w", newline="", encoding="utf-8"); fw = csv.writer(ff); fw.writerow(fcols)
src = ["name"] + SETS + ["lp_marketplace", "lp_price", "lp_currency", "lp_url", "dns_parking_provider", "best_price", "best_source",
       "lp_for_sale", "cf_registrable", "cf_currency", "cf_reg_cost", "cf_renew_cost", "cf_tier", "cf_checked_at", "dns_has_ns"]
q = (f"SELECT {','.join('s.'+x for x in src)}, k.length, k.shape, k.set4_part, k.ord FROM allst s JOIN candidates k ON k.name=s.name "
     "WHERE s.lp_for_sale=1 OR s.cf_registrable=1 OR s.dns_parking_provider IS NOT NULL ORDER BY k.ord")
st = dict(purch=0, free=0, both=0, ev={}, cur={}, priced_best=0, priced_usd=0, price_unconverted=0, free_price={}, free_renew={}, free_tier={},
          free_bad_ts=0, free_with_ns_or_sale=0, pshape={}, fshape={}, pset={s: 0 for s in SETS}, fset={s: 0 for s in SETS}, pset4={}, fset4={})
pb, fb = [], []
def bump(d, k): d[str(k)] = d.get(str(k), 0) + 1
for r in c.execute(q):
    d = dict(zip(src + ["clen", "shape", "set4_part", "ord"], r)); k = cls.get(d["dns_parking_provider"])
    ev = "sale_page" if d["lp_for_sale"] == 1 else ("nameserver" if k in POOL else None)
    isfree = d["cf_registrable"] == 1
    if ev and isfree: st["both"] += 1
    if ev:
        cur = iso({"lp": d["lp_currency"], "gd": None, "cf": d["cf_currency"]}.get(d["best_source"])) if d["best_price"] not in (None, "") else None
        v = num(d["best_price"]); pu = round(v * RATES[cur], 2) if (v is not None and cur in RATES) else None
        if d["best_price"] not in (None, ""): st["priced_best"] += 1
        if pu is not None: st["priced_usd"] += 1
        elif d["best_price"] not in (None, ""): st["price_unconverted"] += 1
        row = [d["name"]] + [d[s] or 0 for s in SETS] + [d["lp_marketplace"], d["lp_price"], d["lp_currency"], d["lp_url"], d["dns_parking_provider"], k,
               d["best_price"], d["best_source"], ev, pu, d["clen"], d["shape"], d["set4_part"], a.tag, cur]
        pb.append(row); pw.writerow(row); st["purch"] += 1; bump(st["ev"], ev); bump(st["cur"], cur); bump(st["pshape"], d["shape"]); bump(st["pset4"], d["set4_part"])
        for s in SETS: st["pset"][s] += 1 if d[s] == 1 else 0
    if isfree:
        ts = d["cf_checked_at"]
        if not (ts and ts.endswith("+04:00")):
            st["free_bad_ts"] += 1
            if ts:
                try: ts = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(TZ).isoformat(timespec="seconds")
                except Exception: pass
        rp = num(d["cf_reg_cost"]) if (d["cf_currency"] or "").upper() == "USD" else None
        bump(st["free_price"], f'{d["cf_currency"]} {d["cf_reg_cost"]}'); bump(st["free_renew"], f'{d["cf_currency"]} {d["cf_renew_cost"]}'); bump(st["free_tier"], d["cf_tier"])
        if d["dns_has_ns"] == 1 or d["lp_for_sale"] == 1: st["free_with_ns_or_sale"] += 1
        row = [d["name"], d["clen"]] + [d[s] or 0 for s in SETS] + [d["shape"], d["set4_part"], 1, ts, rp, "cloudflare", a.tag]
        fb.append(row); fw.writerow(row); st["free"] += 1; bump(st["fshape"], d["shape"]); bump(st["fset4"], d["set4_part"])
        for s in SETS: st["fset"][s] += 1 if d[s] == 1 else 0
    if len(pb) >= 50000: po.executemany(f"INSERT INTO app_names VALUES({','.join('?'*len(pcols))})", pb); pb = []
    if len(fb) >= 50000: fo.executemany(f"INSERT INTO free_names VALUES({','.join('?'*len(fcols))})", fb); fb = []
po.executemany(f"INSERT INTO app_names VALUES({','.join('?'*len(pcols))})", pb); fo.executemany(f"INSERT INTO free_names VALUES({','.join('?'*len(fcols))})", fb)
po.execute("CREATE INDEX ix_app_evidence ON app_names(evidence)"); po.commit(); fo.execute("CREATE INDEX ix_free_shape ON free_names(shape)"); fo.commit()
pf.close(); ff.close()
checks["purchasable_and_free_overlap"] = st["both"]
pi = po.execute("PRAGMA integrity_check").fetchone()[0]; fi = fo.execute("PRAGMA integrity_check").fetchone()[0]
pn = po.execute("SELECT count(*) FROM app_names").fetchone()[0]; fn = fo.execute("SELECT count(*) FROM free_names").fetchone()[0]
po.close(); fo.close()
now = datetime.datetime.now(TZ).isoformat(timespec="seconds")
srcs = {os.path.basename(s): sha(s) for s in a.stage}
base = {"tag": a.tag, "length": a.length, "generated_at": now, "generator": "tools/forsale/final_export.py (pass 1)", "sources": srcs,
        "candidates": os.path.basename(a.cands), "checks": checks}
pm = dict(base, kind="purchasable", table="app_names", columns=pcols, rows=st["purch"], db_rows=pn, integrity=pi,
          rule="lp_for_sale=1 (sale_page) OR ns_rules class in marketplace/parking/investor_portfolio (nameserver)",
          by_evidence=st["ev"], by_best_currency=st["cur"], with_price=st["priced_best"], with_price_usd=st["priced_usd"],
          price_not_convertible=st["price_unconverted"], by_set=st["pset"], by_set4_part=st["pset4"], by_shape_top=dict(sorted(st["pshape"].items(), key=lambda x: -x[1])[:15]),
          rates=RATES, rates_note=RATES_NOTE, sha256={"csv": sha(P + ".csv"), "db": sha(P + ".db")})
fm = dict(base, kind="registrable", table="free_names", columns=fcols, rows=st["free"], db_rows=fn, integrity=fi,
          rule="cf_registrable=1 (Cloudflare Registrar check: .com can be registered now); never goes to the voting pool/rounds",
          reg_price_source="per row from Cloudflare Registrar API response (registration_cost, currency) stored as cf_reg_cost/cf_currency",
          reg_price_distribution=st["free_price"], renew_price_distribution=st["free_renew"], cf_tier=st["free_tier"],
          cf_checked_at_not_plus0400=st["free_bad_ts"], free_with_ns_or_sale_page=st["free_with_ns_or_sale"],
          by_set=st["fset"], by_set4_part=st["fset4"], sha256={"csv": sha(F + ".csv"), "db": sha(F + ".db")})
json.dump(pm, open(P + ".manifest.json", "w"), indent=1); json.dump(fm, open(F + ".manifest.json", "w"), indent=1)
print(json.dumps({"purchasable": {k: pm[k] for k in ("rows", "db_rows", "integrity", "by_evidence", "by_best_currency", "with_price", "with_price_usd", "price_not_convertible", "sha256")},
                  "registrable": {k: fm[k] for k in ("rows", "db_rows", "integrity", "reg_price_distribution", "renew_price_distribution", "cf_tier", "cf_checked_at_not_plus0400", "sha256")},
                  "checks": checks}, indent=1))
