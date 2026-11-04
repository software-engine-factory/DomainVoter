#!/usr/bin/env python3
"""retry_extract.py <post_retry_db> <errnames.txt> <label> - copy the post-retry rows of the retried names (lp errors with
lp_attempts=3 before the retry) into retry-rows-<label>.db next to the errnames file, and print the per-DB retry result.
Read-only on the post-retry copy. Used by export_retry.py (3L-retry / 5L-retry supplementary exports)."""
import sqlite3, sys, os, json
db, en, label = sys.argv[1:4]
names = [l.strip() for l in open(en) if l.strip()]
out = os.path.join(os.path.dirname(os.path.abspath(en)), f"retry-rows-{label}.db")
if os.path.exists(out): os.remove(out)
c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
c.execute(f"ATTACH '{out}' AS o")
ddl = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='names'").fetchone()[0]
c.execute(ddl.replace("CREATE TABLE names", "CREATE TABLE o.names", 1).replace('CREATE TABLE "names"', "CREATE TABLE o.names", 1))
c.execute("CREATE TEMP TABLE en(name TEXT PRIMARY KEY)"); c.executemany("INSERT OR IGNORE INTO en VALUES(?)", [(n,) for n in names])
c.execute("INSERT INTO o.names SELECT n.* FROM names n JOIN en USING(name)"); c.commit()
r = dict(label=label, errnames=len(names), errnames_distinct=c.execute("SELECT count(*) FROM en").fetchone()[0],
         rows_copied=c.execute("SELECT count(*) FROM o.names").fetchone()[0],
         lp_status=dict(c.execute("SELECT lp_status, count(*) FROM o.names GROUP BY 1").fetchall()),
         lp_attempts=dict(c.execute("SELECT lp_attempts, count(*) FROM o.names GROUP BY 1").fetchall()),
         lp_for_sale=dict((str(k), v) for k, v in c.execute("SELECT lp_for_sale, count(*) FROM o.names GROUP BY 1").fetchall()),
         sale_page_with_price=c.execute("SELECT count(*) FROM o.names WHERE lp_for_sale=1 AND coalesce(lp_price,'')<>''").fetchone()[0],
         db_lp_status=dict(c.execute("SELECT lp_status, count(*) FROM names GROUP BY 1").fetchall()))
print(json.dumps(r)); json.dump(r, open(out[:-3] + ".json", "w"), indent=1)
