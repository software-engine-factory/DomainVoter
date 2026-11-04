#!/bin/sh
# postA.sh - 2026-10-28 retry: supplementary exports, new unified copy, independent check. Log: ~/fsfinal/logs/postA.log
set -e
F=$HOME/fsfinal; D=$HOME/forsale/data; BK=$D/backup-2026-10-28; R=$HOME/forsale/ns_rules.json
echo "start $(date -Is)"
if [ ! -f $D/app_export_3L-retry-2026-10-28.manifest.json ]; then
python3 $F/export_retry.py --rows $BK/retry-rows-A-forsale3.db --cands $HOME/forsale3/data/candidates_3L.db --rules $R --existing $D/app_export_3L-2026-10-26.db --tag 3L-retry-2026-10-28 --length 3 --outdir $D
fi
echo "EXPORT3_DONE $(date -Is)"
while [ ! -f $BK/B_ROWS_READY ]; do sleep 30; done
echo "B rows present $(date -Is)"
python3 $F/export_retry.py --rows $BK/retry-rows-A-forsale5.db --rows $BK/retry-rows-B-forsale5.db --cands $HOME/forsale5/data/candidates_5L.db --rules $R --existing $D/app_export_5L-2026-10-26.db --tag 5L-retry-2026-10-28 --length 5 --outdir $D
echo "EXPORT5_DONE $(date -Is)"
U=$BK/forsale_unified_3-4-5L-20261028.db
rm -f $U
python3 $F/unified_retry.py $D/backup-2026-10-27/forsale_unified_3-4-5L.db $U $R $BK/retry-rows-A-forsale3.db:A:3:3L-retry-2026-10-28 $BK/retry-rows-A-forsale5.db:A:5:5L-retry-2026-10-28 $BK/retry-rows-B-forsale5.db:B:5:5L-retry-2026-10-28
echo "UNIFIED_DONE $(date -Is)"
python3 $F/verify_retry.py check $D/app_export_3L-retry-2026-10-28.csv $U $BK/verify-A-forsale3.json
echo "CHECK3_DONE"
python3 $F/verify_retry.py check $D/app_export_5L-retry-2026-10-28.csv $U $BK/verify-A-forsale5.json $BK/verify-B-forsale5.json
echo "CHECK5_DONE"
sha256sum $U > $U.sha256
gzip -k -6 -f $U
sha256sum $U.gz > $U.gz.sha256
cd $D; sha256sum app_export_3L-retry-2026-10-28.* app_export_5L-retry-2026-10-28.* > $BK/retry-exports.sha256
echo "POSTA_DONE $(date -Is)"