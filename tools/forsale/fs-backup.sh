#!/bin/sh
# Snapshot ./data/forsale.db (online SQLite backup), integrity-check, gzip, push to the peer over a restricted key.
# The peer's forced command (fs-recv-backup.sh) re-verifies, stores it and keeps the newest 24.
# usage: fs-backup.sh <peer-ip>      (cron every 10 min)
set -e
PEER="$1"; cd "$(dirname "$0")"; TS=$(date +%Y%m%d-%H%M); TMP=$(mktemp -d)
python3 - "$TMP/s.db" <<'PY'
import sqlite3, sys
s = sqlite3.connect("data/forsale.db"); d = sqlite3.connect(sys.argv[1]); s.backup(d)
r = d.execute("PRAGMA integrity_check").fetchone()[0]; assert r == "ok", r; d.close()
PY
gzip -6 -c "$TMP/s.db" > "$TMP/s.db.gz"; SHA=$(sha256sum "$TMP/s.db.gz" | cut -d' ' -f1)
OUT=$(ssh -i ~/.ssh/fs_backup -o BatchMode=yes -o StrictHostKeyChecking=accept-new "kayhan@$PEER" "$TS $SHA" < "$TMP/s.db.gz")
rm -rf "$TMP"; echo "$(date -Iseconds) $OUT" | tee -a data/backup.log
case "$OUT" in OK*) exit 0;; *) exit 1;; esac
