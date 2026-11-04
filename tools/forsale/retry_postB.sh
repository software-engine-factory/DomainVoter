#!/bin/sh
# postB.sh - wait for RETRY_DONE B-forsale5, then extract retried rows and run the independent scan
B=$HOME/forsale/data/backup-2026-10-28
while ! grep -q "RETRY_DONE B-forsale5" $B/retry-B-forsale5.log; do sleep 30; done
echo "$(date -Iseconds) retry done, extracting"
python3 $HOME/fsfinal/retry_extract.py $B/B-forsale5-post-retry-20261028.db $B/errnames-B-forsale5.txt B-forsale5
python3 $HOME/fsfinal/verify_retry.py scan $B/B-forsale5-pre-retry-20261028.db $B/B-forsale5-post-retry-20261028.db $HOME/fsfinal/ref/app_export_5L-2026-10-26.csv $HOME/forsale/ns_rules.json B-forsale5
echo "$(date -Iseconds) POSTB_DONE"