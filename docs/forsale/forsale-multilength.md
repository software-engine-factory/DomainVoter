# For-sale funnel: final candidate sets for 3, 4 and 5 letters

Status: **run complete (2026-10-27).** Scope written 2026-10-26, results added 2026-10-27 (UTC+4). This page holds the final numbers; results are in section 4.
`forsale-3letter-spec.md` and `forsale-5letter-spec.md` keep the earlier sizing work and link here.
How to run it: `forsale-multilength-run-plan.md`. Generator: `tools/forsale/build_candidates.py`.

## 1. The rules in plain words

Every possible `.com` name of the length (a–z only) is checked once and gets the DomainVoter 4-set labels:

- **set_1, Latin-sounding.** The name can be cut into English-style syllables: a vowel, with an optional
  single consonant or a common pair in front (bl, br, st, sh, th…) and an optional consonant or common pair
  behind (nd, nt, st, rk…).
- **set_3, Persian-sounding.** The name can be cut into Persian-style syllables (consonants like kh, gh, zh, sh;
  vowels a, aa, e, i, o, u, oo; endings like st, nd, rd, rz, kht). No w, no x, no c except in ch, no triple letters.
  Names can be in set_1 and set_3 at the same time; they are counted once in the distinct total.
- **set_2** is retired (it was fully inside set_3). The column stays, always 0.
- **set_4, one vowel.** Not in set_1 or set_3, exactly one of a/e/i/o/u (y is a consonant here). At 5 letters
  this set is cut down by the **loose sound filter** (K, 2026-10-26). A name is kept if it passes one of 3 parts:
  - **main:** letters before the vowel form a start English or a nearby language uses (bl, str, kv, ts, zh, pf, shn…,
    or any consonant followed by l/r/w, or s + one of those), and the letters after it form a usable ending
    (nd, rst, nks, tz, mph…, or l/r/n/m + consonant, or consonant + s, plus an extra s/t).
  - **vowel_edge:** the vowel is the first or last letter. Vowel first: the 4 letters after it split into two usable
    endings (angst = ng + st) or ending + start + y (angry = ng + r + y). Vowel last: the 4 letters before it are a
    listed start (schr, schw, shtr, tsch…), or s + a 3-letter start.
  - **y_vowel:** taken from the zero-vowel bucket. No a/e/i/o/u, exactly one y, and y acts as the vowel with a
    usable start and ending (crypt, tryst, lynch, glyph, nymph, myrrh).
  Hard pairs are always rejected (qx, zx, jq…, q not followed by u, a doubled first letter, endings -kk/-xx/-jj…).
  Harsh starts and ugly-but-legal names are kept on purpose. There is no ranking.
- **set_5, multi-vowel.** Not in set_1 or set_3, two or more of a/e/i/o/u. Not filtered.
- **zero-vowel** names (no a/e/i/o/u) are excluded, except the y_vowel names above.

At 3 letters every name is checked anyway (all are registered and the run is ~10 minutes), so the flags and the
filter part are **labels only**. At 4 letters the run already done used set_4 unfiltered.

## 2. Final numbers

| | 3 letters | 4 letters | 5 letters |
|---|---:|---:|---:|
| All possible names (26^n) | 17,576 | 456,976 | 11,881,376 |
| set_1 Latin | 3,245 | 49,015 | 904,375 |
| set_3 Persian | 2,192 | 27,333 | 514,039 |
| in both set_1 and set_3 | 1,722 | 21,984 | 354,558 |
| **set_1 or set_3 (distinct)** | **3,715** | **54,364** | **1,063,856** |
| set_4 one vowel, before filter | 4,435 | 180,215 | 4,861,510 |
| set_4 kept: main | 465 (label) | n/a (unfiltered) | 68,400 |
| set_4 kept: vowel_edge | 0 (needs 5 letters) | n/a | 91,670 |
| set_4 kept: y_vowel | 395 (label) | n/a | 29,847 |
| **set_4 in the run** | **4,435 one-vowel + 395 y = 4,830 labelled** | **180,215** | **189,917** |
| set_5 multi-vowel | 165 | 27,916 | 1,871,909 |
| zero-vowel (excluded) | 9,261 (all still checked) | 194,481 | 4,084,101 (29,847 kept as y_vowel) |
| **Names in the run** | **17,576 (all)** | **262,495** = 258,345 done + 4,150 gap | **3,125,682** |

4 letters, set_1 or set_3 distinct = 49,015 + 27,333 − 21,984 = **54,364**.
Checks: 3L 3,715 + 4,435 + 165 + 9,261 = 17,576. 4L 54,364 + 180,215 + 27,916 + 194,481 = 456,976.
5L 1,063,856 + 189,917 + 1,871,909 = 3,125,682.

### The 4-letter gap (4,150 names)
The 4L run missed 4,150 one-vowel names shaped consonant-consonant-vowel-c/w (e.g. bbac, zzuw): the old set_4
list never generated them. They are set_4 (one vowel) and go into the existing `forsale.db`
(see the run plan). List: `data/forsale/candidates/candidates_4L_gap.csv`.

## 3. Datasets (built 2026-10-26, `tools/forsale/build_candidates.py`)

| File (in `data/forsale/candidates/`) | Rows | sha256 (CSV) |
|---|---:|---|
| `candidates_3L.csv` / `.db` | 17,576 | `6d7909e79a2e36bbe135f6008e7985870b97bda81800a7d10a28243be28c3efb` |
| `candidates_4L_gap.csv` / `.db` | 4,150 | `f8c93486353a099d230c8cf6f290c5857cf4d2607c1cf3f30aee5245904dcf39` |
| `candidates_5L.csv` / `.db` | 3,125,682 | `64561188830c62a958200f0502f0b40d250039cfc59f5af01aa62d4803a5359d` |

Each has a `.manifest.json` with the counts. Columns: `name,length,set_1,set_2,set_3,set_4,set_5,set4_part,shape,ord`.
The 5L counts were reproduced two ways (streaming the saved lists, and rebuilding all 26^5 strings from the
written rules), with identical counts and list fingerprints, and the CSV was built on two machines with the same hash.

## 4. Results (final, 2026-10-27, UTC+4)

All three lengths finished with nothing pending (cf/dns all done or skipped; the only open rows are LP fetch errors, which are not
re-queued by default, see `FS_REQUEUE_ERRORS`). 3L ran on server A (`~/forsale3/data/forsale3.db`); 5L was split by even/odd `ord`
across A and B (`~/forsale5/data/forsale5.db` on each) and merged at export time; 4L is A's `~/forsale/data/forsale.db`
(258,345 + 4,150 gap).

| | 3 letters | 4 letters | 5 letters (A + B) |
|---|---:|---:|---:|
| Checked | 17,576 | 262,495 | 3,125,682 (1,562,841 + 1,562,841) |
| **Purchasable** (sale page OR marketplace/parking/investor NS) | **3,035** | **127,497** | **410,243** |
| – evidence `sale_page` | 1,954 | 89,455 | 293,141 |
| – evidence `nameserver` | 1,081 | 38,042 | 117,102 |
| Purchasable with a price | 208 (USD) | 4,329 (4,326 USD, 1 EUR, 2 GBP) | 12,175 (12,141 USD, 25 EUR, 9 GBP) |
| **Free** (Cloudflare: registrable now) | **0** | **0** | **1,922,532** |
| Purchasable ∩ free | 0 | 0 | 0 |
| LP fetch errors (left as is) | 625 | 11,605 | 47,640 (20,143 A + 27,497 B) |

Free 5L price: every registrable row came back from the Cloudflare Registrar API as tier `standard`, USD 10.46 registration
and 10.46 renewal (`cf_reg_cost`/`cf_renew_cost`), so `reg_price_usd = 10.46`, `reg_registrar = 'cloudflare'`.
No free name has nameservers or a sale page.

### Exports (`data/forsale/`, also on A in `~/forsale/data/`)

Built by `tools/forsale/final_export.py` (pass 1) and recounted by `tools/forsale/verify_export.py` (pass 2, independent SQL);
both passes agree exactly, with 0 names outside the candidate sets, 0 candidates missing, 0 set-flag mismatches, 0 overlap
between purchasable and free, CSV rows = DB rows = manifest rows, and sha256 matching the manifests.

| File | Rows | sha256 (db) |
|---|---:|---|
| `app_export_3L-2026-10-26.{db,csv,manifest.json}` | 3,035 | `5741920295567076773c375793f703a05dc4aa035738e335f3ab3eae649e8538` |
| `registrable_3L-2026-10-26.*` | 0 | `f20adc736c344f6dc9b69cb7f0aac7aefaae855ba7b78e891358cd39f42e864b` |
| `app_export_5L-2026-10-26.*` | 410,243 | `5580f44de025e5fb76aab14c749eb3f69500bb1f93a62e68cfe2a5e002830876` |
| `registrable_5L-2026-10-26.*` | 1,922,532 | `6a00414561bd17eb4efa8ed0045f2193d0b328413b79ce01e70a0c9a36f799ed` |

Purchasable table `app_names`: the `app_export_purchasable` columns + `price_usd, length, shape, set4_part, import_tag, best_currency`.
Registrable table `free_names`: `name` (no .com), `length, set_1..set_5` (set_2 = 0), `shape, set4_part, cf_free=1, cf_checked_at`
(ISO, +04:00), `reg_price_usd, reg_registrar, import_tag`. Rates for `price_usd`: USD 1.0, EUR 1.1188, GBP 1.3348
(ECB 2026-10-26; see `tools/forsale/README.md`). The 4L files already in the app used 1.16/1.34.

### Backups (`data/forsale/backup-2026-10-27/`, `SHA256SUMS`)

Online `sqlite .backup` (source opened read-only) of the final stage DBs, `integrity_check` ok, gzip-tested, copied to the PC and
cross-copied A↔B: `A-forsale3-final-20261027.db` (17,576), `A-forsale4-final-20261027.db` (262,495),
`A-forsale5-final-20261027.db` and `B-forsale5-final-20261027.db` (1,562,841 each), plus `forsale_unified_3-4-5L.db`
(all 3,405,753 names in one table, built by `build_unified.py`; backup only, not tracked in git).

### Unified DB (`forsale_unified_3-4-5L.db`, table `names` + `meta`)

3,405,753 rows (3L 17,576 / 4L 262,495 = 258,345 original + 4,150 gap / 5L 3,125,682), one per name, `integrity_check` ok,
sha256 `cf525326ec1b20cc55c1c9d4e9e98c59112dcacf6413954a4be92fa1cbb9a286` (1,481,846,784 bytes). `reconcile_unified.py`:
purchasable and free sets match the per-length exports name for name (3L 3,035/0, 5L 410,243/1,922,532, 4L 127,497 =
prod `app_export_purchasable_usd` 125,584 + `app_export_4L-gap-2026-10-26` 1,913), and a recount from the raw stage backups
gives the same numbers; purchasable ∩ free = 0.
`shape` comes from the candidates files, which only mark y as Y where it is the vowel (1,556 3L, 410 4L-gap and 381,260 5L
names with y differ from the plain rule); `shape_norm` applies a/e/i/o/u=V, y=Y, else C to every row for cross-length use.
