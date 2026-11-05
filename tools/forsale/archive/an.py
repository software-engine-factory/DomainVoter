"""an.py - one-off analysis of the merged DB (2026-10-25): stage status, merge conflicts, provider classes, for-sale pool stats; writes /data/forsale_pool_merged.csv.
Usage (on A): docker run --rm -v ~/forsale/data:/data --entrypoint python fspipe:local /data/an.py
"""
import sqlite3, json, csv, statistics, re, sys
sys.path.insert(0,"/app")
c=sqlite3.connect("/data/forsale.db"); q=lambda s:c.execute(s).fetchall()
print("rows",q("select count(*) from names"))
for st in ("cf","dns","lp","gd"):
    print(st, q(f"select {st}_status, {st}_machine is null, count(*) from names group by 1,2"))
print("machine null", q("select count(*) from names where machine is null"))
print("conflicts", q("select stage,count(*) from merge_conflicts group by 1"))
for r in q("select name,local_value,other_value from merge_conflicts limit 4"): print(" ",r)
print("conf ord", q("select min(n.ord),max(n.ord),sum(n.ord between 20500 and 21500) from merge_conflicts m join names n using(name)"))
R=json.load(open("/app/ns_rules.json")); cls={}
for r in R["rules"]: cls.setdefault(r["provider"], r["class"])
prov=q("select dns_parking_provider,count(*) from names where dns_parking_provider is not null group by 1 order by 2 desc")
bycls={}
for p,n in prov: k=cls.get(p,"?"); bycls[k]=bycls.get(k,0)+n
print("by_class",bycls); print("by_provider_top40",prov[:40])
print("lp_for_sale by mk", q("select lp_marketplace,count(*) from names where lp_for_sale=1 group by 1 order by 2 desc"))
print("lp_for_sale total", q("select count(*) from names where lp_for_sale=1"))
def num(s):
    if not s: return None
    m=re.search(r"[\d][\d,]*(\.\d+)?", str(s)); return float(m.group(0).replace(",","")) if m else None
pr=[(num(p),cu,n,mk) for n,p,cu,mk in q("select name,lp_price,lp_currency,lp_marketplace from names where lp_for_sale=1 and lp_price is not null and lp_price!=''")]
pr=[x for x in pr if x[0]]
print("priced",len(pr), "currencies", {x[1] for x in pr})
usd=sorted([x for x in pr if (x[1] or "USD").upper()=="USD"])
v=[x[0] for x in usd]
if v: print("USD n",len(v),"min",v[0],"median",statistics.median(v),"max",v[-1]); print("cheapest",usd[:10])
print("forsale_any", q("select count(*) from names where forsale_any=1"))
print("gd_listed", q("select count(*) from names where gd_listed=1"))
pool_cls=[p for p,k in cls.items() if k in ("marketplace","parking","investor_portfolio")]
ph=",".join("?"*len(pool_cls))
W=f"(lp_for_sale=1 OR dns_parking_provider IN ({ph}))"
rows=c.execute(f"select * from names where {W} order by ord",pool_cls).fetchall()
cols=[d[0] for d in c.execute("select * from names limit 0").description]
print("pool",len(rows))
print("sets", c.execute(f"""select case when set_5_multivowel=1 and (set_1_loose+set_2_persian+set_3_persian_wider_endings+set_4_recovered)=0 then '5 only'
 when set_4_recovered=1 and (set_1_loose+set_2_persian+set_3_persian_wider_endings)=0 then '4 (no 1-3)'
 when (set_1_loose+set_2_persian+set_3_persian_wider_endings)>0 then '1-3' else 'none' end k, count(*), sum(lp_for_sale=1) from names where {W} group by 1""",pool_cls).fetchall())
print("all sets", q("select sum(set_1_loose or set_2_persian or set_3_persian_wider_endings), sum(set_4_recovered), sum(set_5_multivowel) from names"))
print("cf_registrable in pool", c.execute(f"select count(*) from names where {W} and cf_registrable=1",pool_cls).fetchall(), "cf_registrable all", q("select count(*) from names where cf_registrable=1"))
with open("/data/forsale_pool_merged.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow(cols+["provider_class"]); i=cols.index("dns_parking_provider")
    for r in rows: w.writerow(list(r)+[cls.get(r[i],"")])
