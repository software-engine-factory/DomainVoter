#!/usr/bin/env python3
"""verify_retry.py - independent second pass over the 2026-10-28 retry (does not use retry-rows-*.db or export_retry.py code).
  scan <pre.db> <post.db> <existing_export.csv> <ns_rules.json> <label>  -> verify-<label>.json beside post.db: retried set taken from
       the PRE copy (lp_status='error'), states read from the POST copy, expected NEW purchasable = (lp_for_sale=1 or pool NS) and not in the CSV.
  check <supplement.csv> <unified_new.db> <verify-*.json> ...  -> compares the supplementary CSV and the new unified copy with the scans."""
import sqlite3, sys, json, csv, os
csv.field_size_limit(1 << 30)
POOL = {"marketplace", "parking", "investor_portfolio"}; R = {"USD": 1.0, "EUR": 1.1188, "GBP": 1.3348}
if sys.argv[1] == "scan":
    pre, post, excsv, rules, label = sys.argv[2:7]
    pool = {r["provider"] for r in json.load(open(rules))["rules"] if r["class"] in POOL}
    first = {}
    for r in json.load(open(rules))["rules"]: first.setdefault(r["provider"], r["class"])
    pool = {p for p, k in first.items() if k in POOL}
    ex = set()
    with open(excsv, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f): ex.add(row["name"])
    a = sqlite3.connect(f"file:{pre}?mode=ro", uri=True)
    errs = {n for (n,) in a.execute("SELECT name FROM names WHERE lp_status='error'")}
    pre_pool = {n for (n, p) in a.execute("SELECT name, dns_parking_provider FROM names WHERE lp_status='error'") if p in pool}
    a.close()
    b = sqlite3.connect(f"file:{post}?mode=ro", uri=True); out = dict(label=label, retried=len(errs), status={}, sale_page=0, still_error=0, resolved=0,
        purchasable=0, in_existing=0, new=0, pool_ns_before=len(pre_pool), new_rows={}, post_lp_error_total=b.execute("SELECT count(*) FROM names WHERE lp_status='error'").fetchone()[0])
    for n, stt, fs, prov, bp, bs, lc, cc, lpp in b.execute("SELECT name, lp_status, lp_for_sale, dns_parking_provider, best_price, best_source, lp_currency, cf_currency, lp_price FROM names WHERE lp_status IN ('error','done','pending','in_flight','skipped')"):
        if n not in errs: continue
        out["status"][stt] = out["status"].get(stt, 0) + 1
        if stt == "error": out["still_error"] += 1
        else: out["resolved"] += 1
        if fs == 1: out["sale_page"] += 1
        ev = "sale_page" if fs == 1 else ("nameserver" if prov in pool else None)
        if not ev: continue
        out["purchasable"] += 1
        if n in ex: out["in_existing"] += 1; continue
        cur = (lc if bs == "lp" else cc if bs == "cf" else None) if bp not in (None, "") else None
        cur = {"$": "USD", "?": "EUR", "?": "GBP"}.get((cur or "").strip().upper(), (cur or "").strip().upper() or None)
        try: pu = round(float(str(bp).replace(",", "")) * R[cur], 2)
        except Exception: pu = None
        out["new"] += 1; out["new_rows"][n] = [ev, bp, pu]
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(post)), f"verify-{label}.json"), "w"))
    print(json.dumps({k: v for k, v in out.items() if k != "new_rows"}))
else:
    sup, uni = sys.argv[2:4]; scans = [json.load(open(p)) for p in sys.argv[4:]]
    exp = {}
    for s in scans: exp.update(s["new_rows"])
    got = {}
    with open(sup, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f): got[r["name"]] = [r["evidence"], r["best_price"] or None, float(r["price_usd"]) if r["price_usd"] else None]
    res = dict(expected=len(exp), in_csv=len(got), missing=sorted(set(exp) - set(got))[:20], extra=sorted(set(got) - set(exp))[:20],
               field_mismatch=[n for n in exp if n in got and [exp[n][0], exp[n][1], exp[n][2]] != got[n]][:20])
    u = sqlite3.connect(f"file:{uni}?mode=ro", uri=True)
    tag = os.path.basename(sup).replace("app_export_", "").replace(".csv", "")
    res["unified_rows_with_tag"] = u.execute("SELECT count(*) FROM names WHERE export_tag=?", (tag,)).fetchone()[0]
    res["unified_tag_not_purchasable"] = u.execute("SELECT count(*) FROM names WHERE export_tag=? AND purchasable<>1", (tag,)).fetchone()[0]
    bad = 0
    for n, (ev, bp, pu) in exp.items():
        r = u.execute("SELECT evidence, best_price, price_usd, purchasable FROM names WHERE name=?", (n,)).fetchone()
        if r is None or r[0] != ev or (r[1] or None) != bp or r[2] != pu or r[3] != 1: bad += 1
    res["unified_new_rows_mismatch"] = bad
    res["unified_lp_error_by_len_server"] = u.execute("SELECT length, server, count(*) FROM names WHERE lp_status='error' GROUP BY 1,2").fetchall()
    res["scans_post_lp_error"] = {s["label"]: s["post_lp_error_total"] for s in scans}
    res["ok"] = not res["missing"] and not res["extra"] and not res["field_mismatch"] and res["expected"] == res["in_csv"] == res["unified_rows_with_tag"] and bad == 0
    print(json.dumps(res))
