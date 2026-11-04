# For-sale funnel: run plan for the 4L gap, 3L and 5L

Status: **plan only, nothing started.** Written 2026-10-26 (UTC+4). Sets and counts: `forsale-multilength.md`.
Tooling: `tools/forsale/` (fspipe.py, ns_rules.json v2, fs-watchdog.sh, fs-backup.sh, export_app.py).

## 1. Funnel (same as 4L, DNS first)

```mermaid
flowchart LR
  C[candidates_nL.db] --> S[seed fspipe names table]
  S --> D[DNS: NS lookup at a-m.gtld-servers.net, A+B sharded]
  D -->|no NS = not registered| F[Cloudflare registrar check]
  D -->|NS in marketplace / parking class| L[LP: landing-page check, runs in parallel]
  D -->|other NS| X[registered, not flagged]
  F --> R[registrable list]
  L --> P[purchasable: sale_page]
  D --> N[purchasable: nameserver evidence]
```

- **DNS** queries the `.com` gTLD servers directly, adaptive 150–600 QPS, batches of 1,000.
  Shard with `DNS_SHARD_SQL` so each name has exactly one owner: A takes even `ord`, B takes odd `ord`.
- **Cloudflare** only gets names DNS found with no nameservers (`dns_has_ns=0`). The other names are set to `cf_status='skipped'` at seed time and flipped to `pending` by DNS.
- **LP** runs inside the DNS process (`lp_loop`) and only on the marketplace, parking and LP-enabled registrar-default
  classes from `ns_rules.json` (same switch as 4L). On 4L that was about 135k LP checks for 258k names (≈52% of registered names).
- GoDaddy stays off.

## 2. Databases

| Stage | DB | Notes |
|---|---|---|
| 4L gap | `~/forsale/data/forsale.db` (existing) | 4,150 rows appended with new `ord` after the current max; schema v1 unchanged; `source_db='gap-ccvc-2026-10-26'` |
| 3L | `~/forsale3/data/forsale3.db` | new, same schema |
| 5L | `~/forsale5/data/forsale5.db` | new, same schema; set_1/3, set_4 and set_5 run as three sequential stages using a `set_*` filter |

Seeding (per DB): `ATTACH 'candidates_nL.db' AS cand; INSERT OR IGNORE INTO names(name,set_1_loose,set_2_persian,set_3_persian_wider_endings,set_4_recovered,set_5_multivowel,ord) SELECT name,set_1,set_2,set_3,set_4,set_5,ord FROM cand.candidates;`
Before the 4L gap merge, take a dated copy of `forsale.db` with its sha256 (same as the 2026-10-25 backup step).

## 3. Fail-safes (reused from 4L)
- **Watchdog:** `/etc/cron.d/fs-watchdog` on A and B restarts dead `cf`/`dns` containers and writes a heartbeat. One watchdog line per DB/length.
- **Resumable, no redos:** every stage claims rows by status (`pending`, or `error` with attempts < 3). A restart resumes where it stopped; `done` rows are never re-queried. Each request is logged in `requests`.
- **A↔B backups:** `fs-backup.sh` / `fs-recv-backup.sh` every hour. The A↔B key is still broken; until fixed, relay with `scp -3` through K's PC.
- **Merge:** at the end, `fspipe merge-from` pulls B's rows into A's DB; conflicts land in `merge_conflicts`, then `PRAGMA integrity_check`.
- **Backup to K's PC:** after each stage, copy the DB + sha256 to `quick-brand\data\forsale\backup-<date>\` (untracked).

## 4. Order and ETA (A+B combined)

Rates: DNS 17,000/min, Cloudflare 1,200/min (free share only), LP 1,600/min (≈52% of registered names, parallel to DNS/CF).
Wall time ≈ max(DNS + CF, LP), since CF follows DNS and LP runs alongside both.

| # | Stage | Names | Free share | DNS | CF | LP | Wall |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | 4L gap | 4,150 | ~0% | 0.2 m | 0 | 2,170 → 1.4 m | **~5 min** (incl. setup) |
| 2 | 3L, all | 17,576 | 0% | 1.0 m | 0 | 9,190 → 5.7 m | **~10 min** |
| 3 | 5L set_1 / set_3 | 1,063,856 | ~39% | 63 m | 414,900 → 346 m | 339,400 → 212 m | **~6.8 h** |
| 4 | 5L set_4 (filtered) | 189,917 | ~80% | 11 m | 151,900 → 127 m | 19,900 → 12 m | **~2.3 h** |
| 5 | 5L set_5 | 1,871,909 | ~80% | 110 m | 1,497,500 → 1,248 m | 195,800 → 122 m | **~22.6 h** |
| | **Total** | **3,147,408** | | 3.1 h | 28.7 h | 5.9 h | **~32 h, ~37 h with 15% buffer** |

- Cloudflare is the bottleneck (about 90% of the time). DNS of the next stage can start while Cloudflare finishes the
  previous one, which saves about 3 hours.
- The free-share figures are from the live samples (5L sets 1/3: 9,500 names; sets 4/5: ~80% estimate). Stage 4 and 5 ETAs move most if that share is off.
- Stop points: after stage 3 there is a usable 5L pool; stage 5 can be dropped or postponed without touching the others.

## 5. Outputs
- **App export per length:** `export_app.py` → `app_export_purchasable_<n>L.{csv,db}` (table `app_names`), one row per
  purchasable name tagged by evidence: `sale_page` (LP found a sale page, with marketplace and price) or `nameserver`
  (marketplace/parking NS only). Columns include the set flags and `set4_part`. Prices keep their currency; `price_usd`
  converts EUR/GBP (fix needed before import).
- **Registrable list** (new for 5L): `registrable_5L.csv` from Cloudflare (`cf_registrable=1`) with registration cost. Not for DomainVoter by default.
- **DomainVoter:** additive import with a batch marker (migration v9), new rounds only, existing rounds untouched (see DomainVoter Deploy's plan).
- **Report:** an executive report per length, same format as `docs/reports/forsale-executive-report-2026-10-25.html`.
