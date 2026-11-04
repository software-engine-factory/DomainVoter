/**
 * Pool sets shown in the app. set_2 (Persian-sounding) is retired: it is a strict subset of set_3,
 * so it is hidden everywhere and any legacy reference to it (URLs, saved round/batch filters) means set 3.
 * The pool.set_2 column is kept; the importer still reads it.
 * Sets 6-8 (v19) are the name-screening verdicts for 5-letter names: 6 passed, 7 rejected, 8 offensive word.
 * They are mutually exclusive and 0 for every other name.
 * Sets 9-10 (v21) split short names by digits, set by trigger from the name: 9 letters + digits (the label has a
 * digit, any length), 10 letters only (label of 3 characters or fewer, no digit). Like the screening sets they
 * overlap 1-5 freely; 9 and 10 never overlap each other.
 */
export const ACTIVE_SETS = [1, 3, 4, 5, 6, 7, 8, 9, 10] as const;
/** The name-screening sets: a separate dimension from the phonetic sets 1-5, so they overlap those freely. */
export const SCREENING_SETS: readonly number[] = [6, 7, 8];
/** The short-name sets (v21): letters + digits, letters only. */
export const SHORT_SETS: readonly number[] = [9, 10];
/** Which family a set belongs to: 0 phonetic (1-5), 1 screening (6-8), 2 short names (9-10). Families cut across each other. */
export function setFamily(n: number) {
  return SHORT_SETS.includes(n) ? 2 : SCREENING_SETS.includes(n) ? 1 : 0;
}
export const RETIRED_SET_ALIAS: Record<number, number> = { 2: 3 };

/** Map legacy ids (2 → 3), drop unknown ones, dedupe and sort. */
export function normalizeSetIds(values: unknown[]): number[] {
  const out = new Set<number>();
  for (const v of values) {
    let n = Number(v);
    if (!Number.isInteger(n)) continue;
    n = RETIRED_SET_ALIAS[n] ?? n;
    if ((ACTIVE_SETS as readonly number[]).includes(n)) out.add(n);
  }
  return [...out].sort((a, b) => a - b);
}

/** SQL for the comma list of active sets a row belongs to (e.g. "1,3"), as `sets`-style text. */
export function setListSql(alias: string) {
  return `rtrim(${ACTIVE_SETS.map((n) => `(CASE WHEN ${alias}.set_${n} = 1 THEN '${n},' ELSE '' END)`).join(" || ")}, ',')`;
}

/** SQL select list `SUM(alias.set_N) AS sN` for every active set. */
export function setSumsSql(alias?: string) {
  const a = alias ? `${alias}.` : "";
  return ACTIVE_SETS.map((n) => `SUM(${a}set_${n}) AS s${n}`).join(", ");
}
