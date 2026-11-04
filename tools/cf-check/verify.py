# Integrity check: no domain requested more than once after it was done. Run: ./cf-verify (or python verify.py inside container)
import sqlite3, collections
c = sqlite3.connect('/data/cfcheck.db')
reqs = c.execute('select id, domains, error from requests order by id').fetchall()
seen_ok, dup_after_done = set(), 0
for i, doms, err in reqs:
    for d in doms.split(','):
        if d in seen_ok: dup_after_done += 1
        if not err: seen_ok.add(d)
cnt = collections.Counter(d for _, s, _ in reqs for d in s.split(','))
print('requests', len(reqs), 'domains_sent_more_than_once', sum(1 for v in cnt.values() if v > 1), 'resent_after_done', dup_after_done)
print('done', c.execute("select count(*) from names where status='done'").fetchone()[0], 'error', c.execute("select count(*) from names where status='error'").fetchone()[0], 'attempts>1', c.execute('select count(*) from names where attempts>1').fetchone()[0])
for r in c.execute('select run_id,started_at,stopped_at,stop_reason,requests,names_done,http_429,recovered_in_flight,round(limiter_interval_s,2) from run_state'): print(r)
