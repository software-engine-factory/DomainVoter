"""recheck_nons.py - re-check names stored with no nameservers (one-off, 2026-10-25).

For every row with dns_has_ns=0 AND dns_machine=<--machine>, ask the .com registry
(a-m.gtld-servers.net, non-recursive, 3 rounds x 3 tries) and a public resolver
(1.1.1.1 / 8.8.8.8, second opinion). If the registry returns a delegation the row is
updated (has_ns, ns1/ns2, provider, lp_status=pending when the provider is LP-enabled).
Usage (inside the fspipe image, data at /data):
  python /data/recheck_nons.py --db /data/forsale.db --machine B [--apply] [--out /data/recheck_B.json]
"""
import os, sys, json, asyncio, argparse, sqlite3, random
os.environ["DNS_MODE"] = "tld"; sys.path.insert(0, "/app")
import types
F = types.ModuleType("F"); F.__file__ = "/app/fspipe.py"  # fspipe has no __main__ guard: load only its library part
exec(open("/app/fspipe.py").read().split("\np = argparse.ArgumentParser()")[0], F.__dict__)
import dns.message, dns.asyncquery, dns.rdatatype

async def pub(name):
    for w in ("1.1.1.1", "8.8.8.8", "9.9.9.9"):
        try:
            r = await dns.asyncquery.udp(dns.message.make_query(name, "NS"), w, timeout=3)
            return dns.rcode.to_text(r.rcode()), sorted({x.to_text().rstrip(".").lower() for rr in r.answer if rr.rdtype == dns.rdatatype.NS for x in rr})
        except Exception: await asyncio.sleep(0.3)
    return "TIMEOUT", None

async def main(a):
    c = sqlite3.connect(a.db, timeout=60)
    rows = [r[0] for r in c.execute("select name from names where dns_has_ns=0 and dns_machine=?", (a.machine,))]
    rate = F.Rate(); rate.qps = 40; sem = asyncio.Semaphore(30); res = {}
    async def one(n):
        async with sem:
            reg = None
            for rnd in range(3):
                try: reg = await F.dq(rate, n + ".com", "NS"); break
                except Exception as e: reg = ("FAIL", None, str(e)); await asyncio.sleep(1 + rnd)
            p = await pub(n + ".com")
            res[n] = {"reg_rc": reg[0], "reg_ns": reg[1], "pub_rc": p[0], "pub_ns": p[1]}
    await asyncio.gather(*(one(n) for n in rows))
    st = {"checked": len(rows), "now_has_ns": 0, "still_no_ns": 0, "reg_fail": 0, "pub_disagree": 0, "lp_requeued": 0, "providers": {}}
    upd = []
    for n, r in res.items():
        if r["reg_rc"] == "FAIL": st["reg_fail"] += 1; continue
        ns = r["reg_ns"] or []
        if bool(ns) != bool(r["pub_ns"]) and r["pub_rc"] != "TIMEOUT": st["pub_disagree"] += 1
        if not ns: st["still_no_ns"] += 1; continue
        prov = F.classify(ns); lp = F.lp_wanted(prov); st["now_has_ns"] += 1; st["lp_requeued"] += lp
        st["providers"][str(prov)] = st["providers"].get(str(prov), 0) + 1
        upd.append((ns[0], ns[1] if len(ns) > 1 else None, prov, F.now(), "pending" if lp else "skipped", n))
    if a.apply:
        c.executemany("update names set dns_has_ns=1, dns_ns1=?, dns_ns2=?, dns_parking_provider=?, dns_checked_at=?, dns_attempts=dns_attempts+1, dns_machine='A', lp_status=? where name=?", upd); c.commit()
    json.dump({"stats": st, "results": res}, open(a.out, "w"))
    print(json.dumps(st))
ap = argparse.ArgumentParser(); ap.add_argument("--db"); ap.add_argument("--machine"); ap.add_argument("--apply", action="store_true"); ap.add_argument("--out", default="/data/recheck.json")
asyncio.run(main(ap.parse_args()))
