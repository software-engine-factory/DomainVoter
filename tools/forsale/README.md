# tools/forsale — .com for-sale pipeline

Checks candidate .com names (4L: 262,495 on A; 3L: 17,576 in `~/forsale3`; 5L: 3,125,682 split A/B in `~/forsale5`): registrability (Cloudflare Registrar), nameservers (DNS),
landing page "for sale" detection (LP), and GoDaddy listings (stopped). It ran on two servers,
**A** (`ssh contabo`, final store) and **B** (contabo-b, now retired), sharded with `DNS_SHARD_SQL`,
and was then merged into A. Data lives in `~/forsale/data/` on each server (`forsale.db`, SQLite WAL).
Full design: `docs/forsale-pipeline.md`; DNS details: `docs/dns-forsale-check.md`.

## Scripts
| File | Purpose | Usage |
|---|---|---|
| `fspipe.py` | The pipeline. Subcommands: `cf`, `dns` (DNS then LP), `gd` (each with `--service`), `gd-probe`, `status`, `export [--all\|--only registrable\|flagged]`, `merge-from <db> [--label]`. When a stage starts, it always resets its `in_flight` rows to `pending`. `error` rows (attempts<5) are re-queued **only when `FS_REQUEUE_ERRORS=1`** (default off since 2026-10-26); `FS_REQUEUE_SQL` is appended to that UPDATE's WHERE to scope it (e.g. `AND source_db='3L'`). | services run it via compose; one-offs via `./fs <subcommand>` |
| `ns_rules.json` | NS hostname → provider/class rules (marketplace, parking, investor_portfolio, registrar_dns …); baked into the image (`NS_RULES_FILE`). | edit, then rebuild the image |
| `Dockerfile`, `docker-compose.yml` | Image `fspipe:local`; services `cf`, `dns`, `gd` (containers `fs-cf`, `fs-dns`, `fs-gd`), all mounting `./data:/data`. | `docker compose build && docker compose up -d cf dns` |
| `fs` | Runs a one-off fspipe subcommand in a throwaway container on the live DB (WAL-safe). Don't run `./fs cf\|dns\|gd` while that service is up. | `./fs status`, `./fs export --all`, `./fs merge-from /data/other.db` |
| `fs-watchdog.sh` | Root cron, every 5 min: restarts any stopped stage container and writes a heartbeat. | `fs-watchdog.sh "cf gd"` (A) / `"cf dns gd"` (B) |
| `fs-backup.sh` | Online SQLite backup, integrity check and gzip, pushed to the peer over a restricted key. Peer backups currently fail because the A↔B key fix was skipped. | `fs-backup.sh <peer-ip>` (cron every 10 min) |
| `fs-recv-backup.sh` | Forced command on the receiving side: verifies sha256, gzip and integrity, then keeps the newest 24. | invoked by sshd only (`command=` in authorized_keys) |
| `ops-setup.sh` | Idempotent server setup (docker, backup key, dirs, cron). | `ops-setup.sh <A\|B> <peer_ip>` |
| `ops-authorize.sh` | Adds the peer backup key with restrict and a forced command (it backs up authorized_keys first). Do not run it without a review. | `ops-authorize.sh <dir> <prefix> < peer.pub` |
| `sync_rows.py` | Copies the dns_*/lp_* columns for a list of names from one DB to another (used to keep B consistent after a recheck). | `python /data/sync_rows.py dump --db A.db --names list --out rows.json`; `... apply --db B.db --rows rows.json` |
| `export_app.py` | App dataset: pool = `lp_for_sale=1` OR NS class in marketplace/parking/investor_portfolio, with `evidence` (`sale_page`/`nameserver`) and `dns_ns_class`. Writes `.csv` and `.db`. | `docker run --rm -v ~/forsale/data:/data --entrypoint python fspipe:local /data/export_app.py` |
| `final_export.py` | Final per-length DomainVoter exports (pass 1). Purchasable → `app_export_<tag>.{db,csv,manifest.json}` (table `app_names`: export_app columns + `price_usd, length, shape, set4_part, import_tag, best_currency`); registrable → `registrable_<tag>.*` (table `free_names`: name without .com, length, set_1..set_5, shape, set4_part, `cf_free=1`, `cf_checked_at` ISO +04:00, `reg_price_usd` from Cloudflare, `reg_registrar='cloudflare'`, import_tag). Several `--stage` DBs are merged (5L = A+B); rows in candidate `ord` order; manifest has checks, rates and sha256s. | `python3 final_export.py --stage A.db [--stage B.db] --cands candidates_5L.db --rules ns_rules.json --tag 5L-2026-10-26 --length 5 --outdir ~/forsale/data` |
| `verify_export.py` | Pass 2, independent pure-SQL recount over the stage DBs, then checks the export DBs/CSVs/manifests against it (name diffs, evidence, price_usd, overlap, sha256). | same `--stage/--rules/--cands` plus `--exp app_export_X.db --reg registrable_X.db --length N` |
| `build_unified.py`, `unified_fixshape.py`, `reconcile_unified.py` | One backup DB with every checked 3L/4L/5L name (all stage columns + length, server, batch_tag, shape, shape_norm, ns_class, evidence, purchasable, cf_free, price_usd), and its name-level reconciliation against the per-length exports. `shape` is the candidates-file shape (computed for 4L-original); `unified_fixshape.py` adds `shape_norm` (a/e/i/o/u=V, y=Y, else C on every row) and rewrites the meta notes. Backup only, not for import. | `python3 build_unified.py OUT.db`; `python3 unified_fixshape.py OUT.db`; `python3 reconcile_unified.py OUT.db` |
| `retry.sh`, `backup_db.py` | Landing-page error retry (2026-10-28): online pre-retry backup (`backup_db.py`, deployed as `~/fsfinal/backup.py`), list of `lp_status='error' AND lp_attempts=3` names, then 2 rounds of `docker exec -e FS_REQUEUE_ERRORS=1 -e FS_REQUEUE_SQL="AND lp_status='error' AND lp_attempts=N"` (N=3, then 4) in the idle dns container (no `--service`, exits when the queue is empty), then post-retry backup and gzip. Writes to `~/forsale/data/backup-2026-10-28/`. | `retry.sh ~/forsale5 fs5-dns forsale5.db A-forsale5` |
| `retry_extract.py`, `export_retry.py`, `verify_retry.py` | Supplementary export after the retry: copy the retried rows (`retry-rows-<label>.db`), then `app_export_<L>L-retry-2026-10-28.{db,csv,manifest.json}` with only NEW purchasable names (not in the export already imported; final_export.py rule and columns) plus `.upgrades.csv` (already-exported names whose evidence/price changed, info only). `verify_retry.py scan/check` is the independent second pass (pre/post copies, existing CSV, unified DB). | see `docs/forsale-retry-2026-10-28.md` |
| `unified_retry.py` | New dated copy of the unified 3-4-5L DB with the retry applied (matched on name+server; export_tag = retry tag for newly purchasable names; meta `retry_2026_10_28`, `counts`, `counts_2026_10_27`). | `python3 unified_retry.py SRC.db DST.db ns_rules.json rows.db:A:5:5L-retry-2026-10-28 ...` |
| `export_4l_rates.py`, `verify_4l_rates.py` | 4L priced names re-exported with the unified rates (tag `4L-rates-2026-10-28`, plus `.price_changes.csv` vs the files DomainVoter imported) and its independent check against the unified DB. Not applied to prod. | `python3 export_4l_rates.py [outdir]`; `python3 verify_4l_rates.py` |
| `archive/` | One-off and scratch scripts (an.py, mk.py, patch3.py, requeue.py, t2.py, deploy.sh, xc.sh, migrate.py, recheck_nons.py), kept for reference. Each has a usage header. | — |

## Env vars (`.env`, chmod 600, never commit; template `.env.example`)
`FS_MACHINE` (A|B, written to the `*_machine` columns) · `FS_DATA`, `FS_DB_LABEL` (data dir / DB label) ·
`CLOUDFLARE_API_TOKEN`, `CF_ACCOUNT_ID`, `CF_KEY_LABEL` (cf1 on A, cf2 on B), `CF_WINDOW_CAP` ·
`GODADDY_SSO` (KEY:SECRET), `GD_KEY_LABEL`, `GD_PER_MIN`, `GD_URL` (GoDaddy is **stopped**) ·
`DNS_RESOLVERS`, `DNS_MODE` (`tld` = ask the .com registry servers), `DNS_SHARD_SQL`, `DNS_BATCH`, `DNS_QPS_START/MAX/MIN` ·
`HTTP_CONCURRENCY`, `LP_TIMEOUT`, `LP_WEAK` · `NS_RULES_FILE`. ·
`FS_DB` (full path of the SQLite DB; overrides `FS_DATA`/forsale.db, used for the 3L/5L stages `forsale3.db`/`forsale5.db`) · `FS_REQUEUE_ERRORS` (`1` = re-queue `error` rows with attempts<5 at stage start; default off) · `FS_REQUEUE_SQL` (extra SQL appended to the re-queue WHERE, e.g. `AND source_db='3L'`).

## Currency rates (all exports from 2026-10-27 on)
`price_usd` = `best_price` × fixed rate: USD 1.0, **EUR 1.1188**, **GBP 1.3348** (ECB euro reference rates of 2026-10-26: 1 EUR = 1.1188 USD, 1 EUR = 0.83820 GBP → 1 GBP = 1.1188/0.83820 USD). The currency is `lp_currency` for `best_source='lp'` and `cf_currency` for `cf`; other currencies give NULL. The same set is in `final_export.py`, `verify_export.py` and `build_unified.py`. Older files used other rates: `export_app.py` 1.08/1.27, and the 4L files DomainVoter imported on 2026-10-26 (`app_export_purchasable_usd`, `app_export_4L-gap-2026-10-26`) 1.16/1.34. Re-export 4L if the app needs one rate set everywhere.

## Run
```
cd ~/forsale && docker compose build && docker compose up -d cf dns   # keep gd stopped
./fs status            # JSON progress per stage and set
./fs export --all      # CSV export
docker run --rm -v ~/forsale/data:/data --entrypoint python fspipe:local /data/export_app.py
```
To use fspipe.py as a library: it has no `__main__` guard, so exec it up to `p = argparse.ArgumentParser()` with `__file__` set (see `archive/recheck_nons.py`).

## Restore
Backups are in `quick-brand/data/forsale/backup-<date>/` and contain `SHA256SUMS`.
```
sha256sum -c SHA256SUMS                       # or Get-FileHash on Windows
docker compose stop cf dns; gunzip -c forsale-A-final.db.gz > ~/forsale/data/forsale.db
rm -f ~/forsale/data/forsale.db-wal ~/forsale/data/forsale.db-shm
sqlite3 ~/forsale/data/forsale.db 'PRAGMA integrity_check'
```

## Merge (B → A, done; B is retired)
1. Stop both sides, then `sqlite .backup` each DB.
2. Copy B to A through the PC. B (contabo-b) is retired; its final DB was already merged into A.
3. On A: `./fs merge-from /data/forsale-B-final.db --label B`. For each stage, B's results fill in rows that B owns or that A has not finished.
4. Verify row count 258,345, cf/dns all done, machine columns set, `integrity_check`.
5. After any later fix on A, push the changed rows to B with `sync_rows.py`.

## build_candidates.py: candidate lists for 3, 4 and 5 letters

Builds the input for fspipe for one length, with the DomainVoter set labels and the loose sound filter.
Rules in plain words and the final counts: `docs/forsale-multilength.md`. Run plan: `docs/forsale-multilength-run-plan.md`.

```
python tools/forsale/build_candidates.py --length 3                    # all 17,576, labels only
python tools/forsale/build_candidates.py --length 5                    # 3,125,682 (sets 1/3/5 + filtered set_4)
python tools/forsale/build_candidates.py --length 4 --only data/name-lists/gap-4letter-ccvc.txt --tag gap   # 4,150
```

Writes `data/forsale/candidates/candidates_<n>L[_tag].csv`, a `.db` (table `candidates`) and a `.manifest.json`
(counts + sha256). Columns: `name,length,set_1,set_2,set_3,set_4,set_5,set4_part,shape,ord`.
`set_2` is always 0 (retired). `set4_part` is `main`, `vowel_edge`, `y_vowel` or `none`. `shape` uses C/V, and Y
where y is the vowel. Stdlib only; 5L takes about 1 minute.
The set rules are copied from `lab/name-inventory-calc/count_sets_passB.py`, the filter from `sound_filter_5l.py` (loose).
