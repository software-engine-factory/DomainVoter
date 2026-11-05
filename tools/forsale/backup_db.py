# usage: backup.py SRC DST  -> online sqlite backup (source opened read-only), integrity_check, counts, sha256
import sqlite3,sys,hashlib,json,os
src,dst=sys.argv[1],sys.argv[2]
if os.path.exists(dst): sys.exit("exists: "+dst)
s=sqlite3.connect(f"file:{src}?mode=ro",uri=True); d=sqlite3.connect(dst)
s.backup(d); d.execute("PRAGMA journal_mode=DELETE"); d.commit()
ic=d.execute("PRAGMA integrity_check").fetchone()[0]
n=d.execute("select count(*) from names").fetchone()[0]
st={k:dict(d.execute(f"select {k}_status,count(*) from names group by 1").fetchall()) for k in ("cf","dns","lp")}
d.close(); s.close()
h=hashlib.sha256()
with open(dst,"rb") as f:
    for b in iter(lambda:f.read(1<<20),b""): h.update(b)
print(json.dumps({"dst":dst,"integrity":ic,"rows":n,"status":st,"sha256":h.hexdigest(),"bytes":os.path.getsize(dst)}))
