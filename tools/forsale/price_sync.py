#!/usr/bin/env python3
"""price_sync.py - Fastly aftermarket prices for every voted DomainVoter name, written into pool.price_usd.

Each run:
 1. reads the voted names from the app DB (distinct coalesce(domains.pool_name, domains.name) over votes);
 2. skips names already in the ledger (a separate SQLite file, never the app DB), so no name is checked twice;
 3. asks the Fastly Domain Research status endpoint for the rest (4 in parallel, retries on 429/5xx);
 4. for names with a USD buy-now offer, sets pool.price_usd / best_price / best_currency='USD' / best_source='fastly'
    to the lowest offer, saving the previous pool values in the ledger (table applied) so `--undo RUN` restores them;
 5. if any pool row changed, inserts one finished `imports` row so the app's caches refresh (same as the importer).
lp_price / lp_currency (the landing-page price) are never touched. Free names (avail='free') are never touched.

Run as the app user in a throwaway container with the volume mounted (WAL-safe, short transactions):
  python3 price_sync.py --db /app/data/voting.db --ledger /ledger/prices.db [--limit N] [--dry-run]
  python3 price_sync.py --db ... --ledger ... --seed fastly.tsv     # names already checked elsewhere: name<TAB>checked_at<TAB>status<TAB>offers-json
  python3 price_sync.py --db ... --ledger ... --undo RUN_ID
  python3 price_sync.py --db ... --ledger ... --report
Token: env FASTLY_API_TOKEN. Output: one JSON line per run.
"""
import argparse, json, os, sqlite3, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=4))
def now(): return datetime.now(TZ).isoformat(timespec="seconds")
ap = argparse.ArgumentParser()
ap.add_argument("--db", required=True); ap.add_argument("--ledger", required=True)
ap.add_argument("--limit", type=int); ap.add_argument("--dry-run", action="store_true")
ap.add_argument("--seed"); ap.add_argument("--undo", type=int); ap.add_argument("--report", action="store_true")
a = ap.parse_args()

L = sqlite3.connect(a.ledger, timeout=60, isolation_level=None, check_same_thread=False)
L.executescript("""PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, started_at TEXT, finished_at TEXT, voted INT, todo INT, checked INT,
  priced INT, applied INT, errors INT, dry_run INT, note TEXT);
CREATE TABLE IF NOT EXISTS checks(name TEXT PRIMARY KEY, checked_at TEXT, status TEXT, offers TEXT, price_usd REAL, vendor TEXT,
  run_id INT, source TEXT);
CREATE TABLE IF NOT EXISTS applied(run_id INT, name TEXT, at TEXT, old_price_usd REAL, old_best_price REAL, old_best_currency TEXT,
  old_best_source TEXT, new_price_usd REAL, new_vendor TEXT, undone_at TEXT, PRIMARY KEY(run_id, name));""")
A = sqlite3.connect(a.db, timeout=60, isolation_level=None); A.execute("PRAGMA busy_timeout=60000")

def best(offers):
    usd = [o for o in offers or [] if o.get("currency") == "USD" and o.get("price") not in (None, "")]
    if not usd: return None, None
    o = min(usd, key=lambda o: float(o["price"])); return float(o["price"]), o.get("vendor")

def bump(n, note):
    t = int(time.time() * 1000)
    A.execute("INSERT INTO imports (source, started_at, finished_at, rows_read, rows_upserted, rows_skipped, error) VALUES (?,?,?,?,?,0,NULL)",
              (note, t, t, n, n))

if a.report:
    print(json.dumps({"runs": L.execute("SELECT count(*) FROM runs").fetchone()[0],
                      "checked": L.execute("SELECT count(*) FROM checks").fetchone()[0],
                      "priced": L.execute("SELECT count(*) FROM checks WHERE price_usd IS NOT NULL").fetchone()[0],
                      "applied_live": L.execute("SELECT count(*) FROM applied WHERE undone_at IS NULL").fetchone()[0],
                      "last_runs": L.execute("SELECT id,started_at,voted,todo,checked,priced,applied,errors FROM runs ORDER BY id DESC LIMIT 5").fetchall()}))
    sys.exit(0)

if a.undo:
    rows = L.execute("SELECT name,old_price_usd,old_best_price,old_best_currency,old_best_source,new_price_usd FROM applied"
                     " WHERE run_id=? AND undone_at IS NULL", (a.undo,)).fetchall()
    A.execute("BEGIN IMMEDIATE"); n = 0
    for name, op, ob, oc, os_, np in rows:   # only rows still holding the value this run wrote
        n += A.execute("UPDATE pool SET price_usd=?, best_price=?, best_currency=?, best_source=? WHERE name=? AND best_source='fastly'"
                       " AND price_usd IS ?", (op, ob, oc, os_, name, np)).rowcount
    if n: bump(n, f"fastly-price-sync undo run {a.undo}")
    A.execute("COMMIT"); L.execute("UPDATE applied SET undone_at=? WHERE run_id=? AND undone_at IS NULL", (now(), a.undo))
    print(json.dumps({"undo_run": a.undo, "rows": len(rows), "restored": n})); sys.exit(0)

if a.seed:
    n = 0
    for line in open(a.seed, encoding="utf-8"):
        p = line.rstrip("\n").split("\t")
        if len(p) < 4: continue
        name, at, status, offers = p[0], p[1], p[2], json.loads(p[3] or "[]")
        name = name if name.endswith(".com") else name + ".com"
        price, vendor = best(offers)
        n += L.execute("INSERT OR IGNORE INTO checks VALUES (?,?,?,?,?,?,NULL,'seed')",
                       (name, at, status, json.dumps(offers), price, vendor)).rowcount
    print(json.dumps({"seeded": n})); sys.exit(0)

token = os.environ.get("FASTLY_API_TOKEN") or sys.exit("FASTLY_API_TOKEN missing")
started = now()
run = L.execute("INSERT INTO runs(started_at, dry_run) VALUES (?,?)", (started, int(a.dry_run))).lastrowid
voted = [r[0] for r in A.execute("SELECT DISTINCT coalesce(d.pool_name, d.name) FROM votes v JOIN domains d ON d.id = v.domain_id")]
done = {r[0] for r in L.execute("SELECT name FROM checks")}
todo = sorted(x for x in voted if x and x not in done)
if a.limit: todo = todo[:a.limit]

lock = threading.Lock(); errors = []; last = ""
def check(name):
    global last
    url = "https://api.fastly.com/domain-management/v1/tools/status?domain=" + name
    for att in range(5):
        try:
            req = urllib.request.Request(url, headers={"Fastly-Key": token, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r: j = json.loads(r.read())
            price, vendor = best(j.get("offers"))
            with lock:
                L.execute("INSERT OR REPLACE INTO checks VALUES (?,?,?,?,?,?,?,'fastly')",
                          (name, now(), j.get("status"), json.dumps(j.get("offers") or []), price, vendor, run))
            return
        except urllib.error.HTTPError as e:
            if e.code in (429,) or e.code >= 500: time.sleep(2 * (att + 1)); continue
            errors.append(f"{name}:{e.code}"); return
        except Exception as e:
            last = type(e).__name__; time.sleep(2 * (att + 1))
    errors.append(f"{name}:gave-up:{last}")
with ThreadPoolExecutor(4) as ex: list(ex.map(check, todo))

# Apply every priced check whose price is not in the pool yet (this run, the seed, or an earlier failed apply).
# Names whose apply was undone stay out until their row is removed from `applied` by hand.
cand = L.execute("SELECT name, price_usd, vendor FROM checks WHERE price_usd IS NOT NULL"
                 " AND name NOT IN (SELECT name FROM applied WHERE undone_at IS NOT NULL)").fetchall()
applied = 0
if not a.dry_run and cand:
    A.execute("BEGIN IMMEDIATE")
    for name, price, vendor in cand:
        row = A.execute("SELECT price_usd, best_price, best_currency, best_source FROM pool WHERE name=? AND avail='sale'", (name,)).fetchone()
        if not row or (row[0] == price and row[3] == "fastly"): continue
        A.execute("UPDATE pool SET price_usd=?, best_price=?, best_currency='USD', best_source='fastly' WHERE name=?", (price, price, name))
        L.execute("INSERT OR REPLACE INTO applied VALUES (?,?,?,?,?,?,?,?,?,NULL)", (run, name, now(), *row, price, vendor))
        applied += 1
    if applied: bump(applied, f"fastly-price-sync run {run}")
    A.execute("COMMIT")
priced = L.execute("SELECT count(*) FROM checks WHERE run_id=? AND price_usd IS NOT NULL", (run,)).fetchone()[0]
L.execute("UPDATE runs SET finished_at=?, voted=?, todo=?, checked=?, priced=?, applied=?, errors=?, note=? WHERE id=?",
          (now(), len(voted), len(todo), len(todo) - len(errors), priced, applied, len(errors), " ".join(errors[:20]) or None, run))
print(json.dumps({"run": run, "at": started, "voted": len(voted), "todo": len(todo), "checked": len(todo) - len(errors),
                  "priced": priced, "applied": applied, "errors": len(errors), "dry_run": a.dry_run}))
