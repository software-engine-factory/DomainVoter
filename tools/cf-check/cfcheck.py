#!/usr/bin/env python3
"""Isolated Cloudflare Registrar .com checker. SQLite state, adaptive rate limiter."""
import argparse, csv, json, os, re, sqlite3, sys, threading, time, urllib.request, urllib.error
from collections import deque
from datetime import datetime, timezone, timedelta

DATA = os.environ.get("CF_DATA", "/data")
DB = os.path.join(DATA, "cfcheck.db")
TZ = timezone(timedelta(hours=4))
API = "https://api.cloudflare.com/client/v4/accounts/{}/registrar/domain-check"
WINDOW = float(os.environ.get("CF_WINDOW_S", "60"))
CEIL = int(os.environ.get("CF_WINDOW_CAP", "30"))  # registrar_domain_check policy: q=30;w=60 (seen in Ratelimit-Policy); global 1200/5min
RL_HEADERS = ("ratelimit", "ratelimit-policy", "retry-after", "x-ratelimit-limit", "x-ratelimit-remaining", "cf-ray")

SETS = ("set_1_loose", "set_2_persian", "set_3_persian_wider_endings")

def now(): return datetime.now(TZ).isoformat(timespec="seconds")

def db():
    c = sqlite3.connect(DB, timeout=30, isolation_level=None, check_same_thread=False)
    c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA busy_timeout=30000")
    c.executescript("""
    CREATE TABLE IF NOT EXISTS names(name TEXT NOT NULL, domain TEXT PRIMARY KEY, source_list TEXT, source_order INT,
      status TEXT NOT NULL DEFAULT 'pending', registrable INT, tier TEXT, reason TEXT, currency TEXT,
      registration_cost TEXT, renewal_cost TEXT, checked_at TEXT, attempts INT DEFAULT 0, last_error TEXT);
    CREATE INDEX IF NOT EXISTS ix_status ON names(status, source_list, source_order);
    CREATE TABLE IF NOT EXISTS memberships(source_list TEXT, source_order INT, domain TEXT, PRIMARY KEY(source_list, domain));
    CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY, ts TEXT, batch_size INT, domains TEXT, http_code INT,
      latency_ms INT, error TEXT, rl_headers TEXT);
    CREATE TABLE IF NOT EXISTS run_state(run_id INTEGER PRIMARY KEY, started_at TEXT, stopped_at TEXT, stop_reason TEXT,
      last_request_at TEXT, requests INT DEFAULT 0, names_done INT DEFAULT 0, names_error INT DEFAULT 0, http_429 INT DEFAULT 0,
      http_5xx INT DEFAULT 0, consec_fail INT DEFAULT 0, limiter_interval_s REAL, limiter_pause_until TEXT, rl_last TEXT,
      recovered_in_flight INT, max_requests INT, hostname TEXT);""")
    cols = {r[1] for r in c.execute("PRAGMA table_info(names)")}
    for f in SETS:
        if f not in cols: c.execute(f"ALTER TABLE names ADD COLUMN {f} INT DEFAULT 0")
    return c

def cmd_import(a):
    c = db(); src = a.source or os.path.splitext(os.path.basename(a.file))[0]
    seen, rows = set(), []
    for line in open(a.file, encoding="utf-8-sig"):
        n = line.strip().lower()
        if not n or not re.fullmatch(r"[a-z0-9-]+", n) or n in seen: continue
        seen.add(n); rows.append((n, n + ".com", src, len(rows)))
    c.execute("BEGIN")
    before = c.execute("SELECT count(*) FROM names").fetchone()[0]
    c.executemany("INSERT OR IGNORE INTO names(name,domain,source_list,source_order) VALUES(?,?,?,?)", rows)
    c.executemany("INSERT OR IGNORE INTO memberships(source_list,source_order,domain) VALUES(?,?,?)", [(r[2], r[3], r[1]) for r in rows])
    after = c.execute("SELECT count(*) FROM names").fetchone()[0]; c.execute("COMMIT")
    print(json.dumps({"source": src, "read_unique": len(rows), "new_names": after - before, "already_known": len(rows) - (after - before)}))

def cmd_import_sets(a):
    c = db(); src = a.source or os.path.splitext(os.path.basename(a.file))[0]
    rows = list(csv.DictReader(open(a.file, encoding="utf-8-sig")))
    assert rows and all(f in rows[0] for f in SETS), "CSV needs name + " + ",".join(SETS)
    tb = lambda v: 1 if str(v).strip().lower() == "true" else 0
    c.execute("BEGIN")
    before = c.execute("SELECT count(*) FROM names").fetchone()[0]
    for i, r in enumerate(rows):
        n = r["name"].strip().lower(); d = n + ".com"; fl = [tb(r[f]) for f in SETS]
        c.execute("INSERT OR IGNORE INTO names(name,domain,source_list,source_order) VALUES(?,?,?,?)", (n, d, src, i))
        c.execute(f"UPDATE names SET {','.join(f+'=?' for f in SETS)} WHERE domain=?", (*fl, d))  # flags only; results untouched
        c.execute("INSERT OR REPLACE INTO memberships(source_list,source_order,domain) VALUES(?,?,?)", (src, i, d))
    after = c.execute("SELECT count(*) FROM names").fetchone()[0]; c.execute("COMMIT")
    print(json.dumps({"source": src, "rows": len(rows), "new_names": after - before, "already_known": len(rows) - (after - before),
                      "done_kept": c.execute("SELECT count(*) FROM names WHERE status='done'").fetchone()[0]}))

class Limiter:
    """Sliding 300s window capped at CEIL, plus adaptive min interval. Backs off on 429/5xx, creeps back."""
    def __init__(s):
        s.lock = threading.Lock(); s.sent = deque(); s.base = WINDOW / CEIL; s.interval = s.base; s.pause_until = 0
    def acquire(s):
        while True:
            with s.lock:
                t = time.time()
                while s.sent and t - s.sent[0] > WINDOW: s.sent.popleft()
                wait = max(s.pause_until - t, (s.sent[-1] + s.interval - t) if s.sent else 0,
                           (s.sent[0] + WINDOW - t) if len(s.sent) >= CEIL else 0)
                if wait <= 0: s.sent.append(t); return
            time.sleep(min(wait, 5))
    def ok(s, remaining=None, reset=None):
        with s.lock:
            s.interval = max(s.base, s.interval * 0.9)
            if remaining is not None and remaining <= 1 and reset:  # server says quota exhausted: wait for reset
                s.pause_until = max(s.pause_until, time.time() + reset + 0.5)
    def backoff(s, retry_after=None):
        with s.lock:
            s.interval = min(s.interval * 2, 30)
            s.pause_until = max(s.pause_until, time.time() + (retry_after if retry_after else s.interval * 4))

def parse_rl(h):
    v = h.get("ratelimit", "") or ""; r = re.search(r"r=(\d+)", v); t = re.search(r"t=(\d+)", v)
    return (int(r.group(1)) if r else None), (int(t.group(1)) if t else None)

def post(token, acct, domains):
    req = urllib.request.Request(API.format(acct), data=json.dumps({"domains": domains}).encode(), method="POST",
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "User-Agent": "cf-check/1"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as r: code, body, hdr = r.status, r.read(), r.headers
    except urllib.error.HTTPError as e: code, body, hdr = e.code, e.read(), e.headers
    except Exception as e: return None, None, {}, int((time.time() - t0) * 1000), repr(e)[:300]
    h = {k.lower(): v for k, v in hdr.items() if k.lower() in RL_HEADERS}
    try: js = json.loads(body)
    except Exception: js = None
    return code, js, h, int((time.time() - t0) * 1000), None

def cmd_run(a):
    token, acct = os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("CF_ACCOUNT_ID")
    if not token or not acct: sys.exit("missing CLOUDFLARE_API_TOKEN / CF_ACCOUNT_ID")
    c = db(); r = c.execute("UPDATE names SET status='pending' WHERE status='in_flight'").rowcount
    if r: print(f"recovered {r} in_flight -> pending", flush=True)
    import signal, socket
    lim, lock = Limiter(), threading.Lock()
    st = {"sent": 0, "consec_fail": 0, "stop": False, "codes": {}, "reason": None}
    c.execute("INSERT INTO run_state(started_at,recovered_in_flight,max_requests,hostname,limiter_interval_s) VALUES(?,?,?,?,?)",
              (now(), r, a.max_requests, socket.gethostname(), lim.interval))
    run_id = c.execute("SELECT last_insert_rowid()").fetchone()[0]
    print(f"run_id={run_id} started", flush=True)
    def on_term(*_):
        st["stop"] = True; st["reason"] = st["reason"] or "SIGTERM"
    signal.signal(signal.SIGTERM, on_term); signal.signal(signal.SIGINT, on_term)
    def claim():
        with lock:
            if st["stop"] or (a.max_requests and st["sent"] >= a.max_requests): return None
            c.execute("BEGIN IMMEDIATE")
            rows = [x[0] for x in c.execute("SELECT domain FROM names WHERE status='pending' OR (status='error' AND attempts<?) "
                    "ORDER BY status='error', source_list, source_order LIMIT 20", (a.max_attempts,))]
            if not rows: c.execute("COMMIT"); return None
            c.executemany("UPDATE names SET status='in_flight' WHERE domain=?", [(d,) for d in rows]); c.execute("COMMIT")
            st["sent"] += 1; return rows
    def worker():
        while True:
            doms = claim()
            if not doms: return
            lim.acquire()
            code, js, h, ms, exc = post(token, acct, doms)
            ts = now(); err = exc
            res = {}
            if code == 200 and js and js.get("success"):
                res = {d["name"].lower(): d for d in js["result"]["domains"]}
            else:
                err = err or f"HTTP {code}: " + json.dumps((js or {}).get("errors"))[:300]
            with lock:
                st["codes"][code] = st["codes"].get(code, 0) + 1
                c.execute("BEGIN IMMEDIATE")
                c.execute("INSERT INTO requests(ts,batch_size,domains,http_code,latency_ms,error,rl_headers) VALUES(?,?,?,?,?,?,?)",
                          (ts, len(doms), ",".join(doms), code, ms, err, json.dumps(h)))
                for d in doms:
                    x = res.get(d)
                    if x is not None:
                        p = x.get("pricing") or {}
                        c.execute("UPDATE names SET status='done', registrable=?, tier=?, reason=?, currency=?, registration_cost=?,"
                                  " renewal_cost=?, checked_at=?, attempts=attempts+1, last_error=NULL WHERE domain=?",
                                  (int(bool(x.get("registrable"))), x.get("tier"), x.get("reason"), p.get("currency"),
                                   p.get("registration_cost"), p.get("renewal_cost"), ts, d))
                    else:
                        c.execute("UPDATE names SET status='error', attempts=attempts+1, last_error=? WHERE domain=?",
                                  (err or "omitted from response", d))
                c.execute("COMMIT")
                if err: st["consec_fail"] += 1
                else: st["consec_fail"] = 0
                if st["consec_fail"] >= a.max_consec_fail: st["stop"] = True; st["reason"] = "max_consec_fail"; print("STOP: consecutive failures", flush=True)
                ok_n = sum(1 for d in doms if d in res)
                c.execute("UPDATE run_state SET last_request_at=?, requests=requests+1, names_done=names_done+?, names_error=names_error+?,"
                          " http_429=http_429+?, http_5xx=http_5xx+?, consec_fail=?, limiter_interval_s=?, limiter_pause_until=?, rl_last=? WHERE run_id=?",
                          (ts, ok_n, len(doms) - ok_n, int(code == 429), int(bool(code and code >= 500)), st["consec_fail"], lim.interval,
                           datetime.fromtimestamp(lim.pause_until, TZ).isoformat(timespec="seconds") if lim.pause_until else None, json.dumps(h), run_id))
            if code == 429 or (code and code >= 500) or exc:
                ra = h.get("retry-after"); lim.backoff(float(ra) if ra and ra.isdigit() else (60 if code == 429 else None))
            else: lim.ok(*parse_rl(h))
            print(f"{ts} req={st['sent']} http={code} {ms}ms n={len(doms)} hdr={json.dumps(h)}" + (f" err={err}" if err else ""), flush=True)
    th = [threading.Thread(target=worker) for _ in range(a.workers)]
    [t.start() for t in th]
    while any(t.is_alive() for t in th): time.sleep(0.5)
    if not st["reason"]: st["reason"] = "max_requests" if a.max_requests and st["sent"] >= a.max_requests else "queue_empty"
    c.execute("UPDATE run_state SET stopped_at=?, stop_reason=? WHERE run_id=?", (now(), st["reason"], run_id))
    print(f"run_id={run_id} stopped: {st['reason']}", flush=True)
    print(json.dumps({"requests": st["sent"], "http_codes": {str(k): v for k, v in st["codes"].items()}}))
    cmd_status(a)
    if a.service and st["reason"] == "queue_empty":
        print("queue empty; idling (service mode)", flush=True)
        while True: time.sleep(3600)
    if a.service and st["reason"] == "max_consec_fail":
        sys.exit(3)  # on-failure restart policy retries; limiter starts cautious after pause

def cmd_status(a):
    c = db(); cnt = dict(c.execute("SELECT status, count(*) FROM names GROUP BY status").fetchall())
    res = dict(c.execute("SELECT CASE WHEN registrable=1 THEN 'registrable' WHEN reason IS NOT NULL THEN reason ELSE 'other' END, count(*)"
                         " FROM names WHERE status='done' GROUP BY 1").fetchall())
    prem = c.execute("SELECT count(*) FROM names WHERE tier='premium'").fetchone()[0]
    last = c.execute("SELECT ts FROM requests ORDER BY id DESC LIMIT 1").fetchone()
    rec = c.execute("SELECT count(*), avg(latency_ms) FROM requests WHERE id > (SELECT coalesce(max(id),0)-200 FROM requests)").fetchone()
    span = c.execute("SELECT min(ts), max(ts) FROM (SELECT ts FROM requests ORDER BY id DESC LIMIT 200)").fetchone()
    rpm = None
    if span[0] and span[0] != span[1]:
        secs = (datetime.fromisoformat(span[1]) - datetime.fromisoformat(span[0])).total_seconds()
        rpm = round((rec[0] - 1) / secs * 60, 1) if secs else None
    pending = cnt.get("pending", 0) + cnt.get("in_flight", 0)
    eta = round(pending / 20 / rpm, 1) if rpm else None
    errs = [dict(zip(("ts", "http", "error"), r)) for r in c.execute("SELECT ts,http_code,error FROM requests WHERE error IS NOT NULL ORDER BY id DESC LIMIT 5")]
    anom = dict(c.execute("SELECT coalesce(tier,'(none)'), count(*) FROM names WHERE status='done' AND registrable=1 AND "
                          "(currency IS NULL OR currency='' OR registration_cost IS NULL OR registration_cost='' OR renewal_cost IS NULL OR renewal_cost='') GROUP BY 1").fetchall())
    rs = c.execute("SELECT * FROM run_state ORDER BY run_id DESC LIMIT 1"); rcols = [d[0] for d in rs.description]; rrow = rs.fetchone()
    sets = {f: c.execute(f"SELECT count(*), sum(status='done'), sum(status='done' AND registrable=1) FROM names WHERE {f}=1").fetchone() for f in SETS}
    s = {"at": now(), "pricing_missing_registrable": {"total": sum(anom.values()), "by_tier": anom},
         "registrable_by_tier": dict(c.execute("SELECT coalesce(tier,'(none)'), count(*) FROM names WHERE registrable=1 GROUP BY 1").fetchall()),
         "by_set": {f: {"names": v[0], "done": v[1] or 0, "registrable": v[2] or 0} for f, v in sets.items()},
         "run": dict(zip(rcols, rrow)) if rrow else None, "counts": cnt, "total": sum(cnt.values()), "results": res, "premium_tier": prem,
         "requests_total": c.execute("SELECT count(*) FROM requests").fetchone()[0], "last_request": last[0] if last else None,
         "recent_req_per_min": rpm, "avg_latency_ms": round(rec[1]) if rec[1] else None, "eta_minutes": eta, "last_errors": errs}
    open(os.path.join(DATA, "status.json"), "w").write(json.dumps(s, indent=2))
    print(json.dumps(s, indent=2))

def cmd_export(a):
    c = db(); out = os.path.join(DATA, "exports"); os.makedirs(out, exist_ok=True)
    srcs = [a.source] if a.source else [r[0] for r in c.execute("SELECT DISTINCT source_list FROM memberships")]
    cols = "n.name,n.domain,n.status,n.registrable,n.tier,n.reason,n.currency,n.registration_cost,n.renewal_cost,n.checked_at," + ",".join("n." + f for f in SETS)
    for src in srcs:
        q = f"SELECT {cols} FROM memberships m JOIN names n ON n.domain=m.domain WHERE m.source_list=?"
        if not a.all: q += " AND n.status='done' AND n.registrable=1"
        rows = c.execute(q + " ORDER BY m.source_order", (src,)).fetchall()
        tag = "_cf_all" if a.all else "_cf_registrable"; res = []; nmiss = 0
        with open(os.path.join(out, src + tag + ".csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["name", "domain", "registrable", "tier", "reason", "currency", "registration_cost", "renewal_cost", "checked_at", *SETS, "pricing_missing"])
            for n, d, stt, reg, tier, rsn, cur, rc, rn, ca, *fl in rows:
                done = stt == "done"; isreg = bool(done and reg)
                miss = isreg and not (cur and rc and rn); nmiss += miss
                w.writerow([n, d, ("true" if reg else "false") if done else "", tier or "", rsn or "", cur or "", rc or "", rn or "", ca or "",
                            *["true" if x else "false" for x in fl], "true" if miss else ("false" if isreg else "")])
                res.append({"name": n, "domain": d, "registrable": bool(reg) if done else None, "tier": tier, "reason": rsn,
                            "pricing": {"currency": cur, "registration_cost": rc, "renewal_cost": rn} if isreg else None, "checked_at": ca,
                            **{f: bool(x) for f, x in zip(SETS, fl)}, "pricing_missing": miss if isreg else None})
        json.dump({"source": src, "filter": "all" if a.all else "registrable", "count": len(res), "pricing_missing": nmiss, "results": res},
                  open(os.path.join(out, src + tag + ".json"), "w", encoding="utf-8"), indent=2)
        print(f"exported {src}{tag}: {len(res)} rows, pricing_missing={nmiss} -> {out}")

p = argparse.ArgumentParser(); sp = p.add_subparsers(dest="cmd", required=True)
x = sp.add_parser("import"); x.add_argument("file"); x.add_argument("--source")
x = sp.add_parser("import-sets"); x.add_argument("file"); x.add_argument("--source")
x = sp.add_parser("run"); x.add_argument("--max-requests", type=int, default=0); x.add_argument("--workers", type=int, default=2)
x.add_argument("--max-consec-fail", type=int, default=10); x.add_argument("--max-attempts", type=int, default=3); x.add_argument("--service", action="store_true")
sp.add_parser("status"); x = sp.add_parser("export"); x.add_argument("--all", action="store_true"); x.add_argument("--source")
a = p.parse_args(); os.makedirs(DATA, exist_ok=True)
{"import": cmd_import, "import-sets": cmd_import_sets, "run": cmd_run, "status": cmd_status, "export": cmd_export}[a.cmd](a)
