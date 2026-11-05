# Cloudflare Registrar .com availability check — spec & handoff

Status as of 2026-10-24 20:35 (UTC+4): **full run of 54,364 names in progress** on Contabo as Docker service `cf-check`.
Source code: `tools/cf-check/` in this repo (identical to what runs on the server, minus `.env` and DB).

## 1. Purpose
Authoritatively check `.com` registrability for every name in the 4-letter pronounceable name lists, store every result in an
isolated database, and export only the **registrable** names (with price and set membership) for the UI/backend teammate.

## 2. Cloudflare endpoint
`POST https://api.cloudflare.com/client/v4/accounts/{account_id}/registrar/domain-check`
Docs: https://developers.cloudflare.com/api/resources/registrar/methods/check/
- Auth: `Authorization: Bearer <API token>` (custom token with Registrar permission). Body: `{"domains": ["abcd.com", ...]}`, **1–20 FQDNs**.
- Read-only, real-time registry query, not cached. Malformed names may be omitted from the response.
- Response `result.domains[]`:
  - `name` (FQDN, punycode)
  - `registrable` (bool) — true = can be registered via API; pricing included.
  - `tier` — `standard` | `premium`. Always present when registrable=true; may be absent when false.
  - `reason` — only when registrable=false: `domain_unavailable` (registered/reserved), `domain_premium` (premium; API registers standard only),
    `extension_not_supported_via_api`, `extension_not_supported`, `extension_disallows_registration` (the last three don't apply to .com).
  - `pricing` — only when registrable=true: `{currency, registration_cost, renewal_cost}` as **strings** (e.g. "10.46").
- Errors: 1006 (empty array), 1007 (>20 domains), 1008 (no valid domains); `success:false`, `result:null`.

## 3. Rate limit (discovered) and limiter
- Global documented limit: 1,200 requests / 5 min per user; exceeding it blocks all API calls for 5 minutes (HTTP 429).
- **Endpoint-specific limit (from response headers, not in docs):**
  `Ratelimit-Policy: "registrar_domain_check";q=30;w=60` and `Ratelimit: "registrar_domain_check";r=<remaining>;t=<sec to reset>`.
  → **30 requests / 60 s = 600 names/min.** Bucket refills ~1 request / 2 s.
- Limiter (`Limiter` in cfcheck.py): sliding window capped at 30 per 60 s (env `CF_WINDOW_CAP`, `CF_WINDOW_S`), min interval 2.0 s, 2 worker threads
  (latency ~0.9–1 s, so one thread can't fill the quota alone). If `Ratelimit` reports r<=1 it pauses until `t`. On 429 it honours
  `Retry-After` (default 60 s pause) and doubles the interval; on 5xx/network errors it doubles the interval and pauses; each success
  decays the interval 10% back toward 2.0 s. Observed: steady 30 req/min, zero 429s.
- Full 54,364 names = 2,719 requests ≈ 91 minutes at the ceiling.

## 4. Server layout (Contabo, `ssh contabo`, user kayhan, sudo docker)
```
~/cf-check/
  cfcheck.py  Dockerfile  docker-compose.yml  cf  (helper)  .env (chmod 600)
  inputs/   all-sets_4-letters.csv, set-3_..._one-per-line.txt   (mounted read-only at /inputs)
  data/     cfcheck.db (SQLite, WAL), status.json, exports/, verify.py, cfcheck.pre-sets.db (backup before set import)
```
- `.env` holds `CLOUDFLARE_API_TOKEN` and `CF_ACCOUNT_ID`. The token was copied without ever being printed; never echo/cat it or pass it on a command line. See `.env.example`.
- Fully isolated: own compose project, own image `cf-check:local`, own bridge network, 256 MB memory cap. It does not touch the name-swipe app, its PocketBase, or Coolify/Traefik.
- Python 3.12 stdlib only (urllib, sqlite3).

## 5. Inputs
`data/name-lists/` in this repo:
| file | unique names |
|---|---|
| set-1_loose/set-1_loose_4-letters_one-per-line.txt | 49,015 |
| set-2_persian/set-2_persian_4-letters_one-per-line.txt | 27,153 |
| set-3_persian-wider-endings/set-3_persian-wider-endings_4-letters_one-per-line.txt | 27,333 |
| all-sets_4-letters_one-per-line.txt (union) | 54,364 |

`all-sets_4-letters.csv` (built from the above): `name,set_1_loose,set_2_persian,set_3_persian_wider_endings` (true/false, several can be true), same order as the union txt.
Verified: in all three 21,984; only set 1 27,031; set 3 minus set 2 = 180 (set 2 ⊂ set 3); nothing outside the union, nothing missing.

## 6. Database schema (`data/cfcheck.db`)
- `names` (PK `domain`): name, domain, source_list, source_order, **status** (`pending|in_flight|done|error`), registrable (0/1), tier, reason,
  currency, registration_cost, renewal_cost, checked_at (ISO, +04:00), attempts, last_error, set_1_loose, set_2_persian, set_3_persian_wider_endings (0/1).
- `memberships` (source_list, source_order, domain): order of each imported list (used by export).
- `requests`: id, ts, batch_size, domains (comma list), http_code, latency_ms, error, rl_headers (JSON of Ratelimit/Ratelimit-Policy/Retry-After/cf-ray).
- `run_state`: run_id, started_at, stopped_at, stop_reason (`SIGTERM|queue_empty|max_requests|max_consec_fail`), last_request_at, requests, names_done,
  names_error, http_429, http_5xx, consec_fail, limiter_interval_s, limiter_pause_until, rl_last, recovered_in_flight, max_requests, hostname. One row per process start.

## 7. State management, resume, restart
- Worker claims 20 rows `pending` (or `error` with attempts < 3) in a transaction and marks them `in_flight`; order: source_list, source_order.
- After the response, ONE transaction writes the `requests` row, sets each returned domain to `done` with its result, marks omitted/failed ones `error` (attempts+1, last_error), and updates `run_state`.
  So a row is `done` only together with its saved result; a crash can never lose a result or mark something done without data.
- On every start, `in_flight` rows go back to `pending` (count stored in `run_state.recovered_in_flight`).
- Imports are `INSERT OR IGNORE` — re-importing never resets results. `import-sets` only updates the set flags.
  The 100 names checked in the 5-request trial kept their results and were not re-checked.
- SIGTERM (docker stop/restart) → finish in-flight requests, record `stop_reason=SIGTERM`, exit.
- Compose `restart: unless-stopped` → resumes automatically after container crash, `docker restart`, or server reboot (docker daemon enabled).
- When the queue is empty the service records `queue_empty` and idles (no restart loop). On `max_consec_fail` it exits 3 and Docker restarts it (the limiter starts cautiously again).
- **Restart test (2026-10-24 20:32 UTC+4):** `docker restart cf-check` mid-run → run 1 stopped `SIGTERM` after 32 requests, run 2 started 1 s later;
  `verify.py`: 0 domains sent more than once, 0 re-sent after done, 0 errors, 0 rows with attempts>1.

## 8. Commands (on server, in ~/cf-check)
`./cf <cmd>` runs a throwaway container on the same data (safe while the service runs).
- `./cf import /inputs/<list>.txt [--source NAME]` — plain one-per-line list.
- `./cf import-sets /inputs/all-sets_4-letters.csv` — names + set flags.
- `./cf status` — counts by status, results by reason, registrable by tier, by-set counts, **pricing_missing_registrable**, latest run_state, req/min (last 200), avg latency, ETA, last 5 errors; also writes `data/status.json`.
- `./cf export [--all] [--source NAME]` — see §9.
- `sudo docker exec cf-check python /data/verify.py` — duplicate/integrity check.
- `./cf run --max-requests N` — manual bounded run. **Only when the service is stopped** (two runners would compete for the same quota).

## 9. Export
Default: only `status=done AND registrable=true` → `data/exports/<source>_cf_registrable.{csv,json}`; `--all` → `<source>_cf_all.{csv,json}` (unchecked rows have empty fields). Order = source list order.
- CSV: `name,domain,registrable,tier,reason,currency,registration_cost,renewal_cost,checked_at,set_1_loose,set_2_persian,set_3_persian_wider_endings,pricing_missing`
- JSON: `{source, filter, count, pricing_missing, results:[{name,domain,registrable,tier,reason,pricing:{currency,registration_cost,renewal_cost}|null,checked_at,set_1_loose,set_2_persian,set_3_persian_wider_endings,pricing_missing}]}`
- No raw response field. Use source `all-sets_4-letters` for the combined dataset.

## 10. Anomaly check
Cloudflare says registrable=true always includes pricing. To verify, `status.pricing_missing_registrable` counts registrable rows where currency, registration_cost
or renewal_cost is missing or empty, broken down `by_tier` (premium/standard). These rows are kept and exported with `pricing_missing=true`.

## 11. Safety stops
Stops after 10 consecutive failed requests (`--max-consec-fail`); retries a name at most 3 times (`--max-attempts`); `--max-requests` cap for trials; 429 backoff; 60 s HTTP timeout.

## 12. Ops runbook
- Start/resume: `cd ~/cf-check && sudo docker compose up -d`
- Stop (keeps state): `sudo docker compose stop` (no auto-restart until `up -d`/`start`).
- Progress: `./cf status` or `sudo docker logs -f --tail 20 cf-check` or `cat data/status.json`.
- Export: `./cf export` (registrable) / `./cf export --all`; copy `data/exports/*` off the server with scp.
- Re-run errors: errors under 3 attempts are retried automatically. To force more: `sudo docker compose stop`, then
  `./cf run --max-attempts 6` (or reset in SQL: `UPDATE names SET status='pending', attempts=0 WHERE status='error'`), then `up -d`.
- Add a new list: put it in `inputs/`, `./cf import ...` or `import-sets ...`; the running service picks up new pending rows (restart it if it's idling at queue_empty).
- Rebuild after code change: `sudo docker compose build && sudo docker compose up -d`.
- Rate tuning: `CF_WINDOW_CAP` / `CF_WINDOW_S` in `.env` (default 30 per 60 s, matching the header policy).

## 13. Current run status
Started 2026-10-24 20:31 (UTC+4). Before it, 100 names were done from the 5-request trial. Steady rate is 30 req/min (600 names/min), so the finish is expected around 22:00 (UTC+4).
Check live with `./cf status`.

---
## 2026-10-25: moved into the for-sale pipeline (schema v1)
The CF check now runs as stage `cf` of the unified pipeline: `~/forsale` on both hosts, container `fs-cf`. A uses key cf1 on `machine='A'` rows and B uses key cf2 on `machine='B'` rows, each at 30 req/min × 20 names. The legacy `~/cf-check` DBs were migrated with no loss: 76,904 done rows before, 76,904 after, integrity ok. They are kept read-only as `~/forsale/data/legacy_cfcheck_{A,B}.db`. Full schema, merge and ops: `forsale-pipeline.md`.

```mermaid
flowchart LR
  CSV[all-sets_4-letters_v3.csv<br/>258,345 names, 5 set flags] --> MIG[migrate.py<br/>+ legacy cfcheck.db A/B]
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

