#!/bin/sh
# fs-status.sh - one-screen status of every for-sale run on this host (read-only).
for d in /home/kayhan/forsale /home/kayhan/forsale3 /home/kayhan/forsale5; do
  [ -d $d ] || continue; echo "== $d"
  docker ps -a --format '{{.Names}} {{.Status}}' | grep -E "^fs$(basename $d | tr -dc 0-9)-(cf|dns) " 
  db=$(ls $d/data/forsale*.db 2>/dev/null | grep -E 'forsale[35]?\.db$' | head -1)
  python3 - "$db" <<'PY'
import sqlite3, sys
c = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True)
for r in c.execute("""SELECT source_db, count(*), total(dns_status='done'), total(dns_status IN ('pending','in_flight')), total(dns_status='skipped'),
  total(dns_status='done' AND dns_has_ns=0), total(cf_status='done'), total(cf_status IN ('pending','in_flight')), total(cf_registrable=1),
  total(lp_status='done'), total(lp_status IN ('pending','in_flight')), total(lp_for_sale=1)
  FROM names WHERE source_db NOT LIKE 'forsale%' AND source_db IS NOT NULL AND (source_db LIKE '%L%' OR source_db LIKE 'gap%') GROUP BY 1"""):
    s, n, dd, dp, dw, nf, cd, cp, reg, ld, lpn, fs = [r[0]] + [int(x or 0) for x in r[1:]]
    print(f"  {s:22} names={n:>8} dns_done={dd:>8} dns_todo={dp:>8} waiting={dw:>8} no_ns={nf:>7} ({100*nf/max(dd,1):.1f}%) cf_done={cd:>7} cf_todo={cp:>7} free={reg:>7} lp_done={ld:>7} lp_todo={lpn:>6} for_sale={fs:>6}")
PY
  [ -f $d/data/multi.log ] && tail -n 1 $d/data/multi.log | cut -c1-40
done