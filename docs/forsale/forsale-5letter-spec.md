# For-sale funnel, 5-letter .com: spec and sizing

> **Update 2026-10-26:** final scope approved (loose sound filter on 5L set_4, y-as-vowel and vowel-edge names included; 3L checks all 17,576). Final per-set numbers for 3, 4 and 5 letters: [forsale-multilength.md](forsale-multilength.md). Run plan: [forsale-multilength-run-plan.md](forsale-multilength-run-plan.md). Figures below are the earlier sizing.


Status: **proposal, nothing started.** Written 2026-10-25 (UTC+4). Builds on `forsale-pipeline.md`, `dns-forsale-check.md` and `tools/forsale/` (fspipe.py, ns_rules.json v2). Sizing scripts and the live sample are in `tools/forsale/archive/5letter/`.

## 1. TL;DR

| | 4-letter (done) | 5-letter, recommended (Tier 1) | 5-letter, 4L rules carried over (≥1 vowel) |
|---|---:|---:|---:|
| Candidates | 258,345 | **1,063,856** | 7,797,275 |
| Registered | 100% | ~61% (~652k) | ~28% (~2.18M) |
| **Registrable (free to buy at reg fee)** | 0 | **~412k (39%)** | ~5.6M (72%) |
| **Purchasable pool** | 125,584 (49%) | **~233k (95% CI 213k–252k), ~22%** | ~558k (469k–647k), ~7% |
| Wall time on A+B (DNS-first funnel) | ~18 h real | **~8 h** | ~3.3 days (CF-bound) |
| DB size (incl. request log) | 174 MB | ~0.7 GB | ~5.3 GB |

The big change vs 4-letter: **registrable becomes a real outcome.** About 4 in 10 names in the curated sets are not registered.

## 2. Scope
- `.com` only, a–z only, exactly 5 letters. No digits, no hyphens, no IDN.
- Same outcomes as 4L: registrable / purchasable (sale_page or nameserver evidence) / not purchasable. GoDaddy stays dropped.
- 4L data (`forsale.db`, schema v1 LOCKED) is not touched. 5L goes into its own DB, `~/forsale5/data/forsale5.db`.

## 3. Candidate sets (enumerated over all 26^5 = 11,881,376 strings)

The 4L run was "sets 1–3 plus every remaining name with at least one vowel" (set 4 = remaining 1-vowel names, set 5 = remaining 2–3-vowel names; 0-vowel names were excluded). Sets 1–3 at 5 letters already exist in `data/name-lists/` and were built with the same generator.

| Set (5L) | Rule | Count |
|---|---|---:|
| set_1_loose | English-leaning syllables (README rules) | 904,375 |
| set_2_persian | strict Persian syllables | 512,927 |
| set_3_persian_wider_endings | set 2 + rq/rf/kht | 514,039 |
| English ∩ Persian subset | easiest in both languages | 343,001 |
| **Union sets 1–3 (Tier 1)** | union | **1,063,856** |
| PRON (Tier 2 add-on) | no CCC run, no VVV run, no triple letter, ≥1 vowel, not in union | 2,044,664 |
| set_4-equivalent | exactly 1 vowel, not in union | 4,861,510 |
| set_5-equivalent | ≥2 vowels, not in union | 1,871,909 |
| 4L carry-over total (≥1 vowel) | union + set 4 + set 5 | 7,797,275 |
| no vowel (excluded, as in 4L) | | 4,084,101 |

### Counts per C/V shape (V = a e i o u; y counts as a consonant)

| Shape | Vowels | All strings | In union 1–3 | Set 1 | Set 2 | Set 3 | PRON filter |
|---|---:|---:|---:|---:|---:|---:|---:|
| CVCCV | 2 | 231,525 | 196,950 | 156,450 | 146,250 | 146,250 | 231,525 |
| CVCVC | 2 | 231,525 | 194,850 | 154,350 | 145,800 | 145,800 | 231,525 |
| VCCVC | 2 | 231,525 | 174,175 | 104,300 | 146,250 | 146,250 | 231,525 |
| VCVCV | 3 | 55,125 | 55,125 | 55,125 | 40,500 | 40,500 | 55,125 |
| CVVCV | 3 | 55,125 | 55,125 | 55,125 | 3,240 | 3,240 | 55,125 |
| CVCVV | 3 | 55,125 | 55,125 | 55,125 | 3,240 | 3,240 | 55,125 |
| VVCCV / VCCVV | 3 | 55,125 each | 38,150 each | 37,250 each | 3,250 each | 3,250 each | 55,125 each |
| VVCVC / VCVVC | 3 | 55,125 each | 37,650 each | 36,750 each | 3,240 each | 3,240 each | 55,125 each |
| CVVVC | 3 | 55,125 | 36,750 | 36,750 | 0 | 0 | 0 |
| VCCCV | 2 | 231,525 | 22,100 | 20,575 | 4,500 | 4,500 | 0 |
| VCVCC | 2 | 231,525 | 15,300 | 12,600 | 6,750 | 7,650 | 231,525 |
| CCVCV | 2 | 231,525 | 13,650 | 13,650 | 2,250 | 2,250 | 231,525 |
| CVVCC | 2 | 231,525 | 12,816 | 12,600 | 540 | 612 | 231,525 |
| CCVVC | 2 | 231,525 | 9,150 | 9,100 | 180 | 180 | 231,525 |
| CCVCC | 1 | 972,405 | 425 | 0 | 375 | 425 | 972,405 |
| CVCCC | 1 | 972,405 | 90 | 0 | 0 | 90 | 0 |
| 4+ vowel shapes (6) | 4–5 | 68,750 | 64,375 | 64,375 | 72 | 72 | 13,125 |
| Other shapes (CCVVV, VVVCC, CCC/CCCC runs) | 2–3 | 3,490,515 | 6,250 | 6,250 | 0 | 0 | 0 |
| CCCCC | 0 | 4,084,101 | 0 | 0 | 0 | 0 | 0 |
| **Total** | | **11,881,376** | **1,063,856** | **904,375** | **512,927** | **514,039** | **2,992,080** |

Three shapes (CVCCV, CVCVC, VCCVC) hold 53% of the union.

### Filter ladder (pick one)

| Option | Names | Est. registrable | Est. purchasable | Wall time A+B |
|---|---:|---:|---:|---:|
| A. English ∩ Persian only | 343,001 | ~125k | ~84k | ~3 h |
| **B. Union sets 1–3 (recommended)** | **1,063,856** | **~412k** | **~233k** | **~8 h** |
| C. B + PRON | 3,108,520 | ~1.92M | ~357k | ~1.2 d (CF-bound) |
| D. 4L carry-over (≥1 vowel) | 7,797,275 | ~5.6M | ~558k | ~3.3 d |
| E. All 26^5 | 11,881,376 | ~8.8M | ~642k | ~5.1 d |

Times assume DNS first and Cloudflare only on non-delegated names (§5). With Cloudflare first on everything, B takes ~19 h and D takes ~4.8 days.

## 4. Live sample (2026-10-25, from A)
9,500 random names in 6 disjoint strata. Method: NS query straight at a–m.gtld-servers.net at ≤40 qps (no errors, no timeouts). NXDOMAIN means the name is not in the .com zone. RDAP spot check: 1 of 60 NXDOMAIN names was registered with no nameservers (on hold), so NXDOMAIN ≈ 98% truly unregistered. "Purchasable" = marketplace + parking + investor NS class + 14.4% of registrar_default + 0.44% of other (the 4L sale-page hit rates for those classes).

| Stratum | Size | n | NXDOMAIN | Marketplace NS | Registrar default | Other NS | Est. purchasable |
|---|---:|---:|---:|---:|---:|---:|---:|
| Set 2/3 (Persian) | 514,039 | 2,000 | 36.5% | 19.2% | 18.1% | 23.7% | 24.4% → ~125k |
| Set 1 only | 549,817 | 2,000 | 42.1% | 14.7% | 17.4% | 23.5% | 19.6% → ~107k |
| PRON, not in sets | 2,044,664 | 2,000 | 75.1% | 4.1% | 7.6% | 12.4% | 6.1% → ~125k |
| 1 vowel, not PRON | 3,889,530 | 1,500 | 79.7% | 2.5% | 6.8% | 10.1% | 4.4% → ~169k |
| ≥2 vowels, not PRON | 799,225 | 1,500 | 82.4% | 2.3% | 6.9% | 7.7% | 3.9% → ~31k |
| No vowel | 4,084,101 | 500 | 79.0% | 1.0% | 7.0% | 13.0% | 2.1% → ~84k |

For comparison, 4L had 38.4% of names on marketplace NS and 0% NXDOMAIN.

## 5. Funnel (changes vs 4L)

```mermaid
flowchart LR
  G[generate 5L list + flags] --> D[DNS @ gTLD, all names]
  D -->|NXDOMAIN / no NS| C[Cloudflare domain-check]
  D -->|delegated, LP class| L[Landing page]
  D -->|delegated, other| X[not purchasable]
  C -->|registrable| R[(registrable bucket + price/tier)]
  C -->|not registrable| H[(registered, on hold)]
  L --> P[(purchasable: sale_page)]
  D -->|marketplace/parking/investor| P2[(purchasable: nameserver)]
```

| Stage | 4L | 5L change | Measured rate (4L logs) | Tier 1 load | Tier 1 time |
|---|---|---|---|---:|---:|
| dns | 2nd, all names | **1st**, all names. Store the rcode (NXDOMAIN vs NOERROR). Shard by `ord` parity. | 8,500 names/min/host (median, DNS v2, A) → ~1.0M/h on A+B | 1.06M | ~1–1.5 h |
| cf | 1st, all names | **2nd, only NXDOMAIN + no-NS** (~40%). Confirms registrable, gives tier (premium) and price. | 600 names/min/host (30 req/min × 20, keys cf1/cf2) → 72k/h on A+B | ~420k | ~5.8 h |
| lp | NS classes with lp=true | Same rules (ns_rules v2), runs in parallel with cf | 800 names/min/host → 96k/h | ~280k | ~2.9 h |
| gd | dropped | stays dropped | — | — | — |

Why DNS goes first now: in 4L every name was registered, so Cloudflare was a cheap yes/no filter. In 5L Cloudflare is the slowest stage by 14× and only matters for names that are not in the zone. Running it on delegated names wastes ~60% of its quota. **This reverses the 4L order and needs K's OK (§9).**

### Checking availability at scale

| Method | Speed | Limits |
|---|---|---|
| gTLD DNS (NXDOMAIN) | ~1M/h on A+B | ~2% false "free" (registered on hold, no NS). Not proof on its own. |
| Cloudflare Registrar domain-check | 600/min per account | q=30 req/60 s per account, 20 names/req. Only proof of "can buy now at cost". Also flags registry-premium names. |
| Verisign RDAP | about 1/s to be polite | Undocumented throttling. Use only for spot checks. |
| **ICANN CZDS .com zone file** | the whole zone in one download (~5 GB gz, daily) | Free, needs an application, approval takes days. Answers "delegated?" for all 11.9M names offline in minutes, replacing the DNS stage for options C–E. |

## 6. Schema (new DB `forsale5.db`, schema v2; v1 stays locked)
Same columns as v1 `names`, plus:

| Column | Type | Why |
|---|---|---|
| `len` | INT | 5 (lets a later merged store hold both lengths) |
| `shape` | TEXT | C/V pattern, e.g. CVCVC |
| `vowels` | INT | vowel count |
| `set_1_loose`…`set_3_…`, `set_en_fa`, `set_pron`, `set_onev`, `set_multiv` | INT 0/1 | 5L set flags (replace set_4/set_5) |
| `dns_rcode` | INT | 0 = delegated, 3 = NXDOMAIN |
| `dns_ns_class` | TEXT | stored at DNS time, not re-derived at export |
| `outcome` | TEXT | `registrable` / `registered_hold` / `purchasable` / `not_purchasable` |
| `evidence` | TEXT | `cf_available` / `sale_page` / `nameserver` |

`requests` logging: 4L wrote one row per name for DNS (118k rows on A). For 5L, write one row per DNS batch, otherwise the log dominates the DB at 7.8M names.

fspipe reuse: the same file with `FS_LEN=5`, a new stage order (`DNS_FIRST=1`, cf claims `WHERE dns_rcode=3 OR dns_has_ns=0`), and a new `migrate5.py` to load the list. Watchdog, compose and `./fs` stay the same, in a separate compose project `forsale5`.

## 7. Capacity plan

| | A (178.238.227.79) | B (158.220.126.171) |
|---|---|---|
| Role | final store, cf (key cf1), dns + lp on even `ord` | cf (key cf2), dns + lp on odd `ord` |
| Hardware seen | 6 vCPU, 11 GB RAM, 94 GB free disk | similar (check before start) |
| Tier 1 disk | ~0.7 GB DB + WAL + backups | ~0.4 GB |
| Option D disk | ~5.3 GB | ~2.7 GB |

## 8. Fail-safes
- **Resumable:** atomic claims, `in_flight` goes back to `pending` on start, and `error` is retried while attempts < 5 (as in 4L).
- **No redos:** a stage only claims names whose status is `pending`. 5L names never overlap 4L.
- **Watchdog:** `/etc/cron.d/fs5-watchdog` every 5 min with `"cf dns"`. The cf service idles on `queue_empty` instead of restart-looping. In 4L, A's cf was restarted every 15 min after it finished.
- **A↔B backups:** fix the peer key before a multi-day run (options C–E). For Tier 1, an 8 h run with `sqlite .backup` to the PC at start, middle and end is enough.
- **Merge:** the same `merge-from` flow, then `integrity_check` and row-count checks.
- **Rate safety:** CF honours the `Ratelimit` header. DNS uses adaptive QPS of 150–600 against gTLD only (no public resolvers).

## 9. Outputs
- `app_export_5l.{csv,db}`: purchasable pool with `evidence` = sale_page / nameserver, plus `len` and `shape`.
- `registrable_5l.csv`: name, CF price, tier, flagged premium. This is a new buy list that 4L didn't have.
- Executive report like the 4L one (`docs/reports/`), with funnel, shapes, marketplaces, prices and the registrable headline.
- DomainVoter: same name-only UI rule. Deciding whether 5L and registrable names go into the pool is up to K.

## 10. Risks
| Risk | Mitigation |
|---|---|
| CF quota is the bottleneck for large options | DNS-first; CZDS zone file; a third CF account would add 36k/h (needs K) |
| Registrable names turn out to be registry premium | store `cf_tier`, list premium separately |
| NXDOMAIN ≠ free (~2% on hold) | CF confirms each one |
| Estimates come from a 9.5k sample | ±8–10% on Tier 1; the real run replaces them |
| Names get registered between the check and a purchase | re-check before buying |
| 4L list gap found while sizing: 4,150 CCV+c/w names (e.g. bbac, bcaw) were never checked | add them as a 4L top-up (~5 min DNS) |

## 11. Open decisions for K
1. **Scope:** Tier 1 union sets 1–3 (1.06M, ~8 h), or larger (C 3.1M / D 7.8M)?
2. **Order:** OK to run DNS first and Cloudflare only on non-delegated names, reversing the 4L order?
3. **Registrable bucket:** keep it as a separate buy list, or also add it to DomainVoter?
4. **CZDS:** apply for the .com zone file now? It's needed only for options C–E.
5. **A↔B backup key:** fix it now? It's needed only for multi-day runs.
6. **4L top-up:** run the 4,150 missed CCVC names?

## 12. Exact counts per rule set (added 2026-10-26, UTC+4)

Generated by `D:\K Studio\lab\name-inventory-calc\count_sets.py --length 5` (enumerates all 26^5; set 1 = make_lists.py, sets 2/3 = make_lists_lang.py with grammar_fa / grammar_fa_wide). Sets 1–3 are byte-identical to the existing files in `data/name-lists/`. The same script at `--length 4` reproduces the 4L run (54,364 / set 4 180,215 = the 176,065 used + the 4,150 CCVC gap / set 5 27,916).

| Set (5L) | Size | Exclusive (in no other of sets 1–3) |
|---|---:|---:|
| set_1_loose | 904,375 | 549,817 |
| set_2_persian | 512,927 | 0 (fully inside set 3); 158,369 not in set 1 |
| set_3 (set 2 + rq/rf/kht) | 514,039 | 1,112 (the new endings, not in sets 1/2) |
| **Union 1–3** | **1,063,856** | 354,558 in both set 1 and set 3 |
| set_4 (1 vowel, leftover) | 4,861,510 | — |
| set_5 (2+ vowels, leftover) | 1,871,909 | — |
| 0-vowel | 4,084,101 | — |
| **Total** | **11,881,376 = 26^5** ✓ | |

Set 4 shapes: VCCCC 972,405 · CCCVC 972,405 · CCCCV 972,405 · CVCCC 972,315 · CCVCC 971,980.
Set 5 shapes: VVCCC 231,525 · CCCVV 231,525 · CCVVC 222,375 · CVVCC 218,709 · CCVCV 217,875 · VCVCC 216,225 · VCCCV 209,425 · VCCVC 57,350 · VVVCC 52,125 · CCVVV 51,875 · CVCVC 36,675 · CVCCV 34,575 · CVVVC 18,375 · VVCVC 17,475 · VCVVC 17,475 · VVCCV 16,975 · VCCVV 16,975 · VVVVC 4,375.

Lists: `data/name-lists/set-4_recovered_5-letters_one-per-line.txt`, `set-5_multivowel_5-letters_one-per-line.txt`, `zero-vowel_5-letters_one-per-line.txt`.

### Runtime per block, DNS-first on A+B (DNS 17,000/min, CF 1,200/min, LP 1,600/min combined)

| Block | Names | Not in zone (CF load) | LP load | DNS | CF | LP | Wall (≈ CF-bound) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Union 1–3 (Tier 1) | 1,063,856 | ~39% ≈ 415k | ~280k | 1.0 h | 5.8 h | 2.9 h | **~7–8 h** |
| set_5 | 1,871,909 | ~82% ≈ 1.54M | ~170k | 1.8 h | 21 h | 1.8 h | ~22 h |
| set_4 | 4,861,510 | ~80% ≈ 3.87M | ~450k | 4.8 h | 54 h | 4.7 h | ~2.3 d |
| 0-vowel | 4,084,101 | ~79% ≈ 3.23M | ~330k | 4.0 h | 45 h | 3.4 h | ~1.9 d |
| All 26^5 | 11,881,376 | ~8.8M | — | 11.6 h | 122 h | — | ~5.1 d |

Not-in-zone shares are the §4 live-sample NXDOMAIN rates. CZDS zone file would replace the DNS stage; a third CF account cuts CF time by a third.

## 13. 4-set semantics (DomainVoter live, added 2026-10-26, UTC+4)

DomainVoter prod stores per-name 0/1 flags `set_1, set_3, set_4, set_5` (`set_2` retired: it sits fully inside set_3, always 0 now). Only set_1 and set_3 overlap; set_4 = 1-vowel and set_5 = 2+-vowel names in neither; 0-vowel names (a e i o u; y is a consonant) are excluded. Counted twice: pass A = `count_sets.py` + the files in `data/name-lists/`; pass B = an independent regex recogniser written from the README rules over all 26^5 strings. Name-by-name diff A vs B: **0 differences** in every set.

| 5L | Names |
|---|---:|
| set_1 (Latin-sounding) | 904,375 |
| set_3 (Persian-sounding) | 514,039 |
| set_1 and set_3 | 354,558 |
| set_1 only / set_3 only | 549,817 / 159,481 |
| set_4 / set_5 | 4,861,510 / 1,871,909 |
| 0-vowel (excluded) | 4,084,101 |
| Distinct sets 1+3+4+5 | 7,797,275 (+ 0-vowel = 11,881,376 = 26^5 ✓) |

DNS-first runtime on A+B (DNS 17k/min, CF 1.2k/min on DNS-unregistered only, LP 1.6k/min): sets 1/3 ≈ 1.0 h DNS + 5.8 h CF (~415k) ≈ **7 h**; set_5 ≈ 1.8 h + 20.8 h (~1.50M) ≈ **23 h**; set_4 ≈ 4.8 h + 54 h (~3.89M) ≈ **2.5 d**; all four sets ≈ 7.6 h + 81 h ≈ **3.7 d**. LP (~0.9M total) runs in parallel with CF and is never the bottleneck.

Import: emit `set_1, set_2=0, set_3, set_4, set_5` plus `price_usd` (see below). Export note: `export_app.py` carries `lp_currency` but `best_price` has no currency of its own (it is always copied from `lp_price`, `best_source = lp`), so the importer must take the currency from `lp_currency` and convert EUR/GBP to USD; do not assume `best_price` is USD.
