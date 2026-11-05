#!/bin/sh
# fs-multi.sh - root cron every 5 min, one line per multi-length dir (forsale3, forsale5).
#   usage: fs-multi.sh <dir> <prefix> <dbfile> "<stages in order>"
#   e.g.   fs-multi.sh /home/kayhan/forsale5 fs5 forsale5.db "5L-s13 5L-s4 5L-s5"
# 1) restarts stopped containers <prefix>-cf / <prefix>-dns (compose, restart: unless-stopped);
# 2) releases the next stage for DNS only after this host's DNS for the previous stage is finished
#    (no pending/in_flight, no error with attempts<3), takes a local online backup + sha256 of the DB at
#    each stage boundary (data/stage-backups/), then restarts the dns container so it picks the new rows up;
# 3) writes one status line to data/multi.log. Work never depends on the PC or on an assistant session.
D="$1"; P="$2"; DBF="$3"; ST="$4"; cd "$D" || exit 1
systemctl is-active --quiet docker || systemctl start docker
R=""
for s in cf dns; do
  st=$(docker inspect -f '{{.State.Status}}' "$P-$s" 2>/dev/null || echo missing)
  [ "$st" = running ] || [ "$st" = restarting ] || { docker compose up -d --no-build "$s" >/dev/null 2>&1; R="$R $s($st)"; }
done
ACT=$(python3 - "data/$DBF" "$ST" "$R" <<'PY'
import sqlite3, sys, json, datetime, os, hashlib
db, stages, restarted = sys.argv[1], sys.argv[2].split(), sys.argv[3].strip()
c = sqlite3.connect(db, timeout=120, isolation_level=None); c.execute("PRAGMA busy_timeout=120000")
def q(s, *a): return c.execute(s, a).fetchall()
t = datetime.datetime.now().astimezone().isoformat(timespec="seconds"); act = ""
cnt = {s: dict(q("SELECT dns_status,count(*) FROM names WHERE source_db=? GROUP BY 1", s)) for s in stages}
rel = False
for i, s in enumerate(stages):
    if cnt[s].get("skipped", 0) == 0: continue
    prev = stages[:i]
    open_prev = q("SELECT count(*) FROM names WHERE source_db IN (%s) AND (dns_status IN ('pending','in_flight') OR (dns_status='error' AND dns_attempts<3))" % ",".join("?" * len(prev)), *prev)[0][0] if prev else 0
    if open_prev == 0:
        os.makedirs("data/stage-backups", exist_ok=True)
        b = "data/stage-backups/%s-before-%s-%s.db" % (os.path.basename(db)[:-3], s, t[:16].replace(":", ""))
        o = sqlite3.connect(b); c.backup(o); ok = o.execute("PRAGMA integrity_check").fetchone()[0]; o.close()
        h = hashlib.sha256(open(b, "rb").read()).hexdigest(); open(b + ".sha256", "w").write(h + "  " + os.path.basename(b) + "\n")
        c.execute("UPDATE names SET dns_status='pending' WHERE source_db=? AND dns_status='skipped'", (s,))
        act = "released %s (backup %s %s)" % (s, b, ok); rel = True
    break
fin = q("SELECT count(*) FROM names WHERE dns_status IN ('pending','in_flight','skipped') OR cf_status IN ('pending','in_flight') OR lp_status IN ('pending','in_flight')")[0][0]
if fin == 0 and not os.path.exists(db + ".final.done"):
    b = db[:-3] + "-final-" + t[:16].replace(":", "") + ".db"; o = sqlite3.connect(b); c.backup(o); o.close()
    open(b + ".sha256", "w").write(hashlib.sha256(open(b, "rb").read()).hexdigest() + "  " + os.path.basename(b) + "\n")
    open(db + ".final.done", "w").write(t); act = (act + " ALL DONE final backup " + b).strip()
summ = {s: cnt[s] for s in stages}
cf = dict(q("SELECT cf_status,count(*) FROM names GROUP BY 1")); lp = dict(q("SELECT lp_status,count(*) FROM names GROUP BY 1"))
line = "%s restarted=%s dns=%s cf=%s lp=%s %s" % (t, restarted or "-", json.dumps(summ), json.dumps(cf), json.dumps(lp), act)
open("data/multi.log", "a").write(line + "\n"); print("RESTART" if rel else "")
PY
)
[ "$ACT" = RESTART ] && docker restart "$P-dns" >/dev/null 2>&1
tail -n 3000 data/multi.log > data/multi.log.tmp && mv data/multi.log.tmp data/multi.log
