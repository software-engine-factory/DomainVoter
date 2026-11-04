# For-sale lp-error retry and 4L unified-rates re-export (2026-10-28)

All times are UTC+4. Server clocks are UTC.

## 1. Retry of errored lp checks

Scope: only rows with `lp_status='error'` in the three in-scope pipelines (3L/A, 5L/A, 5L/B; the 11,605 4L/A errors were out of scope).
Each pipeline got exactly 2 requeue rounds (`FS_REQUEUE_ERRORS=1`, `FS_REQUEUE_SQL="AND lp_status='error' AND lp_attempts=N"`, N=3 then 4) via `tools/forsale/retry.sh`, with a pre- and post-retry backup (`backup_db.py`, sqlite online backup + integrity check + sha256 + gzip).
All remaining errors are now at `lp_attempts=5`, so no further start-up requeue will pick them up.

| Pipeline | Retried | Resolved | Sale page (lp_for_sale=1) | Not for sale | Still error | Purchasable now | Already exported | NEW purchasable | RETRY_DONE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 3L / A | 625 | 2 | 0 | 2 | 623 | 382 | 382 | 0 | 01:17 |
| 5L / A | 20,143 | 4,240 | 2,995 | 1,245 | 15,903 | 11,960 | 10,130 | 1,830 | 02:14 |
| 5L / B | 27,497 | 6,709 | 5,655 | 1,054 | 20,788 | 16,427 | 12,782 | 3,645 | 02:58 |
| **5L total** | 47,640 | 10,949 | 8,650 | 2,299 | 36,691 | 28,387 | 22,912 | **5,475** | |

The persistent errors are hosts that still do not answer.

### Supplementary exports (NEW purchasable names only, DomainVoter column spec)

In contabo `~/forsale/data/` and in the repo's `data/forsale/` (git-ignored):

| File | Rows | sha256 |
|---|---:|---|
| app_export_3L-retry-2026-10-28.csv | 0 (header only) | 67084b7e438baeb3bf021274bc1cfb5b3fed86b7373bc1f33ed60ad7d26f2670 |
| app_export_3L-retry-2026-10-28.db | 0 | 971e1c980381fe0b618ed8216aa49b509ecdf13b5791413698644ea33b15af55 |
| app_export_5L-retry-2026-10-28.csv | 5,475 | d4014f3b53fc1336d9c9ad2ef66b11ce15aa745115a7eea8aa00c33c69a952d7 |
| app_export_5L-retry-2026-10-28.db | 5,475 | 1cfdd59d7bffd5b21623207307ef232921ded9a1053586d57ab95c388cd88246 |

5L NEW breakdown: evidence all sale_page; currency None 5,054 / USD 420 / EUR 1 (421 with price_usd); sets: set_1_loose 2,844, set_3 1,483, set_4_recovered 317, set_5_multivowel 1,985.
Side file `app_export_5L-retry-2026-10-28.upgrades.csv` lists 3,175 names that were already exported on nameserver evidence and now also show a sale page (informational only, not in the supplement).
The 3L-2026-10-26 / 5L-2026-10-26 exports were opened read-only and not modified.

### New unified DB copy

`backup-2026-10-28/forsale_unified_3-4-5L-20261028.db` (unified_retry.py from the 2026-10-27 copy; integrity ok).
db sha256 2e56c79a845bca6a771ed5b9e7dd01b43b921829159250d5b918d7a0e8eb2b5d, gz sha256 55e88189c66ef33ea43bf93fc96cb720e096c8e4f2531316011dcdeb94476cff.
5L purchasable 410,243 -> 415,718 (+5,475); 5L lp errors 47,640 -> 36,691; 3L lp errors 625 -> 623; 4L unchanged.

### Verification (two independent counts)

1. `retry_extract.py` + `export_retry.py` + `unified_retry.py`.
2. `verify_retry.py scan` (pre vs post DB vs existing export CSV, separate code) then `verify_retry.py check` against the supplement CSV and the new unified copy: 3L expected 0 / in csv 0, 5L expected 5,475 / in csv 5,475, no missing, extra or field mismatches, ok=true for both.

## 2. 4L re-export with unified rates (NOT applied to prod)

Tag `4L-rates-2026-10-28`, rates USD 1, EUR 1.1188, GBP 1.3348. 4,329 rows (USD 4,326 / GBP 2 / EUR 1), verified with `verify_4l_rates.py`.
Price changes vs `app_export_purchasable_usd.db` (old rates EUR 1.16 / GBP 1.34):

| Name | Cur | Price | Old USD | New USD | Change |
|---|---|---:|---:|---:|---:|
| aoyt | GBP | 24995 | 33,493.30 | 33,363.33 | -129.97 (-0.39%) |
| lyco | GBP | 15 | 20.10 | 20.02 | -0.08 (-0.40%) |
| uqze | EUR | 399 | 462.84 | 446.40 | -16.44 (-3.55%) |

## Scripts

`retry.sh`, `backup_db.py`, `retry_extract.py`, `export_retry.py`, `verify_retry.py`, `unified_retry.py`, `export_4l_rates.py`, `verify_4l_rates.py`, plus the detached post-processing glue `retry_postA.sh` / `retry_postB.sh` (B -> A copy goes through the PC; postA waits for `B_ROWS_READY`).
