#!/bin/sh
# Root cron, every 5 min: restart any stopped stage container, write a heartbeat row + log line.
# usage: fs-watchdog.sh "<services>"   e.g. "cf gd" on A, "cf dns gd" on B
cd "$(dirname "$0")"; SVCS="$1"; RESTARTED=""
systemctl is-active --quiet docker || systemctl start docker
for s in $SVCS; do
  st=$(docker inspect -f '{{.State.Status}}' "fs-$s" 2>/dev/null || echo missing)
  [ "$st" = running ] || [ "$st" = restarting ] || { docker compose up -d "$s" >/dev/null 2>&1; RESTARTED="$RESTARTED $s($st)"; }
done
STATE=$(for s in $SVCS; do printf '%s=%s ' "$s" "$(docker inspect -f '{{.State.Status}}' "fs-$s" 2>/dev/null || echo missing)"; done)
python3 - "$STATE" "$RESTARTED" <<'PY' >> data/watchdog.log 2>&1
import json, os, sqlite3, sys, datetime
c = sqlite3.connect("data/forsale.db", timeout=60); c.execute("PRAGMA busy_timeout=60000")
m = open(".env").read().split("FS_MACHINE=")[1].split()[0]
cnt = {s: dict(c.execute(f"SELECT {s}_status,count(*) FROM names GROUP BY 1").fetchall()) for s in ("cf", "dns", "lp", "gd")}
lb = open("data/backup.log").read().splitlines()[-1] if os.path.exists("data/backup.log") else None
t = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
c.execute("INSERT INTO heartbeat(at,machine,containers,restarted,counts,last_backup) VALUES(?,?,?,?,?,?)", (t, m, sys.argv[1].strip(), sys.argv[2].strip(), json.dumps(cnt), lb)); c.commit()
print(t, m, sys.argv[1].strip(), "restarted:", sys.argv[2].strip() or "-", "cf_done", cnt["cf"].get("done", 0), "dns_done", cnt["dns"].get("done", 0), "gd_done", cnt["gd"].get("done", 0))
PY
tail -n 5000 data/watchdog.log > data/watchdog.log.tmp && mv data/watchdog.log.tmp data/watchdog.log
