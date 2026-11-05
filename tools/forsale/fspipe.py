#!/usr/bin/env python3
"""For-sale pipeline, one flat `names` table per host. Stages: cf, dns (+lp landing), gd. Each stage resumable on its own.
usage: fspipe.py {cf|dns|gd} [--service] [--limit N] | gd-probe a,b | status | export [--all|--only registrable|flagged] | merge-from DB [--label L]
  (run inside the fspipe:local image: compose services cf/dns/gd, or ./fs <cmd>; see README.md)
"""
import argparse, asyncio, csv, json, os, random, re, signal, socket, sqlite3, sys, threading, time, urllib.request, urllib.error
from collections import deque
from datetime import datetime, timezone, timedelta
DATA = os.environ.get("FS_DATA", "/data"); DB = os.environ.get("FS_DB") or os.path.join(DATA, "forsale.db"); TZ = timezone(timedelta(hours=4))
MACHINE = os.environ.get("FS_MACHINE", "A"); assert MACHINE in ("A", "B")
DB_LABEL = os.environ.get("FS_DB_LABEL", "forsale-" + MACHINE)
SETS = ("set_1_loose", "set_2_persian", "set_3_persian_wider_endings", "set_4_recovered", "set_5_multivowel")
STAGES = ("cf", "dns", "lp", "gd")
def now(): return datetime.now(TZ).isoformat(timespec="seconds")
SCHEMA = """
CREATE TABLE IF NOT EXISTS names(
  name TEXT PRIMARY KEY,
  set_1_loose INT DEFAULT 0, set_2_persian INT DEFAULT 0, set_3_persian_wider_endings INT DEFAULT 0, set_4_recovered INT DEFAULT 0, set_5_multivowel INT DEFAULT 0,
  machine TEXT CHECK(machine IN ('A','B')),
  cf_status TEXT DEFAULT 'pending' CHECK(cf_status IN ('pending','in_flight','done','error','skipped')),
  cf_registrable INT, cf_tier TEXT, cf_reason TEXT, cf_currency TEXT, cf_reg_cost TEXT, cf_renew_cost TEXT, cf_checked_at TEXT, cf_attempts INT DEFAULT 0,
  dns_status TEXT DEFAULT 'pending' CHECK(dns_status IN ('pending','in_flight','done','error','skipped')),
  dns_has_ns INT, dns_ns1 TEXT, dns_ns2 TEXT, dns_parking_provider TEXT, dns_checked_at TEXT, dns_attempts INT DEFAULT 0,
  lp_status TEXT DEFAULT 'skipped' CHECK(lp_status IN ('pending','in_flight','done','error','skipped')),
  lp_for_sale INT, lp_marketplace TEXT, lp_price TEXT, lp_currency TEXT, lp_url TEXT, lp_checked_at TEXT, lp_attempts INT DEFAULT 0,
  gd_status TEXT DEFAULT 'pending' CHECK(gd_status IN ('pending','in_flight','done','error','skipped')),
  gd_listed INT, gd_price TEXT, gd_currency TEXT, gd_checked_at TEXT, gd_attempts INT DEFAULT 0,
  forsale_any INT DEFAULT 0, best_price TEXT, best_source TEXT,
  cf_machine TEXT, dns_machine TEXT, lp_machine TEXT, gd_machine TEXT, source_db TEXT, ord INT);
CREATE INDEX IF NOT EXISTS ix_cf ON names(cf_status, machine, ord);
CREATE INDEX IF NOT EXISTS ix_dns ON names(dns_status, ord);
CREATE INDEX IF NOT EXISTS ix_lp ON names(lp_status, ord);
CREATE INDEX IF NOT EXISTS ix_gd ON names(gd_status, machine, ord);
CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY, stage TEXT, machine TEXT, key_label TEXT, batch_id TEXT, names TEXT, attempt INT,
  http_code INT, error TEXT, ratelimit_remaining INT, started_at TEXT, finished_at TEXT, outcome TEXT);
CREATE INDEX IF NOT EXISTS ix_req ON requests(stage, id);
CREATE TABLE IF NOT EXISTS heartbeat(id INTEGER PRIMARY KEY, at TEXT, machine TEXT, containers TEXT, restarted TEXT, counts TEXT, last_backup TEXT);
CREATE TABLE IF NOT EXISTS merge_log(id INTEGER PRIMARY KEY, source_db TEXT, at TEXT, last_request_id INT, report TEXT);
CREATE TABLE IF NOT EXISTS merge_conflicts(name TEXT, stage TEXT, source_db TEXT, local_value TEXT, other_value TEXT, at TEXT, PRIMARY KEY(name, stage, source_db));
CREATE TABLE IF NOT EXISTS run_state(run_id INTEGER PRIMARY KEY, stage TEXT, machine TEXT, hostname TEXT, started_at TEXT, stopped_at TEXT,
  stop_reason TEXT, recovered_in_flight INT, requests INT DEFAULT 0, names_done INT DEFAULT 0, names_error INT DEFAULT 0, rate_setting REAL, last_at TEXT);
"""
def db():
    c = sqlite3.connect(DB, timeout=60, isolation_level=None, check_same_thread=False)
    c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA busy_timeout=60000"); c.executescript(SCHEMA); return c

DERIVE = """UPDATE names SET
  forsale_any = (coalesce(lp_for_sale,0)=1 OR coalesce(gd_listed,0)=1),
  best_source = CASE WHEN gd_price IS NOT NULL AND (lp_price IS NULL OR CAST(replace(gd_price,',','') AS REAL) <= CAST(replace(lp_price,',','') AS REAL)) THEN 'gd'
                     WHEN lp_price IS NOT NULL THEN 'lp' WHEN cf_registrable=1 THEN 'cf' END,
  best_price = CASE WHEN gd_price IS NOT NULL AND (lp_price IS NULL OR CAST(replace(gd_price,',','') AS REAL) <= CAST(replace(lp_price,',','') AS REAL)) THEN gd_price
                    WHEN lp_price IS NOT NULL THEN lp_price WHEN cf_registrable=1 THEN cf_reg_cost END
  WHERE name=?"""

class Run:
    def __init__(s, c, stage, rate):
        s.c, s.stage = c, stage
        cols = {"lp": "lp_status", "dns": "dns_status", "cf": "cf_status", "gd": "gd_status"}[stage]
        r = c.execute(f"UPDATE names SET {cols}='pending' WHERE {cols}='in_flight'").rowcount
        # no redos: requeueing old error rows on startup is OFF unless FS_REQUEUE_ERRORS=1; FS_REQUEUE_SQL can scope it (e.g. "AND source_db='3L'")
        e = c.execute(f"UPDATE names SET {cols}='pending' WHERE {cols}='error' AND {stage}_attempts<5 " + os.environ.get("FS_REQUEUE_SQL", "")).rowcount if os.environ.get("FS_REQUEUE_ERRORS") == "1" else 0; c.commit()
        if e: print(f"{stage} requeued {e} error rows (attempts<5)", flush=True)
        c.execute("INSERT INTO run_state(stage,machine,hostname,started_at,recovered_in_flight,rate_setting) VALUES(?,?,?,?,?,?)",
                  (stage, MACHINE, socket.gethostname(), now(), r, rate))
        s.id = c.execute("SELECT last_insert_rowid()").fetchone()[0]; print(f"{stage} run_id={s.id} recovered_in_flight={r}", flush=True)
    def tick(s, req=0, done=0, err=0, rate=None):
        s.c.execute("UPDATE run_state SET requests=requests+?, names_done=names_done+?, names_error=names_error+?, rate_setting=coalesce(?,rate_setting), last_at=? WHERE run_id=?",
                    (req, done, err, rate, now(), s.id))
    def stop(s, reason): s.c.execute("UPDATE run_state SET stopped_at=?, stop_reason=? WHERE run_id=?", (now(), reason, s.id)); print(f"{s.stage} stopped: {reason}", flush=True)

def log_req(c, stage, key, batch, names, attempt, code, err, rlrem, t0, outcome):
    c.execute("INSERT INTO requests(stage,machine,key_label,batch_id,names,attempt,http_code,error,ratelimit_remaining,started_at,finished_at,outcome) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
              (stage, MACHINE, key, batch, ",".join(names), attempt, code, err, rlrem, t0, now(), outcome))

def claim(c, lock, col, n, extra=""):
    with lock:
        c.execute("BEGIN IMMEDIATE")
        rows = [r[0] for r in c.execute(f"SELECT name FROM names WHERE ({col}_status='pending' OR ({col}_status='error' AND {col}_attempts<3)) {extra} ORDER BY {col}_status='error', ord LIMIT ?", (n,))]
        c.executemany(f"UPDATE names SET {col}_status='in_flight' WHERE name=?", [(x,) for x in rows]); c.execute("COMMIT"); return rows

def idle(service, stop):
    if service:
        print("queue empty; idling (service mode)", flush=True)
        t = time.time()
        while not stop() and time.time() - t < 900: time.sleep(5)
        if not stop(): print("idle 15 min; exiting so Docker restarts me and re-checks the queue (in-run claims retry errors with attempts<3; older error rows are requeued at start-up only if FS_REQUEUE_ERRORS=1, attempts<5, scoped by FS_REQUEUE_SQL)", flush=True); sys.exit(0)

# ---------------- CF ----------------
CF_API = "https://api.cloudflare.com/client/v4/accounts/{}/registrar/domain-check"
def cmd_cf(a):
    tok, acct, label = os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("CF_ACCOUNT_ID"), os.environ.get("CF_KEY_LABEL", "cf1")
    if not tok or not acct: sys.exit("missing CLOUDFLARE_API_TOKEN / CF_ACCOUNT_ID")
    c = db(); lock = threading.Lock(); W, CAP = 60.0, int(os.environ.get("CF_WINDOW_CAP", "30"))
    st = {"stop": False, "fail": 0, "pause": 0, "interval": W / CAP}; sent = deque(); R = Run(c, "cf", CAP)
    signal.signal(signal.SIGTERM, lambda *_: st.update(stop=True)); signal.signal(signal.SIGINT, lambda *_: st.update(stop=True))
    def acquire():
        while not st["stop"]:
            with lock:
                t = time.time()
                while sent and t - sent[0] > W: sent.popleft()
                wait = max(st["pause"] - t, (sent[-1] + st["interval"] - t) if sent else 0, (sent[0] + W - t) if len(sent) >= CAP else 0)
                if wait <= 0: sent.append(t); return True
            time.sleep(min(wait, 2))
        return False
    def worker():
        while not st["stop"]:
            ns = claim(c, lock, "cf", 20, f"AND machine='{MACHINE}'")
            if not ns: return
            if not acquire():
                with lock: c.executemany("UPDATE names SET cf_status='pending' WHERE name=? AND cf_status='in_flight'", [(x,) for x in ns])
                return
            t0 = now(); code = js = None; err = None; hdr = {}
            req = urllib.request.Request(CF_API.format(acct), data=json.dumps({"domains": [x + ".com" for x in ns]}).encode(), method="POST",
                  headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json", "User-Agent": "fspipe/1"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r: code, body, hdr = r.status, r.read(), r.headers
            except urllib.error.HTTPError as e: code, body, hdr = e.code, e.read(), e.headers
            except Exception as e: body = b""; err = repr(e)[:200]
            try: js = json.loads(body)
            except Exception: js = None
            rl = (hdr.get("ratelimit") or "") if hdr else ""; m = re.search(r"r=(\d+)", rl); rem = int(m.group(1)) if m else None
            res = {d["name"].lower()[:-4]: d for d in js["result"]["domains"]} if code == 200 and js and js.get("success") else {}
            if not res: err = err or f"HTTP {code}: " + json.dumps((js or {}).get("errors"))[:200]
            ts = now(); ok = 0
            with lock:
                c.execute("BEGIN IMMEDIATE")
                for x in ns:
                    d = res.get(x)
                    if d is not None:
                        p = d.get("pricing") or {}; ok += 1
                        c.execute("UPDATE names SET cf_status='done', cf_registrable=?, cf_tier=?, cf_reason=?, cf_currency=?, cf_reg_cost=?, cf_renew_cost=?, cf_checked_at=?, cf_attempts=cf_attempts+1, cf_machine='"+MACHINE+"' WHERE name=?",
                                  (int(bool(d.get("registrable"))), d.get("tier"), d.get("reason"), p.get("currency"), p.get("registration_cost"), p.get("renewal_cost"), ts, x))
                        if d.get("registrable"): c.execute(DERIVE, (x,))
                    else: c.execute("UPDATE names SET cf_status=?, cf_attempts=cf_attempts+1, cf_machine='"+MACHINE+"' WHERE name=?", ("error" if res else "pending", x))
                log_req(c, "cf", label, f"cf-{R.id}", ns, 1, code, err, rem, t0, "ok" if ok == len(ns) else ("partial" if ok else "error"))
                c.execute("COMMIT"); R.tick(1, ok, len(ns) - ok, st["interval"])
                if code == 429 or (code and code >= 500) or not res:
                    st["interval"] = min(st["interval"] * 2, 30); ra = hdr.get("retry-after") if hdr else None
                    st["fail"] += 1; back = min(5 * 2 ** st["fail"], 600)  # exponential backoff, never exit on transient errors
                    st["pause"] = time.time() + max(float(ra) if ra and ra.isdigit() else 0, 60 if code == 429 else 0, back)
                    if code in (401, 403): st["pause"] = time.time() + 1800
                else:
                    st["interval"] = max(W / CAP, st["interval"] * 0.9); st["fail"] = 0
                    m2 = re.search(r"t=(\d+)", rl)
                    if rem is not None and rem <= 1 and m2: st["pause"] = max(st["pause"], time.time() + int(m2.group(1)) + 0.5)
            print(f"{ts} cf {label} http={code} n={len(ns)} ok={ok} r={rem}" + (f" err={err}" if err else ""), flush=True)
    th = [threading.Thread(target=worker) for _ in range(2)]; [t.start() for t in th]
    while any(t.is_alive() for t in th): time.sleep(0.5)
    if st["fail"] >= 10: sys.exit(3)
    R.stop("signal" if st["stop"] else "queue_empty"); idle(a.service and not st["stop"], lambda: st["stop"])

# ---------------- DNS + landing ----------------
RESOLVERS = os.environ.get("DNS_RESOLVERS", "1.1.1.1,1.0.0.1,8.8.8.8,8.8.4.4,9.9.9.9,149.112.112.112,208.67.222.222,208.67.220.220").split(",")
# DNS_MODE=tld: ask the .com gTLD servers (a-m.gtld-servers.net) directly, non-recursive. They answer every .com name
# authoritatively (referral NS for registered, NXDOMAIN otherwise), no lame-delegation SERVFAILs and no public-resolver throttling.
DNS_MODE = os.environ.get("DNS_MODE", "recursive")
GTLD = ["192.5.6.30","192.33.14.30","192.26.92.30","192.31.80.30","192.12.94.30","192.35.51.30","192.42.93.30","192.54.112.30","192.43.172.30","192.48.79.30","192.52.178.30","192.41.162.30","192.55.83.30"]
if DNS_MODE == "tld": RESOLVERS = GTLD
DNS_SHARD_SQL = os.environ.get("DNS_SHARD_SQL", "")  # e.g. "AND ord>21000 AND ord%2=0" so each name is owned by exactly one machine
DNS_BATCH = int(os.environ.get("DNS_BATCH", "200"))
LP_WEAK = os.environ.get("LP_WEAK", "0") == "1"  # 0: landing pages only for marketplace/parking NS, not registrar-default DNS
LP_TIMEOUT = float(os.environ.get("LP_TIMEOUT", "8"))
QPS0, QPSMAX, QPSMIN = (float(os.environ.get(k, d)) for k, d in (("DNS_QPS_START", "50"), ("DNS_QPS_MAX", "200"), ("DNS_QPS_MIN", "10")))
HTTPC = int(os.environ.get("HTTP_CONCURRENCY", "40"))
# NS substring -> provider. Providers listed in WEAK are registrar default DNS (landing page decides); the rest are parking/marketplace NS.
NS_RULES_FILE = os.environ.get("NS_RULES_FILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ns_rules.json"))
_R = json.load(open(NS_RULES_FILE)); NS_RULES_VERSION = _R["version"]
NS_RULES = [(r["pattern"], r["provider"], r["class"]) for r in _R["rules"]]
PROV_LP = {}
for r in _R["rules"]: PROV_LP[r["provider"]] = PROV_LP.get(r["provider"], False) or r["lp"]
def lp_wanted(prov): return bool(prov) and (LP_WEAK or PROV_LP.get(prov, False))
SALE_RE = re.compile(r"(domain|this domain|domain name)[^<]{0,60}(is|may be|might be)\s+for\s+sale|buy (this|the) domain|make (an|a) offer|buy now|available for purchase|"
                     r"purchase this domain|inquire about this domain|domain for sale|get this domain|is listed for sale", re.I)
MKT = {"afternic": "afternic", "dan.com": "dan", "undeveloped": "dan", "sedo": "sedo", "atom.com": "atom", "squadhelp": "atom", "hugedomains": "hugedomains",
       "godaddy": "godaddy", "spaceship": "spaceship", "namecheap": "namecheap", "efty": "efty", "epik": "epik", "uniregistry": "uniregistry", "bodis": "bodis",
       "parkingcrew": "parkingcrew", "above.com": "above", "buydomains": "buydomains", "brandbucket": "brandbucket", "domainmarket": "domainmarket", "sav.com": "sav",
       "dynadot": "dynadot", "brandpa": "brandpa"}
PRICE_RE = re.compile(r"(US\$|USD|EUR|GBP|\$|€|£)\s?([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{2,7})(?:\.[0-9]{2})?(?![0-9])")
def _m(h, pat): return (h == pat or h.endswith("." + pat)) if "." in pat else pat in h
def classify(ns):
    weak = None
    for h in ns:
        for pat, p, cl in NS_RULES:
            if _m(h, pat):
                if cl != "registrar_default": return p
                weak = weak or p
    return weak

class Rate:
    def __init__(s): s.qps = QPS0; s.next = time.monotonic(); s.ok = s.err = 0
    async def take(s):
        t = time.monotonic(); s.next = max(s.next, t) + 1 / s.qps; d = s.next - 1 / s.qps - t
        if d > 0: await asyncio.sleep(d)
    def tune(s):
        n = s.ok + s.err; e = s.err
        if n >= 50:
            r = s.err / n
            if r > 0.05: s.qps = max(QPSMIN, s.qps * 0.7)
            elif r < 0.01: s.qps = min(QPSMAX, s.qps * 1.1)
        s.ok = s.err = 0; return e, n

async def dq(rate, name, rtype):
    import dns.message, dns.asyncquery, dns.rcode, dns.flags, dns.rdatatype
    last = None
    for att in range(3):
        await rate.take(); where = random.choice(RESOLVERS)
        try:
            q = dns.message.make_query(name, rtype)
            if DNS_MODE == "tld": q.flags &= ~dns.flags.RD
            r = await dns.asyncquery.udp(q, where, timeout=2 if DNS_MODE == "tld" else 3)
            if r.flags & dns.flags.TC: r = await dns.asyncquery.tcp(q, where, timeout=5)
            rc = dns.rcode.to_text(r.rcode())
            if rc in ("SERVFAIL", "REFUSED") and att < 2: last = f"{rc}@{where}"; continue
            rate.ok += 1; t = dns.rdatatype.from_text(rtype)
            return rc, sorted({x.to_text().rstrip(".").lower() for rr in (r.answer + r.authority if DNS_MODE == "tld" else r.answer) if rr.rdtype == t for x in rr}), att + 1
        except Exception as e: rate.err += 1; last = f"{type(e).__name__}@{where}"; await asyncio.sleep(0.2 * (att + 1))
    raise RuntimeError(last)

SALE_HOSTS = {"forsale.godaddy.com": "afternic", "afternic.com": "afternic", "dan.com": "dan", "undeveloped.com": "dan", "sedo.com": "sedo", "atom.com": "atom",
    "squadhelp.com": "atom", "hugedomains.com": "hugedomains", "buydomains.com": "buydomains", "brandbucket.com": "brandbucket", "brandpa.com": "brandpa",
    "efty.com": "efty", "uniregistry.com": "uniregistry", "domainmarket.com": "domainmarket", "venture.com": "venture", "domainagents.com": "domainagents",
    "brandsly.com": "brandsly", "perfectdomain.com": "perfectdomain", "spaceship.com": "spaceship", "sav.com": "sav", "epik.com": "epik", "escrow.com": "escrow",
    "domainnamesales.com": "domainnamesales", "smartname.com": "smartname", "mailbank.com": "mailbank", "digimedia.com": "digimedia", "juming.com": "juming",
    "dn.com": "dn_com", "4cun.com": "4cun", "aftermarket.com": "aftermarket", "domainlore.com": "domainlore", "namecheap.com/market": "namecheap",
    "dynadot.com/market": "dynadot", "porkbun.com/market": "porkbun", "squadhelp": "atom", "brandipns.com": "brandip", "brandip.com": "brandip"}
SALE_PATH = re.compile(r"/forsale|for-?sale|/buy-?(this-)?domain|/lander|/listing|/domain-details|/search/details|/marketplace|/market/|/inquire|/make-?offer|/buynow", re.I)
HOP_RE = re.compile(r"""(?:window\.|document\.|top\.)?location(?:\.href)?\s*=\s*["']([^"']{1,300})["']|location\.replace\(\s*["']([^"']{1,300})["']|http-equiv=["']?refresh["']?[^>]*?url=([^"'>\s]{1,300})""", re.I)
SRC_RE = re.compile(r"""(?:src|href|action|content)\s*=\s*["']((?:https?:)?//[^"']{1,300})["']""", re.I)
def _host_hit(u):
    ul = u.lower(); h = re.sub(r"^(?:https?:)?//", "", ul).split("/")[0].split(":")[0]
    for k, v in SALE_HOSTS.items():
        if "/" in k:
            if k in ul: return v
        elif h == k or h.endswith("." + k): return v
    return None
async def landing(sess, d):
    import aiohttp
    from urllib.parse import urljoin
    err = None
    for scheme in ("http", "https"):
        try:
            url = f"{scheme}://{d}/"; chain = []; body = ""; status = None; text = ""; txt_hit = False; embeds = []
            for hop in range(3):
                async with sess.get(url, allow_redirects=True, ssl=False, timeout=aiohttp.ClientTimeout(total=LP_TIMEOUT)) as r:
                    chain += [str(h.url) for h in r.history] + [str(r.url)]; status = r.status
                    body = (await r.content.read(400_000)).decode("utf-8", "replace"); fu = str(r.url)
                text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", body, flags=re.S | re.I)
                txt_hit = txt_hit or bool(SALE_RE.search(text)); embeds += SRC_RE.findall(body)
                if any(_host_hit(u) for u in chain): break
                m = HOP_RE.search(body)
                if not m or len(text.strip()) > 3000: break
                nxt = urljoin(fu, (m.group(1) or m.group(2) or m.group(3)).strip())
                if nxt in chain: break
                url = nxt
            fl = fu.lower(); low = (fl + " " + body).lower()
            chain_mk = next((x for x in (_host_hit(u) for u in chain) if x), None)
            embed_mk = next((x for x in (_host_hit(u) for u in embeds) if x), None)
            if not embed_mk and "wsimg.com/parking-lander" in body: embed_mk = "godaddy_lander"
            sale = bool(chain_mk) or txt_hit or (bool(embed_mk) and embed_mk != "godaddy_lander" and len(text.strip()) < 1500) or any(_host_hit(u) and SALE_PATH.search(u) for u in chain)
            mk = chain_mk or embed_mk or next((v for k, v in MKT.items() if k in fl), None) or next((v for k, v in MKT.items() if k in low), None)
            price = cur = None
            if sale:
                for m in PRICE_RE.finditer(text):
                    ctx = text[max(0, m.start() - 160): m.end() + 60].lower()
                    if any(k in ctx for k in ("buy", "price", "purchase", "offer", "for sale")):
                        cur = {"$": "USD", "US$": "USD", "€": "EUR", "£": "GBP"}.get(m.group(1), m.group(1)); price = m.group(2).replace(",", ""); break
            return status, fu[:500], int(sale), mk, price, cur, None
        except Exception as e: err = f"{scheme}:{type(e).__name__}"
    return None, None, None, None, None, None, err

async def dns_main(a):
    import aiohttp
    c = db(); lock = threading.Lock(); rate = Rate(); stop = asyncio.Event(); loop = asyncio.get_running_loop()
    for s in (signal.SIGTERM, signal.SIGINT): loop.add_signal_handler(s, stop.set)
    Rd = Run(c, "dns", QPS0); Rl = Run(c, "lp", HTTPC); cnt = {"dns": 0, "lp": 0}; lim = a.limit
    async def one(x):
        t0 = now(); code = None
        try:
            rc, ns, att = await dq(rate, x + ".com", "NS")
            prov = classify(ns); has = int(bool(ns))
            c.execute("UPDATE names SET dns_status='done', dns_has_ns=?, dns_ns1=?, dns_ns2=?, dns_parking_provider=?, dns_checked_at=?, dns_attempts=dns_attempts+1, dns_machine='"+MACHINE+"',"
                      " lp_status=? WHERE name=?", (has, ns[0] if ns else None, ns[1] if len(ns) > 1 else None, prov, now(), "pending" if lp_wanted(prov) else "skipped", x))
            log_req(c, "dns", "resolver", f"dns-{Rd.id}", [x], att, None, None if rc in ("NOERROR", "NXDOMAIN") else rc, None, t0, rc); Rd.tick(1, 1)
        except Exception as e:
            c.execute("UPDATE names SET dns_status='error', dns_attempts=dns_attempts+1, dns_machine='"+MACHINE+"' WHERE name=?", (x,))
            log_req(c, "dns", "resolver", f"dns-{Rd.id}", [x], 3, None, str(e)[:200], None, t0, "error"); Rd.tick(1, 0, 1)
        cnt["dns"] += 1
    async def dns_loop():
        while not stop.is_set() and not (lim and cnt["dns"] >= lim):
            b = claim(c, lock, "dns", min(DNS_BATCH, lim - cnt["dns"]) if lim else DNS_BATCH, DNS_SHARD_SQL)
            if not b: break
            e0 = cnt.get("err", 0); await asyncio.gather(*(one(x) for x in b))
            bad = [r[0] for r in c.execute(f"SELECT name FROM names WHERE dns_status='error' AND name IN ({','.join('?'*len(b))})", b)]
            if len(bad) > len(b) // 2:  # looks like an outage, not bad names: give the attempts back, back off exponentially
                c.executemany("UPDATE names SET dns_status='pending', dns_attempts=max(0,dns_attempts-1) WHERE name=?", [(x,) for x in bad])
                cnt["out"] = cnt.get("out", 0) + 1; w = min(5 * 2 ** cnt["out"], 600); print(f"{now()} dns outage? {len(bad)}/{len(b)} errors; sleeping {w}s", flush=True)
                try: await asyncio.wait_for(stop.wait(), w)
                except asyncio.TimeoutError: pass
            else: cnt["out"] = 0
        c.execute("UPDATE names SET dns_status='pending' WHERE dns_status='in_flight' " + DNS_SHARD_SQL)
    async def lp_loop(dt):
        sem = asyncio.Semaphore(HTTPC)
        async with aiohttp.ClientSession(headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"},
                                         connector=aiohttp.TCPConnector(limit=HTTPC, ttl_dns_cache=60)) as sess:
            async def page(x):
                async with sem:
                    t0 = now(); hs, fu, sale, mk, pr, cu, err = await landing(sess, x + ".com")
                    st = "done" if hs is not None else "error"
                    c.execute("UPDATE names SET lp_status=?, lp_for_sale=?, lp_marketplace=?, lp_price=?, lp_currency=?, lp_url=?, lp_checked_at=?, lp_attempts=lp_attempts+1, lp_machine='"+MACHINE+"' WHERE name=?",
                              (st, sale, mk, pr, cu, fu, now(), x)); c.execute(DERIVE, (x,))
                    log_req(c, "landing", "http", f"lp-{Rl.id}", [x], 1, hs, err, None, t0, "forsale" if sale else ("ok" if hs else "error")); Rl.tick(1, int(st == "done"), int(st != "done"))
                    cnt["lp"] += 1
            while not stop.is_set():
                b = claim(c, lock, "lp", HTTPC * 2)
                if not b:
                    if dt.done(): break
                    await asyncio.sleep(2); continue
                await asyncio.gather(*(page(x) for x in b))
        c.execute("UPDATE names SET lp_status='pending' WHERE lp_status='in_flight'")
    async def ticker():
        while True:
            await asyncio.sleep(10); e, n = rate.tune(); Rd.tick(rate=round(rate.qps, 1))
            print(f"{now()} dns qps={rate.qps:.1f} dns_done={cnt['dns']} lp_done={cnt['lp']} dns_err_10s={e}/{n}", flush=True)
    tk = asyncio.create_task(ticker()); dt = asyncio.create_task(dns_loop()); await asyncio.gather(dt, lp_loop(dt)); tk.cancel()
    why = "signal" if stop.is_set() else ("limit" if lim else "queue_empty"); Rd.stop(why); Rl.stop(why)
    if a.service and not stop.is_set():
        print("idle (service mode)", flush=True); await stop.wait()

# ---------------- GoDaddy ----------------
GD_URL = os.environ.get("GD_URL", "https://api.godaddy.com/v1/customers/MY/aftermarket/listings/available")
GDH = {}
def gd_call(key, names, incl=True):
    u = GD_URL + ("?includes=listing" if incl else "")
    req = urllib.request.Request(u, data=json.dumps({"domains": [x + ".com" for x in names]}).encode(), method="POST",
          headers={"Authorization": "sso-key " + key, "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "fspipe/1"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: code, body = r.status, r.read(); GDH.clear(); GDH.update({k.lower(): v for k, v in r.headers.items()})
    except urllib.error.HTTPError as e: code, body = e.code, e.read(); GDH.clear(); GDH.update({k.lower(): v for k, v in (e.headers or {}).items()})
    except Exception as e: return None, None, repr(e)[:200]
    try: return code, json.loads(body), None
    except Exception: return code, None, body[:200].decode("utf-8", "replace")
def gd_parse(js):
    out = {}
    for e in (js or {}).get("availabilities", []) if isinstance(js, dict) else []:
        d = str(e.get("domainName", "")).lower()
        if not d.endswith(".com"): continue
        lst = e.get("listing") if isinstance(e.get("listing"), dict) else e
        pr = next((lst.get(k) for k in ("price", "buyNowPrice", "listPrice", "salePrice", "amount") if lst.get(k) not in (None, "")), None)
        if isinstance(pr, dict): cu = pr.get("currency") or pr.get("currencyCode"); pr = pr.get("amount") or pr.get("value")
        else: cu = lst.get("currency") or lst.get("currencyCode")
        out[d[:-4]] = (str(e.get("status", "")), None if pr is None else str(pr), cu, sorted(e.keys()) + (sorted(lst.keys()) if lst is not e else []))
    return out
def cmd_gd_probe(a):
    key = os.environ[a.key_env]; code, js, err = gd_call(key, [x.strip().lower().removesuffix(".com") for x in a.names.split(",")])
    print(json.dumps({"http": code, "error": err, "parsed": gd_parse(js)}, indent=1))
    print("full_response:", json.dumps(js)[:3000])
def cmd_gd(a):
    key, label = os.environ.get("GODADDY_SSO"), os.environ.get("GD_KEY_LABEL", "gd1")
    if not key or ":" not in key: sys.exit("missing GODADDY_SSO")
    c = db(); lock = threading.Lock(); gap = 60 / float(os.environ.get("GD_PER_MIN", "40")); R = Run(c, "gd", 60 / gap); st = {"stop": False, "fail": 0}
    signal.signal(signal.SIGTERM, lambda *_: st.update(stop=True)); nxt = 0
    while not st["stop"]:
        ns = claim(c, lock, "gd", 50, f"AND machine='{MACHINE}'")
        if not ns: break
        time.sleep(max(0, nxt - time.time())); nxt = time.time() + gap; t0 = now()
        code, js, err = gd_call(key, ns); res = gd_parse(js) if code == 200 else {}
        if code != 200: err = err or f"HTTP {code}: {json.dumps(js)[:200]}"
        ts = now(); c.execute("BEGIN IMMEDIATE")
        for x in ns:
            r = res.get(x)
            if r:
                s, pr, cu, _ = r
                c.execute("UPDATE names SET gd_status='done', gd_listed=?, gd_price=?, gd_currency=?, gd_checked_at=?, gd_attempts=gd_attempts+1, gd_machine='"+MACHINE+"' WHERE name=?",
                          (int(s.upper() not in ("UNAVAILABLE", "")), pr, cu, ts, x)); c.execute(DERIVE, (x,))
            else: c.execute("UPDATE names SET gd_status=?, gd_attempts=gd_attempts+1, gd_machine='"+MACHINE+"' WHERE name=?", ("error" if res else "pending", x))
        log_req(c, "gd", label, f"gd-{R.id}", ns, 1, code, err, None, t0, "ok" if len(res) == len(ns) else ("partial" if res else "error")); c.execute("COMMIT")
        R.tick(1, len(res), len(ns) - len(res)); st["fail"] = 0 if res else st["fail"] + 1
        print(f"{ts} gd {label} http={code} n={len(ns)} ok={len(res)} listed={sum(1 for v in res.values() if v[0].upper()!='UNAVAILABLE')}" + (f" err={err}" if err else ""), flush=True)
        try: rem = int(GDH.get("ratelimit-remaining", "")); rst = float(GDH.get("ratelimit-reset", "0") or 0)
        except ValueError: rem, rst = None, 0
        c.execute("UPDATE requests SET ratelimit_remaining=? WHERE id=(SELECT max(id) FROM requests WHERE stage='gd')", (rem,))
        if rem is not None and rem < 10: nxt = max(nxt, time.time() + rst + 1)
        if code == 429: nxt = time.time() + random.uniform(60, 120); print(f"{now()} gd 429 ({'html' if js is None else 'json'}) backing off", flush=True); continue
        if not res:  # transient (network/429/5xx) or auth: back off exponentially, never exit
            nxt = time.time() + (1800 if code in (401, 403) else max(60 if code == 429 else 0, min(5 * 2 ** st["fail"], 600)))
    R.stop("signal" if st["stop"] else "queue_empty"); idle(a.service and not st["stop"], lambda: st["stop"])

# ---------------- status / export ----------------
def cmd_status(a):
    c = db(); q = lambda s, *p: c.execute(s, p).fetchall(); out = {"at": now(), "machine": MACHINE, "total": q("SELECT count(*) FROM names")[0][0]}
    for s in ("cf", "dns", "lp", "gd"):
        scope = f" WHERE machine='{MACHINE}'" if s in ("cf", "gd") else ""
        cnt = dict(q(f"SELECT {s}_status,count(*) FROM names{scope} GROUP BY 1"))
        rs = q("SELECT run_id,started_at,stopped_at,stop_reason,requests,names_done,names_error,rate_setting,last_at FROM run_state WHERE stage=? AND machine=? ORDER BY run_id DESC LIMIT 1", s, MACHINE)
        stage = "landing" if s == "lp" else s
        w = q("SELECT min(started_at),max(finished_at),count(*),sum(length(names)-length(replace(names,',',''))+1) FROM (SELECT * FROM requests WHERE stage=? AND machine=? ORDER BY id DESC LIMIT 2000)", stage, MACHINE)[0]
        rate = None
        if w[0] and w[1] and w[0] != w[1]:
            secs = (datetime.fromisoformat(w[1]) - datetime.fromisoformat(w[0])).total_seconds(); rate = round(w[3] / secs * 60, 1) if secs > 0 else None
        left = cnt.get("pending", 0) + cnt.get("in_flight", 0)
        out[s] = {"counts": cnt, "names_per_min": rate, "eta_min": round(left / rate, 1) if rate else None,
                  "run": dict(zip(("run_id", "started", "stopped", "reason", "requests", "done", "errors", "rate_setting", "last_at"), rs[0])) if rs else None}
    out["cf"]["registrable"] = q("SELECT count(*) FROM names WHERE cf_registrable=1")[0][0]
    out["cf"]["pricing_missing_registrable"] = q("SELECT count(*) FROM names WHERE cf_registrable=1 AND (cf_currency IS NULL OR cf_reg_cost IS NULL OR cf_renew_cost IS NULL)")[0][0]
    out["dns"]["no_ns"] = q("SELECT count(*) FROM names WHERE dns_status='done' AND dns_has_ns=0")[0][0]
    out["dns"]["by_provider"] = dict(q("SELECT dns_parking_provider,count(*) FROM names WHERE dns_parking_provider IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 25"))
    out["lp"]["for_sale"] = dict(q("SELECT coalesce(lp_marketplace,'?'),count(*) FROM names WHERE lp_for_sale=1 GROUP BY 1 ORDER BY 2 DESC"))
    out["lp"]["with_price"] = q("SELECT count(*) FROM names WHERE lp_price IS NOT NULL")[0][0]
    out["gd"]["listed"] = q("SELECT count(*) FROM names WHERE gd_listed=1")[0][0]
    out["forsale_any"] = q("SELECT count(*) FROM names WHERE forsale_any=1")[0][0]
    out["by_set"] = {f: dict(zip(("names", "cf_done", "cf_registrable", "dns_done", "forsale_any"),
                     q(f"SELECT count(*),sum(cf_status='done'),sum(cf_registrable=1),sum(dns_status='done'),sum(forsale_any) FROM names WHERE {f}=1")[0])) for f in SETS}
    out["last_errors"] = [dict(zip(("stage", "at", "http", "error"), r)) for r in q("SELECT stage,finished_at,http_code,error FROM requests WHERE error IS NOT NULL ORDER BY id DESC LIMIT 5")]
    open(os.path.join(DATA, "status.json"), "w").write(json.dumps(out, indent=2)); print(json.dumps(out, indent=2))

COLS = ["name", *SETS, "machine", "cf_status", "cf_registrable", "cf_tier", "cf_reason", "cf_currency", "cf_reg_cost", "cf_renew_cost", "cf_checked_at",
        "dns_status", "dns_has_ns", "dns_ns1", "dns_ns2", "dns_parking_provider", "dns_checked_at", "lp_status", "lp_for_sale", "lp_marketplace", "lp_price",
        "lp_currency", "lp_url", "lp_checked_at", "gd_status", "gd_listed", "gd_price", "gd_currency", "gd_checked_at", "forsale_any", "best_price", "best_source"]
BOOL = {*SETS, "cf_registrable", "dns_has_ns", "lp_for_sale", "gd_listed", "forsale_any"}
def cmd_export(a):
    c = db(); out = os.path.join(DATA, "exports"); os.makedirs(out, exist_ok=True)
    w = "" if a.all else (" WHERE cf_registrable=1" if a.only == "registrable" else
         " WHERE cf_registrable=1 OR forsale_any=1 OR (dns_parking_provider IS NOT NULL AND dns_parking_provider NOT LIKE '%\\_dns' ESCAPE '\\')")
    rows = c.execute(f"SELECT {','.join(COLS)} FROM names{w} ORDER BY ord").fetchall()
    tag = "forsale_all" if a.all else ("cf_registrable" if a.only == "registrable" else "forsale_flagged")
    res = [{k: (bool(v) if k in BOOL and v is not None else v) for k, v in zip(COLS, r)} for r in rows]
    with open(os.path.join(out, tag + ".csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f); wr.writerow(COLS)
        for d in res: wr.writerow([("true" if v else "false") if isinstance(v, bool) else ("" if v is None else v) for v in d.values()])
    json.dump({"filter": tag, "count": len(res), "results": res}, open(os.path.join(out, tag + ".json"), "w", encoding="utf-8"), indent=1)
    print(f"exported {tag}: {len(res)} rows -> {out}")

def cmd_merge_from(a):
    """Idempotent per-stage upsert from another forsale.db (a verified backup copy of the peer).
    Per name and stage group (cf | dns+lp | gd), take the other side's columns when its status ranks higher:
    done(3) > error(2) > pending/in_flight/skipped(1). Both done with different values -> keep local, log a conflict.
    Names missing locally are inserted. Requests from the other machine are appended once (tracked in merge_log)."""
    c = db(); c.row_factory = sqlite3.Row; o = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True); o.row_factory = sqlite3.Row
    olabel = a.label or (o.execute("SELECT source_db FROM names WHERE source_db IS NOT NULL LIMIT 1").fetchone() or ["other"])[0].split(",")[0]
    ocols = {r[1] for r in o.execute("PRAGMA table_info(names)")}
    allc = [r[1] for r in c.execute("PRAGMA table_info(names)")]
    G = {"cf": [k for k in allc if k.startswith("cf_")], "gd": [k for k in allc if k.startswith("gd_")],
         "dns": [k for k in allc if k.startswith("dns_") or k.startswith("lp_")]}
    VAL = {"cf": ["cf_registrable", "cf_tier", "cf_reason", "cf_reg_cost", "cf_renew_cost"], "gd": ["gd_listed", "gd_price"],
           "dns": ["dns_has_ns", "dns_ns1", "dns_ns2", "dns_parking_provider"]}
    rk = lambda v: {"done": 3, "error": 2}.get(v, 1)
    q = lambda sql: c.execute(sql).fetchone()[0]
    before = {g: q(f"SELECT count(*) FROM names WHERE {g}_status='done'") for g in ("cf", "dns", "lp", "gd")} | {"names": q("SELECT count(*) FROM names")}
    took = {g: 0 for g in G}; conflicts = {g: 0 for g in G}; inserted = 0; t = now()
    local = {r["name"]: r for r in c.execute("SELECT * FROM names")}
    c.execute("BEGIN IMMEDIATE")
    for r in o.execute("SELECT * FROM names"):
        nm = r["name"]; L = local.get(nm)
        if L is None:
            cols = [k for k in allc if k in ocols]
            c.execute(f"INSERT INTO names({','.join(cols)}) VALUES({','.join('?'*len(cols))})", [r[k] for k in cols]); inserted += 1; continue
        changed = False
        for g, cols in G.items():
            ro, rl = rk(r[g + "_status"]), rk(L[g + "_status"])
            if ro > rl:
                cs = [k for k in cols if k in ocols]
                c.execute(f"UPDATE names SET {','.join(k+'=?' for k in cs)} WHERE name=?", [r[k] for k in cs] + [nm]); took[g] += 1; changed = True
            elif ro == rl == 3:
                lv, ov = [L[k] for k in VAL[g]], [r[k] for k in VAL[g] if k in ocols]
                if g == "dns" and rk(r["lp_status"]) > rk(L["lp_status"]):
                    cs = [k for k in cols if k.startswith("lp_")]
                    c.execute(f"UPDATE names SET {','.join(k+'=?' for k in cs)} WHERE name=?", [r[k] for k in cs] + [nm]); took[g] += 1; changed = True
                if lv != ov:
                    conflicts[g] += 1
                    c.execute("INSERT OR REPLACE INTO merge_conflicts VALUES(?,?,?,?,?,?)", (nm, g, olabel, json.dumps(lv), json.dumps(ov), t))
        if changed:
            src = set(filter(None, (L["source_db"] or DB_LABEL).split(","))) | {olabel}
            c.execute("UPDATE names SET source_db=? WHERE name=?", (",".join(sorted(src)), nm))
    last = c.execute("SELECT max(last_request_id) FROM merge_log WHERE source_db=?", (olabel,)).fetchone()[0] or 0
    rq = o.execute("SELECT * FROM requests WHERE id>? AND machine<>? ORDER BY id", (last, MACHINE)).fetchall()
    for r in rq:
        c.execute("INSERT INTO requests(stage,machine,key_label,batch_id,names,attempt,http_code,error,ratelimit_remaining,started_at,finished_at,outcome) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (r["stage"], r["machine"], r["key_label"], r["batch_id"], r["names"], r["attempt"], r["http_code"], r["error"], r["ratelimit_remaining"], r["started_at"], r["finished_at"], r["outcome"]))
    newlast = o.execute("SELECT max(id) FROM requests").fetchone()[0] or last
    c.execute("COMMIT")
    for (x,) in c.execute("SELECT name FROM names WHERE lp_for_sale=1 OR gd_listed=1 OR cf_registrable=1").fetchall(): c.execute(DERIVE, (x,))
    c.commit()
    after = {g: q(f"SELECT count(*) FROM names WHERE {g}_status='done'") for g in ("cf", "dns", "lp", "gd")} | {"names": q("SELECT count(*) FROM names")}
    rep = {"source": olabel, "file": a.db, "at": t, "before_done": before, "after_done": after, "took_from_other": took, "inserted": inserted,
           "conflicts_this_run": conflicts, "conflicts_total": q("SELECT count(*) FROM merge_conflicts"), "requests_appended": len(rq)}
    c.execute("INSERT INTO merge_log(source_db,at,last_request_id,report) VALUES(?,?,?,?)", (olabel, t, max(last, newlast), json.dumps(rep))); c.commit()
    print(json.dumps(rep, indent=1))

p = argparse.ArgumentParser(); sp = p.add_subparsers(dest="cmd", required=True)
x = sp.add_parser("cf"); x.add_argument("--service", action="store_true")
x = sp.add_parser("dns"); x.add_argument("--service", action="store_true"); x.add_argument("--limit", type=int, default=0)
x = sp.add_parser("gd"); x.add_argument("--service", action="store_true")
x = sp.add_parser("gd-probe"); x.add_argument("names"); x.add_argument("--key-env", default="GODADDY_SSO")
sp.add_parser("status"); x = sp.add_parser("export"); x.add_argument("--all", action="store_true"); x.add_argument("--only", choices=["registrable", "flagged"], default="flagged")
x = sp.add_parser("merge-from"); x.add_argument("db"); x.add_argument("--label")
a = p.parse_args(); os.makedirs(DATA, exist_ok=True)
{"cf": cmd_cf, "dns": lambda a: asyncio.run(dns_main(a)), "gd": cmd_gd, "gd-probe": cmd_gd_probe, "status": cmd_status, "export": cmd_export, "merge-from": cmd_merge_from}[a.cmd](a)
