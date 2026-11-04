# GoDaddy aftermarket API: sample run (2026-10-27)

The run was on 2026-10-28, 00:01–00:33 (UTC+4) = 2026-10-27, 20:01–20:33 UTC. It used both keys: gd1 on server A and gd2 on server B. The sources were the final DBs, opened read-only. Results were written to a separate DB.
Data: `data\forsale\godaddy-sample-2026-10-27\`

## Verdict: don't bring the API back. If anything, use GoDaddy's free auction feeds.

- **The endpoint checks GoDaddy *Auctions* only** (expired auctions and closeouts). Every one of the 63 hits had `listingType = EXPIRY_AUCTIONS`. It does **not** see Afternic buy-now or make-offer listings:
  - 0 of 122 Afternic sale-page controls came back as hits.
  - Afternic pages for biuv.com and dqku.com show "is available for sale", yet the API returned UNAVAILABLE for both.
  - That explains the "unreliable" judgement on 10-25. The API wasn't flaky; it answers a different question.
- **Uplift is small, and it's all short-lived expiring names.**
  - 3L: 0 hits.
  - 4L: 0 hits.
  - 5L: about 0.18% of not-purchasable names (about 1,340 names). They're expired names at auction for a few days, mostly at $1.
- **The API added nothing beyond the free feeds.** All 63 API hits, and all 5 not-purchasable hits, were already in GoDaddy's public inventory feeds (`inventory.auctions.godaddy.com`).
  - The feeds cover every name and cost nothing.
  - Cross-matching all lengths takes seconds. The full API run would take about 3 days because of WAF throttling.

## Sample design

The sample was stratified random with seed 20261027 (`gd_sample.db`). It has 2,477 names, all of which got an answer (0 missing).

| Group | 3L | 4L | 5L |
|---|---|---|---|
| Not purchasable (strata: godaddy_dns, expired_pending_delete, lp_error, other) | 200 | 800 | 1,000 |
| Afternic/GoDaddy sale page (control) | 24 | 49 | 49 |
| Other-marketplace sale page (control) | 19 | 45 | 49 |
| NS-only purchasable (control) | 19 | 36 | 36 |
| Cloudflare free (negative control) | – | – | 90 |
| In the auction feed (positive control) | – | 1 | 58 |
| gd_listed=1 on 10-25 (ozam, qeas) | – | 2 | – |

Uplift estimates are weighted by stratum population. The 95% CI is a stratified normal interval with a finite-population correction. Where there were 0 hits, I used the rule of three.

## 1. Uplift (not-purchasable pool)

| Length | Pool | Sampled | API hits | Weighted rate (95% CI) | Extrapolated names | Exact count from free feed (full pool) |
|---|---|---|---|---|---|---|
| 3L | 14,501 | 200 | 0 | 0% (≤1.5%) | 0 (≤218) | 0 |
| 4L | 134,338 | 800 | 0 | 0% (≤0.375%) | 0 (≤504) | 12 (0.009%) |
| 5L | 762,752 | 1,000 | 5 | 0.176% (0–0.367%) | ~1,340 (0–2,800) | 1,102 (0.144%) |

- The 5L hits break down by stratum as follows:
  - godaddy_dns: 3/250 (deywi, uppiv, swuft)
  - expired_pending_delete: 2/100 (gepri, pptee)
  - other: 0/550
  - lp_error: 0/100
- The API estimate (1,340, CI 0–2,800) agrees with the exact full-pool feed count (1,102).
- Other categories in the feed (5L): ns_only 59, other_unregistered 86.

## 2. Prices

- Every hit has a price: `priceCurrent` was present for 63 of 63, in micro-USD.
- 18 hits also have a buy-it-now price.
- Range: $1 to $585. Median $1, mean $23.8.
- Price bands:
  - 42 at ≤$5
  - 18 at $6–50
  - 2 at $51–500
  - 1 above $500 (ozam.com, $585, 30 bids)
- These are current auction bids, not asking prices. They change hourly, and the auction ends within about 1–10 days.

## 3. Reliability

- **Control agreement:**
  - Afternic sale pages: 0/122 hits.
  - Other marketplaces: 0/113.
  - NS-only: 0/91.
  - Free names: 0/90.
  - Auction-feed positive control: 56/59.
  - The 3 misses (cmhpg, gfdbk, yuxra) were $5 closeouts. Their auction pages show they **ended at 18:06–19:57 UTC, before we queried**, so all 3 answers were correct.
  - ozam and qeas (hits on 10-25) are still in expiry auctions and hit again.
  - On its own question, auction listings, the API was 100% consistent. It has zero coverage of Afternic BIN/MO.
- **Repeatability:** I re-queried 100 names about 6–15 minutes later. 100/100 agreed, including 1 hit that repeated.
- **Errors (main pass):**
  - gd1: 34 calls, 25 ok, 9 HTML 429s (26%).
  - gd2: 39 calls, 25 ok, 13 HTML 429s and 1 × 503 "upstream connect error" (36%).
  - There were 0 timeouts, 0 JSON 429s and 0 auth errors.
  - Every failure succeeded on retry, so no names were lost.
- **Throttling is an edge/WAF limit, not the documented API limit.**
  - The 429 is an HTML page that arrives while `RateLimit-Remaining` still shows 52–59/60.
  - The pattern: bursts of about 3–12 calls at an 8-second pace, then HTML 429s for about 1–4 minutes.
  - The 10-25 run showed the same: 557 ok and 59 HTML 429s.
- **Latency:** median 0.9 s per 50-name call.

## 4. Spot-check (15 pages, fetched 2026-10-28 ~00:40 UTC+4)

All 15 pages matched what the API returned:

| Name | Why checked | API said | Page shows |
|---|---|---|---|
| deywi.com | 5L not purchasable, godaddy_dns | AVAILABLE, $1, ends 11-02 16:42Z | Expired auction, $1, ends 2.11 16:42 UTC ✓ |
| uppiv.com | 5L not purchasable, godaddy_dns | AVAILABLE, $1, ends 10-30 16:55Z | Expired auction, ends 10/30 4:55 PM UTC ✓ |
| swuft.com | 5L not purchasable, godaddy_dns | AVAILABLE, $50 BIN, ends 10-28 18:35Z | Expired closeout, $50, ends 10/28 6:35 PM UTC ✓ |
| gepri.com | 5L not purchasable, pending delete | AVAILABLE, $25, ends 10-28 17:44Z | Expired auction, $25, ends 10/28 5:44 PM UTC ✓ |
| pptee.com | 5L not purchasable, pending delete | AVAILABLE, $30 BIN, ends 10-28 18:32Z | Expired closeout, $30, ends 10/28 6:32 PM UTC ✓ |
| ozam.com | 4L, hit on 10-25 | AVAILABLE, $585 | Expired auction, $585, ends 11-02 20:40 UTC ✓ |
| qeas.com | 4L, hit on 10-25 | AVAILABLE, $95 | Expired auction, $95, ends 11/1 8:14 PM UTC ✓ |
| outdf.com | Feed control | AVAILABLE, $1, ends 11-04 19:41Z | Expired auction, $1, ends 4.11 19:41 UTC ✓ |
| nowpk.com | Feed control | AVAILABLE, $1, ends 10-30 17:10Z | Expired auction, $1 ✓ |
| lexrm.com | Feed control | AVAILABLE, ends 11-04 19:28Z | Expired auction, ends 11/4 7:28 PM UTC ✓ |
| cmhpg.com | Feed control miss | UNAVAILABLE | Ended 10-27 19:26 UTC ✓ |
| gfdbk.com | Feed control miss | UNAVAILABLE | Ended 10-27 19:57 UTC ✓ |
| yuxra.com | Feed control miss | UNAVAILABLE | Ended 10-27 18:06 UTC ✓ |
| biuv.com | Afternic control | UNAVAILABLE | Afternic: "is available for sale" (API blind spot) |
| dqku.com | Afternic control | UNAVAILABLE | Afternic: "is available for sale" (API blind spot) |

## 5. Full-run time and cost

There are no API fees; the only cost is server time.

| Length | Names | Observed (2 keys, ~200 names/min incl. WAF backoff) | Theoretical (documented 600 calls/~23 min/key, no WAF) |
|---|---|---|---|
| 3L | 14,501 | ~1.2 h | ~6 min |
| 4L | 134,338 | ~11 h | ~52 min |
| 5L | 762,752 | ~64 h (~2.7 days) | ~4.9 h |
| All | 911,591 | ~76 h | ~5.8 h |

- The answers also go stale quickly, because auctions end within about 10 days. A full run would be out of date before it finished.
- **The free feed alternative:**
  - Download `all_expiring_auctions.json.zip`, `closeout_listings.json.zip` and `all_listings_ending_today.json.zip` (about 145 MB, 200 OK, no key).
  - Then join on name. That takes minutes for the whole pool and can be refreshed daily.
  - `all_listings.json.zip` returned 403.

## Recommendation

1. Keep the GoDaddy API stage off.
2. Optionally, add a daily step that ingests the auction feeds and flags names as `gd_auction=1` with the bid/BIN price and end time. Keep it as a separate, expiring flag; it shouldn't count toward "purchasable". It would surface about 1.1k 5L and about 12 4L names on any given day.
3. Afternic BIN/MO detection still depends on the sale-page and NS checks, which already work: Afternic pages and the afternic NS class.

## Double-check (K's rule)

I computed the headline numbers twice, independently:
- `gd_analyze.py`: Python loops over the joined dicts.
- `gd_analyze_sql.py`: pure SQL over the attached DBs.

Both give 3L 0/200, 4L 0/800, 5L 5/1,000 = 0.176% (CI 0–0.367%), est. 1,340. Group hit counts match (feed 56/59, all other controls 0), repeat agreement is 100/100 in both, and the call/error counts match (53 ok, 22 HTML 429s, 1 × 503). Outputs are in `analysis_method1_python.txt` and `analysis_method2_sql.txt`.

## Files (`data\forsale\godaddy-sample-2026-10-27\`)

- `gd_sample.db`: the sample, population strata and the full-pool feed cross-match.
- `gd_results_A.db` / `gd_results_B.db`: every call (HTTP status, error kind, rate-limit headers, ms) and every result (raw JSON), main and repeat passes.
- `gd_sample_results.csv`: one row per sampled name with API status, listing type, prices, end time and repeat status.
- `feed_crossmatch.csv`: all 1,259 pool names currently in GoDaddy's auction feeds.
- `auctions_feed.db`: the parsed 3–5-letter .com feed rows (3,175 names).
- Scripts: `gd_sample_build.py`, `gd_sample_query.py`, `gd_analyze.py`, `gd_analyze_sql.py`.
- Logs: `run_*.log`. No secrets are logged; the key is read from `.env` and never printed.