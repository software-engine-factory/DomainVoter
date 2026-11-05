"""requeue.py - one-off (2026-10-25): re-queue LP for names whose NS newly match an LP-enabled rule after ns_rules v2, and strong-marketplace names previously 'not for sale'.
Usage (inside image): FS_MACHINE=A python /data/requeue.py
"""
import sqlite3, sys, types, re, os, collections
src=open("/app/fspipe.py").read(); i=[m.start() for m in re.finditer(r"(?m)^\S.*argparse\.ArgumentParser", src)][0]
fp=types.ModuleType("fp"); fp.__file__="/app/fspipe.py"; exec(compile(src[:i],"/app/fspipe.py","exec"),fp.__dict__)
M=os.environ["FS_MACHINE"]; c=sqlite3.connect("/data/forsale.db", timeout=60)
rows=c.execute("SELECT name,dns_ns1,dns_ns2,dns_parking_provider,lp_status,lp_for_sale FROM names WHERE dns_status='done' AND dns_machine=?",(M,)).fetchall()
STRONG_REDO={"afternic","namefind","dan","brandbucket","atom","efty"}
chg=[];rq=collections.Counter();prov_cnt=collections.Counter();redo=collections.Counter()
for n,a,b,p,st,fs in rows:
    np_=fp.classify([x for x in (a,b) if x]); prov_cnt[np_]+=1
    want=fp.lp_wanted(np_); nst=st
    if want and st=="skipped": nst="pending"; rq[np_]+=1
    elif want and st=="done" and not fs and np_ in STRONG_REDO: nst="pending"; redo[np_]+=1
    if np_!=p or nst!=st: chg.append((np_,nst,n))
if "--apply" in sys.argv:
    c.executemany("UPDATE names SET dns_parking_provider=?, lp_status=?, lp_attempts=CASE WHEN lp_status!=? THEN 0 ELSE lp_attempts END WHERE name=?",[(p,s,s,n) for p,s,n in chg]); c.commit()
print("machine",M,"rows",len(rows),"changed",len(chg),"requeued_skipped",sum(rq.values()),"redo_done_negatives",sum(redo.values()),"applied" if "--apply" in sys.argv else "dry")
print("REQ",dict(rq.most_common())); print("REDO",dict(redo))
print("PROV",dict(prov_cnt.most_common(70)))
