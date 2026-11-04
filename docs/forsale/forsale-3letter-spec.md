# For-sale funnel, 3-letter .com: spec and sizing

> **Update 2026-10-26:** final scope approved (loose sound filter on 5L set_4, y-as-vowel and vowel-edge names included; 3L checks all 17,576). Final per-set numbers for 3, 4 and 5 letters: [forsale-multilength.md](forsale-multilength.md). Run plan: [forsale-multilength-run-plan.md](forsale-multilength-run-plan.md). Figures below are the earlier sizing.


Status: **proposal, nothing started.** Written 2026-10-26 (UTC+4). Same funnel as `forsale-5letter-spec.md` (DNS first, CF only on non-delegated names, LP on marketplace/parking-class names).

## Counts per rule set (all 26^3 = 17,576 enumerated, `count_sets.py --length 3`)

| Set (3L) | Size | Exclusive |
|---|---:|---:|
| set_1_loose | 3,245 | 1,523 |
| set_2_persian | 2,192 | 0 (identical to set 3 at 3 letters); 470 not in set 1 |
| set_3 (set 2 + rq/rf/kht) | 2,192 | 0 (the new endings can't fit in 3 letters) |
| **Union 1–3** | **3,715** | 1,722 in both set 1 and set 3 |
| set_4 (1 vowel, leftover) | 4,435 | shapes VCC 2,075 · CCV 2,075 · CVC 285 |
| set_5 (2+ vowels, leftover) | 165 | shape VVC 165 |
| 0-vowel | 9,261 | |
| **Total** | **17,576 = 26^3** ✓ | |

Lists in `data/name-lists/`: `set-*/<set>_3-letters_one-per-line.txt`, `all-sets_3-letters_…`, `set-4_recovered_3-letters_…`, `set-5_multivowel_3-letters_…`, `zero-vowel_3-letters_…`.

## Registration check (live, 2026-10-26, from A)
500 random 3-letter names, NS query at a.gtld-servers.net: **500/500 delegated (NOERROR), 0 NXDOMAIN.** As expected, the 3-letter .com space is fully registered, so 3L is a pure "purchasable" hunt; nothing is registrable.

## Recommended scope and runtime
Run **all 17,576** (sets don't save meaningful time at this size).

| Stage | Load | Time on A+B |
|---|---:|---:|
| DNS (all) | 17,576 | ~1 min |
| CF (only NXDOMAIN/no-NS) | ~0–50 | <1 min |
| LP (LP-class, ~57% as in 4L) | ~10k | ~6 min |
| **Wall** | | **~10–15 min** |

Expect prices far higher than 4L and a sale-page share driven by Afternic/Sedo/premium brokers. Goes into its own DB (`forsale3.db`, `FS_LEN=3`), same schema v2 as 5L.

## 4-set semantics (DomainVoter live, added 2026-10-26, UTC+4)

Same flags as prod: `set_1, set_3, set_4, set_5` (`set_2` = 0; at 3 letters set_2 and set_3 are identical anyway). Counted twice (pass A `count_sets.py --length 3` + `data/name-lists` files; pass B independent recogniser over all 26^3); name-by-name diff: **0 differences**.

| 3L | Names |
|---|---:|
| set_1 / set_3 | 3,245 / 2,192 |
| set_1 and set_3 | 1,722 |
| set_1 only / set_3 only | 1,523 / 470 |
| set_4 / set_5 | 4,435 / 165 |
| 0-vowel (excluded) | 9,261 |
| Distinct sets 1+3+4+5 | 8,315 (+ 0-vowel = 17,576 = 26^3 ✓) |

DNS-first runtime: ~100% registered, so CF load ≈ 0. Four sets: DNS < 1 min, LP (~57%, ~4.7k) ≈ 3 min. Everything incl. 0-vowel: ≈ 1 min DNS + ≈ 6 min LP.
