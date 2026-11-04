# deploy.sh - one-off deploy of fspipe v2 + ns_rules.json on a host (backs up fspipe.py to data/, rebuilds image, restarts dns with --no-deps).
# Usage: bash deploy.sh  (run as kayhan on A or B, files staged in ~/fsv2)
set -e; cd ~/forsale; T=$(date +%H%M)
cd ~/fsv2; [ -f old.py ] || cp ~/forsale/fspipe.py old.py; md5sum old.py; cp old.py fspipe.py; python3 patch3.py fspipe.py
cp fspipe.py data/fspipe.py.bak3-$T; cp ~/fsv2/fspipe.py fspipe.py; cp ~/fsv2/ns_rules.json ns_rules.json; cp ~/fsv2/requeue.py data/requeue.py
grep -q 'COPY fspipe.py ns_rules.json' Dockerfile || sed -i 's/^COPY fspipe.py \.$/COPY fspipe.py ns_rules.json ./' Dockerfile
grep COPY Dockerfile; md5sum fspipe.py ns_rules.json Dockerfile
docker compose build dns >/dev/null 2>&1 && echo built
M=$(grep '^FS_MACHINE' .env | cut -d= -f2); M=${M:-$(docker inspect fs-dns --format '{{range .Config.Env}}{{println .}}{{end}}' | grep ^FS_MACHINE= | cut -d= -f2)}; echo machine=$M
docker run --rm -e FS_MACHINE=$M -v ~/forsale/data:/data --entrypoint python fspipe:local /data/requeue.py
