# For-sale pipeline: schema v1

Status: **v1 final draft, frozen pending the live merge test** (the merge passed a synthetic test on 2026-10-25 10:00 UTC+4 and was idempotent on re-run; the live A↔B test is blocked, see "Access incident"). Columns will not change; any change after the lock becomes v2.
Code: `quick-brand/tools/forsale/` (fspipe.py, sync_rows.py, export_app.py, compose, ops scripts; one-offs in `archive/`, including migrate.py; see `tools/forsale/README.md`). Runtime: `~/forsale` on Contabo A (178.238.227.79) and Contabo B (158.220.126.171).

## Flow

```mermaid
flowchart LR
  CSV[all-sets_4-letters_v3.csv<br/>258,345 names, 5 set flags] --> MIG[archive/migrate.py<br/>+ legacy cfcheck.db A/B]
  MIG --> DBA[(A: forsale.db)]
  MIG --> DBB[(B: forsale.db)]
  subgraph A[Contabo A - final store]
    CFA[cf worker key cf1<br/>machine=A rows] --> DBA
    GDA[gd worker key gd1<br/>machine=A rows] --> DBA
  end
  subgraph B[Contabo B]
    CFB[cf worker key cf2<br/>machine=B rows] --> DBB
    DNS[dns worker NS lookup<br/>all rows] --> DBB
    DNS -->|NS = parking/marketplace| LP[landing worker<br/>HTTP for-sale page]
    LP --> DBB
    GDB[gd worker key gd2<br/>machine=B rows] --> DBB
  end
  DBA -- every 10 min gz + integrity --> BKB[B ~/backups/cf-check]
  DBB -- every 10 min gz + integrity --> BKA[A ~/backups/dns-check]
  BKA --> MERGE[fs merge-from on A<br/>idempotent per-stage upsert]
  MERGE --> DBA
  DBA --> OUT[exports: forsale_all / cf_registrable / forsale_flagged]
```

## Stages

| stage | where | rows | source | rate |
|---|---|---|---|---|
| cf | A (key cf1), B (key cf2) | `machine` = host | Cloudflare Registrar `domain-check`, 20 names/call | 30 req/min per account (q=30;w=60) ≈ 600 names/min/host |
| dns | B | all | NS lookup over 8 public resolvers, adaptive QPS 10–200 | see report |
| landing (lp) | B | only rows whose NS matches a parking/marketplace provider | HTTP(S) GET of the domain, for-sale text/marketplace/price detection | 40 concurrent |
| gd | A (key gd1), B (key gd2) | `machine` = host | GoDaddy `POST /v1/customers/MY/aftermarket/listings/available?includes=listing`, body `{"domains":[...]}`, 50 names/call | 1 in flight/key, 40 calls/min; wait out `ratelimit-reset` when remaining<10; HTML 429 → 60–120 s jitter, retry same batch |

`machine` splits work 50/50 (A 129,173 / B 129,172). Set 4/5 rows follow the original CF split; set 1–3 rows fill the balance.

## Table `names` (one row per name) — v1 columns

| column | type | meaning |
|---|---|---|
| name | TEXT PK | 4-letter label (no `.com`) |
| set_1_loose, set_2_persian, set_3_persian_wider_endings, set_4_recovered, set_5_multivowel | INT 0/1 | set membership flags from the v3 CSV |
| machine | TEXT A/B | which host owns the cf and gd work for this row |
| cf_status | TEXT | pending / in_flight / done / error / skipped |
| cf_registrable | INT 0/1 | Cloudflare says registrable |
| cf_tier | TEXT | e.g. standard / premium |
| cf_reason | TEXT | e.g. domain_unavailable |
| cf_currency, cf_reg_cost, cf_renew_cost | TEXT | pricing (only when registrable) |
| cf_checked_at | TEXT ISO, UTC+4 | |
| cf_machine | TEXT A/B | host that actually ran cf for this row |
| dns_status | TEXT | pending / in_flight / done / error / skipped |
| dns_has_ns | INT 0/1 | delegated (NS exists) |
| dns_ns1, dns_ns2 | TEXT | first two NS hosts (sorted) |
| dns_parking_provider | TEXT | afternic, sedo, dan, bodis, parkingcrew, … ; registrar defaults carry `_dns` suffix (e.g. godaddy_dns) |
| dns_checked_at | TEXT | |
| dns_machine | TEXT | host that ran dns |
| lp_status | TEXT | pending only when a provider matched, else skipped |
| lp_for_sale | INT 0/1 | landing page says for sale |
| lp_marketplace | TEXT | marketplace detected on page/redirect |
| lp_price, lp_currency | TEXT | price on page if shown |
| lp_url | TEXT | final URL after redirects |
| lp_checked_at, lp_machine | TEXT | |
| gd_status | TEXT | pending / in_flight / done / error / skipped |
| gd_listed | INT 0/1 | GoDaddy status not UNAVAILABLE |
| gd_price, gd_currency | TEXT | null (API returns AVAILABLE/UNAVAILABLE only) unless includes=listing proves otherwise |
| gd_checked_at, gd_machine | TEXT | |
| forsale_any | INT 0/1 | derived: lp_for_sale OR gd_listed |
| best_price | TEXT | derived: lowest known price (lp/gd, else CF reg cost if registrable) |
| best_source | TEXT | derived: lp / gd / cf |
| source_db | TEXT | DB label(s) that contributed to this row: `forsale-A`, `forsale-B`, or `forsale-A,forsale-B` after merge |
| cf_attempts, dns_attempts, lp_attempts, gd_attempts | INT | helper: retry counters |
| ord | INT | helper: row order in the v3 CSV |

No raw JSON columns. `in_flight` is reset to `pending` on every worker start; `error` rows are retried (claim retries attempts<3 within a run; start-up requeues error rows with attempts<5 only when `FS_REQUEUE_ERRORS=1`, optionally scoped by `FS_REQUEUE_SQL`).

## Other tables

- `requests` — one row per call, all stages: id, stage (cf/dns/landing/gd), machine, key_label (cf1/cf2/gd1/gd2/resolver/http), batch_id, names (comma list), attempt, http_code, error, ratelimit_remaining, started_at, finished_at, outcome. Legacy cf calls migrated with batch_id `legacy`.
- `run_state` — one row per worker start per stage: run_id, stage, machine, hostname, started_at, stopped_at, stop_reason, recovered_in_flight, requests, names_done, names_error, rate_setting, last_at.
- `heartbeat` — watchdog row every 5 min: at, machine, containers, restarted, counts (JSON of status counts), last_backup.
- `merge_log` — one row per merge: source_db, at, last_request_id, report (JSON).
- `merge_conflicts` — PK (name, stage, source_db): local_value, other_value, at.

## Merge to A (final store) — re-runnable at any time

```sh
# on A
cd ~/forsale
f=$(ls -1t ~/backups/dns-check/forsale-B_*.db.gz | head -1)
gunzip -c "$f" > data/peer_B.db
./fs merge-from /data/peer_B.db --label forsale-B
```

Rules, per name and per stage group (cf | dns+lp | gd):
1. Rank: done (3) > error (2) > pending / in_flight / skipped (1). If B's rank is higher, B's whole group of columns (incl. `*_machine`, `*_checked_at`) is copied to A.
2. Both done with different values → A keeps its value; the pair is written to `merge_conflicts` and counted in the report.
3. For dns+lp with both dns done: lp columns are taken from B if B's lp rank is higher.
4. Names missing on A are inserted. `source_db` gets `forsale-B` added when anything was taken.
5. B's `requests` rows (machine=B) newer than the last merged id are appended once (tracked in `merge_log`).
6. Derived columns are recomputed. Output: JSON with before/after done counts, rows taken per stage, inserts, conflicts.

Idempotent: a second run with the same file takes 0 rows and appends 0 requests (conflicts are re-reported, not duplicated).

## Running without the PC

- Every worker is a Docker container with `restart: unless-stopped`; Docker is enabled at boot, so workers come back after a reboot.
- Workers never exit on transient errors: network errors, 429 and 5xx put the batch back to `pending` and back off exponentially (5 s × 2^n, max 10 min; 401/403 → 30 min). Every batch is committed. In service mode an idle worker exits after 15 min so Docker restarts it and re-reads the queue.
- Watchdog (root cron, every 5 min, `fs-watchdog.sh`): starts Docker if down, `docker compose up -d` for any stopped stage, writes a `heartbeat` row and `data/watchdog.log`.
- Cross-backups (kayhan cron, every 10 min, `fs-backup.sh <peer>`): online SQLite snapshot → integrity_check → gzip → SSH to the peer with a dedicated key (`~/.ssh/fs_backup`). On the peer the key is `restrict` + forced command `fs-recv-backup.sh` (can only drop a file into its backup dir): it checks sha256, gzip and SQLite integrity, then keeps the newest 24. A→B lands in B `~/backups/cf-check/forsale-A_*.db.gz`, B→A in A `~/backups/dns-check/forsale-B_*.db.gz`. Log: `data/backup.log`.

### On a disconnect
- PC/agent offline: nothing changes; servers don't depend on it.
- A↔B link down: workers keep going on local DBs; backups fail and log `FAIL`/ssh errors, then resume on the next 10-min tick.
- Internet down on a host: batches go back to pending, workers back off up to 10 min and retry forever.
- Host reboot: Docker starts, containers restart, in_flight → pending, work resumes.

### Restore from the other server's backup
```sh
# e.g. A's DB is lost/corrupt; on B pick the newest A backup:
ls -1t ~/backups/cf-check/forsale-A_*.db.gz | head -1
# copy it to A (via the PC or a temporary key), then on A:
cd ~/forsale && sudo docker compose stop
gunzip -c forsale-A_<ts>.db.gz > data/forsale.db
python3 -c "import sqlite3;print(sqlite3.connect('data/forsale.db').execute('PRAGMA integrity_check').fetchone()[0])"   # ok
rm -f data/forsale.db-wal data/forsale.db-shm
sudo docker compose up -d cf gd     # B: cf dns gd
```
At most 10 minutes of work is lost; those names are simply re-checked.

## Commands
`./fs status` · `./fs export --all|--only registrable|--only flagged` · `./fs gd-probe a.com,b.com` · `./fs merge-from /data/peer.db --label forsale-B` · logs: `sudo docker compose logs -f cf|dns|gd`.

## Access incident 2026-10-25 ~10:10 (UTC+4)
The first version of `ops-authorize.sh` got its key argument split by Windows/PowerShell quoting. Its `grep -vF ""` then emptied `~/.ssh/authorized_keys` on both A and B, so the PC key `x-chief` was removed. The containers, watchdog cron and backup cron keep running, but backups fail because the backup key lines are malformed. The script has been rewritten: it reads the key from stdin, refuses anything that isn't an ed25519 key, never removes lines and makes a .bak copy first.
**Fix, done once per server from the Contabo VNC console as kayhan:** put the PC public key back into `~/.ssh/authorized_keys` (one line, from `C:\Users\Kayhan Azadi\.ssh\x-chief.pub`), `chmod 600`, then delete the broken `restrict,command=...` line. After that, re-run `ops-authorize.sh` with the peer pubkey piped in.

> DNS stage v2 (tld mode, A/B shard, LP only on marketplace NS): see dns-forsale-check.md.

## Merge result 2026-10-25 (~13:30 UTC+4) — schema v1 locked
**Final store:** server A (tm-contabo, 178.238.227.79) `/home/kayhan/forsale/data/forsale.db`. Pre-merge A backup: `data/forsale-A-premerge-1325.db`. B input: `data/forsale-B-final-1320.db` (+ `.db.gz`, sha256 checked after copy). The fs_backup peer key fails (publickey) both ways, so the copy went PC-relayed with `scp -3`, not direct.
`./fs merge-from /data/forsale-B-final-1320.db --label forsale-B` gave: 258,345 rows. cf and dns are done on all 258,345 rows. lp: 134,673 done, 11,186 error, 112,486 skipped (no LP-enabled NS). gd: 27,850 done, the rest pending (GoDaddy kept stopped). Every row with a run stage has its machine column set; only never-run lp/gd rows have none. Rows taken from B: cf 91,821, dns 139,676, gd 14,450. merge_conflicts = 56, all in dns. All 56 are in the A/B shard overlap (ord 21,004–21,666), where both servers scanned the same name and got different NS answers (NS changed, or one side got nothing). A's value was kept and B's is logged in merge_conflicts.
For-sale pool (lp_for_sale=1 OR NS class marketplace/parking/investor_portfolio): 125,188 names, exported to `data/forsale_pool_merged.csv`. lp_for_sale=1: 87,901; forsale_any: 87,903; cf_registrable: 0.
Schema v1 is locked: the column set of `names` and `merge_conflicts` won't change without a version bump.

## B no-NS recheck, final state, backup (2026-10-25 ~14:10 UTC+4)
- All 2,285 B-owned `dns_has_ns=0` names were rechecked against the .com registry with retries, using a public resolver as a second opinion (`archive/recheck_nons.py`; the registry answer is authoritative). 1,917 are actually delegated and were updated on A (`dns_machine='A'`); 368 are still NXDOMAIN. LP ran on the 626 that match an LP-enabled provider.
- B was then synced with `sync_rows.py` (1,917 rows; pre-sync copy at B `data/forsale-B-presync.db`).
- When dns restarted, old LP errors were retried. That added only 119 done rows; the 11,461 that are left are terminal (attempts ≥3).
- A final: 258,345 rows; cf and dns all done; no NULL machine columns; integrity ok. LP: done 135,024 / error 11,461 / skipped 111,860.
- Counts: lp_for_sale=1 88,043; forsale_any 88,045; **pool 125,584** (lp_for_sale=1 OR NS class marketplace/parking/investor_portfolio).
- App export: `~/forsale/data/app_export_purchasable.{csv,db}` on A, also in `quick-brand/data/forsale/`. Contains 125,584 rows: evidence sale_page 88,043 and nameserver 37,541.
- Backup: `quick-brand/data/forsale/backup-2026-10-25/` holds the A merged DB (.gz), the B final DB (.gz), A/B requests CSV.gz, both pool CSVs and `SHA256SUMS` (verified after copy).