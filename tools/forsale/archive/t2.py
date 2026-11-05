"""t2.py - LP detector validation: runs old vs new landing() on a labelled sample and prints agreement/precision.
Usage: python3 t2.py < sample.txt   (needs aiohttp, dnspython; old.py/fspipe.py side by side)
"""
import asyncio, sys, aiohttp, importlib.util, os, sqlite3, random, collections, json
os.environ.setdefault("FS_DATA","/tmp")
import types, re as _re
def load(p,n):
    src=open(p).read(); i=[m.start() for m in _re.finditer(r"(?m)^\S.*argparse\.ArgumentParser", src)][0]
    m=types.ModuleType(n); m.__file__=p; exec(compile(src[:i],p,"exec"),m.__dict__); return m
new=load("/w/fspipe.py","new"); old=load("/w/old.py","old")
c=sqlite3.connect("file:/data/forsale.db?mode=ro",uri=True)
per=int(sys.argv[1]); provs=sys.argv[2].split(",")
S=[("ijig","label"),("aaab","label"),("aaaf","label")]
for p in provs:
    S+= [(r[0],p) for r in c.execute("SELECT name FROM names WHERE dns_parking_provider=? ORDER BY random() LIMIT ?",(p,per))]
if "hosting" in sys.argv[3:]:
    S+= [(r[0],"cloudflare_ctrl") for r in c.execute("SELECT name FROM names WHERE dns_ns1 LIKE '%.ns.cloudflare.com' ORDER BY random() LIMIT ?",(per,))]
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
res=collections.defaultdict(lambda:[0,0,0,0]); rows=[]
async def main():
    async with aiohttp.ClientSession(headers=UA, connector=aiohttp.TCPConnector(limit=150, ttl_dns_cache=300)) as s:
        sem=asyncio.Semaphore(120)
        async def one(n,p):
            async with sem:
                a=await old.landing(s,n+".com"); b=await new.landing(s,n+".com")
            r=res[p]; r[0]+=1; r[1]+=bool(a[2]); r[2]+=bool(b[2]); r[3]+= (b[6] is not None)
            rows.append((p,n,a[2],b[2],b[3],(b[1] or "")[:90],b[6]))
        await asyncio.gather(*(one(n,p) for n,p in S))
asyncio.run(main())
print("provider n old_sale new_sale err")
for p,r in sorted(res.items(),key=lambda x:-x[1][2]/max(1,x[1][0])): print(p,*r)
json.dump(rows,open("/w/rows_%s.json"%sys.argv[1],"w"))
for x in rows:
    if x[0] in("label",) or (x[2]!=x[3]): print("D",*x)
