#!/bin/sh
# retry.sh <dir> <container> <dbfile> <label>  - pre-retry backup, then 2 scoped landing-page retry rounds, then post-retry backup
set -u
D=$1; C=$2; DBF=$3; L=$4
BK=$HOME/forsale/data/backup-2026-10-28; mkdir -p $BK; cd $BK
LOG=$BK/retry-$L.log
echo "$(date -Iseconds) start $L" >> $LOG
python3 $HOME/fsfinal/backup.py $D/data/$DBF $L-pre-retry-20261028.db >> $LOG 2>&1 || { echo BACKUP_FAILED >> $LOG; exit 1; }
sha256sum $L-pre-retry-20261028.db > $L-pre-retry-20261028.db.sha256
python3 - $L-pre-retry-20261028.db $BK/errnames-$L.txt <<'PY' >> $LOG
import sqlite3,sys
c=sqlite3.connect(f"file:{sys.argv[1]}?mode=ro",uri=True)
n=[r[0] for r in c.execute("select name from names where lp_status='error' and lp_attempts=3 order by name")]
open(sys.argv[2],"w").write("\n".join(n)+"\n"); print("error_rows",len(n))
PY
for A in 3 4; do
  echo "$(date -Iseconds) round attempts=$A" >> $LOG
  docker exec -e FS_REQUEUE_ERRORS=1 -e "FS_REQUEUE_SQL=AND lp_status='error' AND lp_attempts=$A" $C python /app/fspipe.py dns > $BK/round-$L-a$A.log 2>&1
  echo "$(date -Iseconds) round attempts=$A exit=$?" >> $LOG
  grep -E "requeued|stopped" $BK/round-$L-a$A.log >> $LOG
done
python3 $HOME/fsfinal/backup.py $D/data/$DBF $L-post-retry-20261028.db >> $LOG 2>&1
sha256sum $L-post-retry-20261028.db > $L-post-retry-20261028.db.sha256
gzip -k -6 $L-pre-retry-20261028.db $L-post-retry-20261028.db
sha256sum $L-pre-retry-20261028.db.gz $L-post-retry-20261028.db.gz > $L-gz.sha256
echo "$(date -Iseconds) RETRY_DONE $L" >> $LOG