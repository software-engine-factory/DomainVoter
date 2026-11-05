# DNS + landing-page for-sale check (stage dns / lp)

Part of the for-sale pipeline: see `forsale-pipeline.md` (schema v1, flow diagram, merge, backups). It runs on **Contabo B** as container `fs-dns` (`~/forsale`, `docker compose up -d dns`).

## What it does
1. **dns:** looks up the NS records of every `<name>.com` over 8 public resolvers (round-robin, adaptive QPS: starts at 50 and stays between 10 and 200, slowing down on SERVFAIL or timeouts). NXDOMAIN or no NS gives `dns_has_ns=0`. It writes `dns_ns1` and `dns_ns2`, and `dns_parking_provider` from the NS host patterns: afternic, sedo, dan, bodis, parkingcrew, above, uniregistry, hugedomains and others. Registrar-default NS get a `_dns` suffix (e.g. `godaddy_dns`).
2. **landing (lp):** only for rows whose NS matches a provider. It fetches `http://` and then `https://` with redirects, a 15 s timeout and a 400 KB cap. It detects for-sale text, marketplace URLs (afternic, dan, sedo, atom, hugedomains, `/lander`) and a price near buy/price/offer words.
3. Each lookup and fetch gets one `requests` row (stage `dns` or `landing`).

## Resilience
- in_flight goes back to pending on start.
- A failed name is retried up to 3 times. If more than half of a 200-name batch errors, the batch is treated as an outage: the attempts are refunded and the worker backs off from 5 s, doubling up to 10 min. It never exits on a transient error.
- Docker `restart: unless-stopped`, the watchdog cron and the backups are covered in forsale-pipeline.md.

## Commands (on B)
`cd ~/forsale && ./fs status` · `sudo docker compose logs -f dns` · env knobs in `.env`: DNS_QPS_START/MAX/MIN, DNS_RESOLVERS, HTTP_CONCURRENCY.

## DNS stage v2 (2026-10-25 11:10 Tbilisi)

- **Why it was slow:** the qps controller counted every SERVFAIL/REFUSED retry from public resolvers as "throttling". Lame-delegated .com names return SERVFAIL every time, so qps fell to the floor (10) and stayed there: ~220 names/min, ~30% "errors" in the 10 s counter (final per-name errors were ~1%, mostly timeouts).
- **Fix:** `DNS_MODE=tld` queries the 13 .com gTLD servers (a-m.gtld-servers.net, by IP) directly, non-recursive (RD=0), and reads the NS referral from the authority section. NXDOMAIN = not in the zone. No recursion, no lame-delegation SERVFAILs, no public-resolver rate limits. SERVFAIL/REFUSED no longer lower qps; only timeouts/exceptions do. `DNS_MODE=recursive` keeps the old behaviour with `DNS_RESOLVERS`.
- **Two machines:** both A and B run `fs-dns` (watchdog `"cf dns"` on both). Ownership is a fixed SQL shard, so each name has exactly one owner: A = `ord>21000 AND ord%2=0`, B = everything else (including all of batch 1 that B had already done). `dns_machine`/`lp_machine` record who did it; merge into A as usual.
- **Landing pages:** only for marketplace/parking NS (afternic, sedo, atom, dan, ...). Registrar-default DNS (`*_dns` providers) are now `lp_status='skipped'` (`LP_WEAK=0`); set `LP_WEAK=1` and requeue them to `pending` to check them later. `HTTP_CONCURRENCY=200`, `LP_TIMEOUT=8` s.
- **Settings:** `DNS_BATCH=1000`, qps auto-tunes 150 -> 600 while errors < 1%.

```mermaid
flowchart LR
  P[pending names] -->|ord>21000 & even| A[fs-dns on A]
  P -->|everything else| B[fs-dns on B]
  A & B -->|NS query RD=0| G[(a-m.gtld-servers.net)]
  G -->|referral NS| C{parking / marketplace NS?}
  C -->|yes| L[landing page fetch]
  C -->|no / NXDOMAIN| S[lp skipped]
  L & S --> M[merge into A]
```

**Bulk alternatives (not used):** the .com zone file via ICANN CZDS (free, approval needed, ~daily snapshot, gives every delegated .com with its NS in one download, no per-name lookups); massdns / zdns / dnsx (same idea as above, C/Go, higher raw rate, but our bottleneck is now the gTLD servers, not the client).
## v2 rules, detector, and cross-check (2026-10-25)
- NS list: `tools/forsale/ns_rules.json` v2 has 108 rules, 83 with LP on. Classes: marketplace, parking, investor_portfolio, registrar_default, expired_pending_delete. The file is baked into the image, with `NS_RULES_FILE` as an override. After it was deployed, the newly matching names were re-queued for LP: A 20,526 + 23,901, B 21,877 + 24,172.
- LP detector: handles JS-rendered sale pages and was checked on a labelled sample.
- Cross-check: 1,000 rows (250 with NS + 250 without NS, on each server) against 1.1.1.1/8.8.8.8 plus Verisign RDAP. Corrected no-NS rule: a stored no-NS row agrees when public resolvers return no NS. RDAP 200 is not a miss, because hold, pendingDelete, redemption or delegation-less names still return 200.
  - A: with-NS 224/250, no-NS 250/250, total 474/500.
  - B: with-NS 225/250, no-NS 184/250, total 409/500. Of B's 66 no-NS misses, 33 were public resolver timeouts (can't tell) and 33 resolve now, which looks like scan-time lookup failures stored as no-NS.
  - Overall: 883/1000 = 88.3%. Leaving out the 41 timeout rows: 883/959 = 92.1%.
  - With-NS misses: timeouts, NS that changed since the scan, and names that now return nothing.

## B no-NS recheck (2026-10-25 ~13:40 UTC+4)
- The 2,285 B-owned no-NS names were rechecked: the .com registry gave 1,917 delegated and 368 NXDOMAIN, with 0 registry failures.
- The public resolver disagreed often: 1,147 SERVFAIL (lame delegations), 337 NOERROR with no NS, 76 timeouts and 15 NXDOMAIN, all for names the registry delegates. So the registry, not a recursive resolver, decides `dns_has_ns`.
- Main providers among the newly delegated: up99plus_dns 509, unmatched 632, godaddy_dns 218, salepage 63, afternic 44.
- LP results for the 1,917: 218 done (92 for sale), 408 error, 1,291 skipped.
- Tools: `archive/recheck_nons.py` (one-off) and `sync_rows.py` (push the changed rows to B). Script index: `tools/forsale/README.md`.