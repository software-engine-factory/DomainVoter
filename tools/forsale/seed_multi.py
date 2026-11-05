#!/usr/bin/env python3
"""seed_multi.py - create/seed a multi-length fspipe DB (3L/5L) from candidates_<n>L.db. Idempotent (INSERT OR IGNORE).
Runs inside the fspipe:local image so it uses fspipe's SCHEMA:
  docker run --rm -v $PWD/data:/data -v $PWD:/w --entrypoint python fspipe:local /w/seed_multi.py \
     --db /data/forsale5.db --cand /data/candidates_5L.db --machine A --shard even --length 5
- Only this machine's shard is seeded (even/odd ord, or all), machine=<A|B>, so DNS/CF on each host own disjoint names.
- DNS-first gate: cf_status='skipped' at seed; trigger trg_cf_gate flips it to 'pending' only when DNS finishes with no NS (dns_has_ns=0).
- Stages (source_db): 3L -> '3L'; 5L -> '5L-s13' (set_1 or set_3), '5L-s4' (set_4), '5L-s5' (set_5).
  Only the first stage gets dns_status='pending'; later stages are 'skipped' until fs-multi.sh releases them in order.
- gd (GoDaddy) is 'skipped' everywhere.
"""
import argparse, json, sqlite3, os
ap = argparse.ArgumentParser(); ap.add_argument("--db"); ap.add_argument("--cand"); ap.add_argument("--machine")
ap.add_argument("--shard", choices=["even", "odd", "all"]); ap.add_argument("--length", type=int); a = ap.parse_args()
os.environ["FS_DB"] = a.db; os.environ["FS_MACHINE"] = a.machine
src = open("/app/fspipe.py").read(); g = {"__file__": "/app/fspipe.py", "__name__": "fspipe_lib"}
exec(src[:src.index("p = argparse.ArgumentParser()")], g)
c = g["db"]()
c.executescript("""CREATE TRIGGER IF NOT EXISTS trg_cf_gate AFTER UPDATE OF dns_status ON names
  WHEN NEW.dns_status='done' AND NEW.dns_has_ns=0 AND NEW.cf_status='skipped'
  BEGIN UPDATE names SET cf_status='pending' WHERE name=NEW.name; END;
CREATE INDEX IF NOT EXISTS ix_src ON names(source_db, dns_status);""")
c.execute("ATTACH ? AS cand", (a.cand,))
sh = {"even": "AND ord%2=0", "odd": "AND ord%2=1", "all": ""}[a.shard]
if a.length == 5:
    stage = "CASE WHEN set_1=1 OR set_3=1 THEN '5L-s13' WHEN set_4=1 THEN '5L-s4' WHEN set_5=1 THEN '5L-s5' END"
    first = "'5L-s13'"
else:
    stage = f"'{a.length}L'"; first = stage
before = c.execute("SELECT count(*) FROM names").fetchone()[0]
c.execute("BEGIN IMMEDIATE")
c.execute(f"""INSERT OR IGNORE INTO names(name,set_1_loose,set_2_persian,set_3_persian_wider_endings,set_4_recovered,set_5_multivowel,
  machine,cf_status,dns_status,lp_status,gd_status,source_db,ord)
  SELECT name,set_1,set_2,set_3,set_4,set_5,?, 'skipped', CASE WHEN {stage}={first} THEN 'pending' ELSE 'skipped' END,'skipped','skipped',{stage},ord
  FROM cand.candidates WHERE length=? {sh}""", (a.machine, a.length))
c.execute("COMMIT")
r = {"db": a.db, "before": before, "after": c.execute("SELECT count(*) FROM names").fetchone()[0],
     "by_stage": dict(c.execute("SELECT source_db||':'||dns_status,count(*) FROM names GROUP BY 1").fetchall()),
     "cand_rows": c.execute(f"SELECT count(*) FROM cand.candidates WHERE length=? {sh}", (a.length,)).fetchone()[0]}
print(json.dumps(r))
