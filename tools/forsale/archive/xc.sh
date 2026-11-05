# xc.sh - DNS cross-check: samples 250 has-NS + 250 no-NS rows owned by this host and compares with public resolvers (dig @1.1.1.1/8.8.8.8) and Verisign RDAP. Output /tmp/xc_out.txt.
# Usage: bash xc.sh
cd ~/forsale; command -v dig >/dev/null || { echo nodig; exit; }
M=$(docker inspect fs-dns --format '{{range .Config.Env}}{{println .}}{{end}}' | grep ^FS_MACHINE= | cut -d= -f2)
sqlite3 -version >/dev/null 2>&1 && Q="sqlite3 data/forsale.db" || Q="docker run --rm -i -v $HOME/forsale/data:/data --entrypoint python fspipe:local -c 'import sqlite3,sys;c=sqlite3.connect(\"/data/forsale.db\");[print(\"|\".join(str(x or \"\") for x in r)) for r in c.execute(sys.stdin.read())]'"
S="SELECT name,dns_ns1,dns_ns2 FROM names WHERE dns_status='done' AND dns_machine='$M'"
{ echo "$S AND dns_ns1 IS NOT NULL AND dns_ns1!='' ORDER BY random() LIMIT 250;" | eval $Q; echo "$S AND (dns_ns1 IS NULL OR dns_ns1='') ORDER BY random() LIMIT 250;" | eval $Q; } > /tmp/xs.txt
wc -l < /tmp/xs.txt
ag=0; n=0; while IFS='|' read d a b; do case $d in *.*) ;; *) d=$d.com;; esac; n=$((n+1)); r=$(i=$((n%2)); [ $i = 0 ] && R=1.1.1.1 || R=8.8.8.8; dig +time=3 +tries=2 +short NS "$d" @$R | tr A-Z a-z | sed 's/\.$//' | sort | tr '\n' ' ')
 a=$(echo "$a" | tr A-Z a-z | sed 's/\.$//')
 if [ -n "$a" ]; then cls=hasNS; echo " $r" | grep -q " $a " && ok=1 || ok=0
 else cls=noNS; if [ -z "$r" ]; then rd=$(curl -s -o /dev/null -w '%{http_code}' -m 10 https://rdap.verisign.com/com/v1/domain/$d); ok=1; [ "$rd" = 200 ] && { ns=$(curl -s -m 10 https://rdap.verisign.com/com/v1/domain/$d | grep -o '"ldhName":"[^"]*"' | wc -l); [ $ns -gt 1 ] && ok=0; }; else rd=-; ok=0; fi; fi
 echo "$cls $ok $d stored=$a pub=[$r] rdap=${rd:-}"; done < /tmp/xs.txt > /tmp/xc_out.txt
awk '{t[$1]++; g[$1]+=$2} END{for(k in t) print k, g[k]"/"t[k]}' /tmp/xc_out.txt; grep ' 0 ' /tmp/xc_out.txt | head -25; grep -c . /tmp/xc_out.txt
