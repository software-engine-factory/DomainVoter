#!/usr/bin/env python3
"""One-time migration: old ~/cf-check DBs (A + B) + v3 CSV -> new flat forsale.db. Old DBs are only read."""
import csv, json, os, re, sqlite3, sys
csvp, olda, oldb, out = sys.argv[1:5]
SETS = ("set_1_loose", "set_2_persian", "set_3_persian_wider_endings", "set_4_recovered", "set_5_multivowel")
sys.argv = ["fspipe", "status"]; os.environ["FS_DATA"] = os.path.dirname(out)
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fspipe.py")).read()
schema = re.search(r'SCHEMA = """(.*?)"""', src, re.S).group(1)
assert not os.path.exists(out), "target exists"
c = sqlite3.connect(out); c.executescript(schema)
rows = list(csv.DictReader(open(csvp, encoding="utf-8-sig"))); tb = lambda v: 1 if str(v).lower() == "true" else 0
c.executemany(f"INSERT INTO names(name,{','.join(SETS)},ord) VALUES(?,?,?,?,?,?,?)", [(r["name"], *[tb(r[f]) for f in SETS], i) for i, r in enumerate(rows)])
F = "registrable,tier,reason,currency,registration_cost,renewal_cost,checked_at,attempts"
def pull(path, machine_for_pending, label):
    o = sqlite3.connect(path); n = {"done": 0, "moved_b": 0, "pending": 0, "error": 0}
    for name, st, *v in o.execute(f"SELECT name,status,{F} FROM names"):
        if st == "done":
            c.execute("UPDATE names SET cf_status='done',cf_registrable=?,cf_tier=?,cf_reason=?,cf_currency=?,cf_reg_cost=?,cf_renew_cost=?,cf_checked_at=?,cf_attempts=coalesce(?,0),cf_machine=? WHERE name=?", (*v, label, name)); n["done"] += 1
        elif st == "moved_b": c.execute("UPDATE names SET machine='B' WHERE name=?", (name,)); n["moved_b"] += 1
        elif machine_for_pending:
            c.execute("UPDATE names SET machine=?, cf_status=CASE WHEN cf_status='done' THEN 'done' ELSE ? END, cf_attempts=coalesce(?,0) WHERE name=?",
                      (machine_for_pending, "error" if st == "error" else "pending", v[-1], name)); n["error" if st == "error" else "pending"] += 1
    return o, n
oa, na = pull(olda, "A", "A"); ob, nb = pull(oldb, "B", "B")
# rows done on A among sets 4/5 -> machine A; B's rows -> B
for (name,) in ob.execute("SELECT name FROM names"): c.execute("UPDATE names SET machine='B' WHERE name=?", (name,))
c.execute("UPDATE names SET machine='A' WHERE machine IS NULL AND (set_4_recovered=1 OR set_5_multivowel=1)")
tot = c.execute("SELECT count(*) FROM names").fetchone()[0]; a_now = c.execute("SELECT count(*) FROM names WHERE machine='A'").fetchone()[0]
need_a = max(0, (tot + 1) // 2 - a_now)
free = [r[0] for r in c.execute("SELECT name FROM names WHERE machine IS NULL ORDER BY ord")]
c.executemany("UPDATE names SET machine='A' WHERE name=?", [(x,) for x in free[:need_a]])
c.execute("UPDATE names SET machine='B' WHERE machine IS NULL")
for (x,) in c.execute("SELECT name FROM names WHERE cf_registrable=1").fetchall():
    c.execute("UPDATE names SET best_source='cf', best_price=cf_reg_cost WHERE name=?", (x,))
def reqs(o, machine, key):
    k = 0
    for ts, bs, doms, code, ms, err, rl in o.execute("SELECT ts,batch_size,domains,http_code,latency_ms,error,rl_headers FROM requests"):
        m = re.search(r"r=(\d+)", rl or ""); names = ",".join(d.removesuffix(".com") for d in (doms or "").split(","))
        c.execute("INSERT INTO requests(stage,machine,key_label,batch_id,names,attempt,http_code,error,ratelimit_remaining,started_at,finished_at,outcome) VALUES('cf',?,?,'legacy',?,1,?,?,?,?,?,?)",
                  (machine, key, names, code, err, int(m.group(1)) if m else None, ts, ts, "error" if err else "ok")); k += 1
    for r in o.execute("SELECT started_at,stopped_at,stop_reason,recovered_in_flight,requests,names_done,names_error,limiter_interval_s,last_request_at,hostname FROM run_state"):
        c.execute("INSERT INTO run_state(stage,machine,started_at,stopped_at,stop_reason,recovered_in_flight,requests,names_done,names_error,rate_setting,last_at,hostname) VALUES('cf',?,?,?,?,?,?,?,?,?,?,?)", (machine, *r))
    return k
ka, kb = reqs(oa, "A", "cf1"), reqs(ob, "B", "cf2"); c.commit()
q = lambda s: c.execute(s).fetchall()
rep = {"names": tot, "from_A": na, "from_B": nb, "requests_copied": {"A": ka, "B": kb},
       "cf_by_machine_status": q("SELECT machine,cf_status,count(*) FROM names GROUP BY 1,2"),
       "machine_split": q("SELECT machine,count(*) FROM names GROUP BY 1"),
       "check_old_done_total": oa.execute("SELECT count(*) FROM names WHERE status='done'").fetchone()[0] + ob.execute("SELECT count(*) FROM names WHERE status='done'").fetchone()[0],
       "new_done_total": q("SELECT count(*) FROM names WHERE cf_status='done'")[0][0], "integrity": q("PRAGMA integrity_check")[0][0]}
print(json.dumps(rep, indent=1))
