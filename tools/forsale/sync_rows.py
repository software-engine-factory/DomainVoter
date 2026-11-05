#!/usr/bin/env python3
"""sync_rows.py - copy the dns_* and lp_* columns of chosen names from one forsale DB to another.

Used to keep B consistent with the final store on A after a re-check (e.g. recheck_nons.py).
  dump : write {name: {col: value}} for names listed in --names (one per line or a recheck JSON)
  apply: update those rows in --db (rows must already exist; nothing is inserted)
Usage (inside the image):
  python /data/sync_rows.py dump  --db /data/forsale.db --names /data/recheck_B_applied.json --out /data/sync_B.json
  python /data/sync_rows.py apply --db /data/forsale.db --rows  /data/sync_B.json
"""
import argparse, json, sqlite3
COLS = ["dns_status", "dns_has_ns", "dns_ns1", "dns_ns2", "dns_parking_provider", "dns_checked_at", "dns_attempts", "dns_machine",
        "lp_status", "lp_for_sale", "lp_marketplace", "lp_price", "lp_currency", "lp_url", "lp_checked_at", "lp_attempts", "lp_machine",
        "forsale_any", "best_price", "best_source"]
ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["dump", "apply"]); ap.add_argument("--db"); ap.add_argument("--names")
ap.add_argument("--rows"); ap.add_argument("--out"); a = ap.parse_args()
c = sqlite3.connect(a.db, timeout=60)
if a.cmd == "dump":
    t = open(a.names).read()
    n = [k for k, v in json.loads(t)["results"].items() if v["reg_ns"]] if t.lstrip().startswith("{") else t.split()
    out = {r[0]: dict(zip(COLS, r[1:])) for r in c.execute(f"SELECT name,{','.join(COLS)} FROM names WHERE name IN ({','.join('?'*len(n))})", n)}
    json.dump(out, open(a.out, "w")); print("dumped", len(out))
else:
    rows = json.load(open(a.rows))
    cur = c.executemany(f"UPDATE names SET {','.join(k + '=?' for k in COLS)} WHERE name=?", [[v[k] for k in COLS] + [n] for n, v in rows.items()])
    c.commit(); print("applied", cur.rowcount, "of", len(rows))
