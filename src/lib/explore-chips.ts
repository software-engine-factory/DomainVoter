import { withParams } from "@/lib/format";
import type { ActivityQuery } from "@/lib/insights";
import { exploreToParams } from "@/lib/explore-params";
import { browseToParams, NONE, type BrowseQuery } from "@/lib/pool-browse";
import { SET_LABELS } from "@/lib/pool";
import { t } from "@/lib/copy/fa";

/** One active filter as a removable chip: `href` is the current view with just this filter dropped (back on page 1). */
export type FilterChip = { key: string; label: string; href: string };

const fa = (n: number) => n.toLocaleString("fa-IR");
type Params = Record<string, string | number | undefined>;

export function sourceLabel(value: string | null) {
  return value == null || value === NONE ? t.browse.noPrice : value === "unknown" ? t.browse.unknownSource : value;
}

/** Active Names-tab filters (sort and paging are not filters). */
export function browseChips(q: BrowseQuery, rounds: Array<{ id: number; title: string }>, path = "/admin/explore"): FilterChip[] {
  const base: Params = browseToParams(q);
  const chips: FilterChip[] = [];
  const add = (key: string, label: string, drop: Params) =>
    chips.push({ key, label, href: withParams(path, { ...base, ...drop, cursor: undefined, direction: undefined, page: undefined }) });
  const pair = (value: string, map: Array<readonly [string, string]>) => map.find(([v]) => v === value)?.[1] ?? value;

  if (q.q) add("q", `${t.browse.search}: ${q.q}`, { q: undefined });
  if (q.pat) add("pat", `${t.browse.letters}: ${q.pat}${q.exact ? ` (${t.browse.exact})` : ""}`, { pat: undefined, exact: undefined });
  if (q.lmin != null || q.lmax != null) {
    const text = q.lmin != null && q.lmin === q.lmax ? t.len.letters(q.lmin) : `${q.lmin != null ? fa(q.lmin) : ""}–${q.lmax != null ? fa(q.lmax) : ""}`;
    add("len", `${t.len.picker}: ${text}`, { lmin: undefined, lmax: undefined });
  }
  if (q.av) add("av", `${t.avail.label}: ${q.av === "sale" ? t.avail.sale : t.avail.free}`, { av: undefined });
  if (q.hp) add("hp", `${t.browse.hasPrice}: ${q.hp === "yes" ? t.browse.yes : t.browse.no}`, { hp: undefined });
  if (q.min != null || q.max != null) {
    add("usd", `${t.browse.usdRange}: ${q.min != null ? fa(q.min) : ""}–${q.max != null ? fa(q.max) : ""}`, { min: undefined, max: undefined });
  }
  for (const s of q.src) {
    const rest = q.src.filter((v) => v !== s);
    add(`src:${s}`, `${t.browse.source}: ${sourceLabel(s)}`, { src: rest.length ? rest.join(",") : undefined });
  }
  for (const n of q.sets) {
    const rest = q.sets.filter((v) => v !== n);
    add(`sets:${n}`, `${t.browse.sets}: ${SET_LABELS[n] ?? n}`, { sets: rest.length ? rest.join(",") : undefined, sm: rest.length > 1 ? base.sm : undefined });
  }
  if (q.cur) add("cur", `${t.browse.currency}: ${pair(q.cur, [["usd", t.browse.curUsd], ["other", t.browse.curOther], ["none", t.browse.curNone]])}`, { cur: undefined });
  if (q.ev) add("ev", `${t.browse.evidence}: ${q.ev === "sale_page" ? t.browse.salePage : t.browse.nameserver}`, { ev: undefined });
  if (q.cls) add("cls", `${t.browse.nsClass}: ${q.cls === NONE ? t.browse.none : q.cls}`, { cls: undefined });
  if (q.prov) add("prov", `${t.browse.parking}: ${q.prov === NONE ? t.browse.none : q.prov}`, { prov: undefined });
  if (q.link) add("link", `${t.browse.link}: ${q.link === "yes" ? t.browse.yes : t.browse.no}`, { link: undefined });
  if (q.used) add("used", `${t.browse.used}: ${q.used === "never" ? t.browse.usedNever : t.browse.usedYes}`, { used: undefined });
  if (q.inr != null) {
    const round = rounds.find((r) => r.id === q.inr);
    add("inr", `${t.browse.inRound}: #${q.inr}${round ? ` ${round.title}` : ""}`, { inr: undefined });
  }
  if (q.eng) add("eng", `${t.browse.engagement}: ${pair(q.eng, [["seen", t.browse.seen], ["voted", t.browse.voted], ["bookmarked", t.browse.bookmarked]])}`, { eng: undefined });
  return chips;
}

/** Active Activity-tab filters. The view mode (`group`) is a display choice, not a filter, so it never shows as a chip. */
export function activityChips(
  q: ActivityQuery,
  users: Array<{ id: number; username: string }>,
  rounds: Array<{ id: number; title: string }>,
  path = "/admin/explore",
): FilterChip[] {
  const base: Params = exploreToParams(q);
  const chips: FilterChip[] = [];
  const add = (key: string, label: string, drop: Params) => chips.push({ key, label, href: withParams(path, { ...base, ...drop, page: undefined }) });
  if (q.q) add("q", `${t.explore.namePart}: ${q.q}`, { q: undefined });
  if (q.kind !== "all") add("kind", `${t.explore.event}: ${q.kind === "vote" ? t.explore.onlyVotes : t.explore.onlySeen}`, { kind: undefined });
  if (q.userId) add("user", `${t.explore.user}: ${users.find((u) => u.id === q.userId)?.username ?? `#${q.userId}`}`, { user: undefined });
  if (q.roundId) add("round", `${t.explore.round}: #${q.roundId} ${rounds.find((r) => r.id === q.roundId)?.title ?? ""}`.trim(), { round: undefined });
  if (q.set) add("set", `${t.explore.set}: ${SET_LABELS[q.set] ?? q.set}`, { set: undefined });
  if (q.provider) add("provider", `${t.explore.provider}: ${q.provider === "__none__" ? t.explore.noProvider : q.provider}`, { provider: undefined });
  if (q.evidence) add("evidence", `${t.explore.evidence}: ${q.evidence === "sale_page" ? t.explore.salePage : "NS"}`, { evidence: undefined });
  if (q.from) add("from", `${t.explore.from}: ${q.from}`, { from: undefined });
  if (q.to) add("to", `${t.explore.to}: ${q.to}`, { to: undefined });
  if (q.votedOnly) add("voted", t.explore.votedOnly, { voted: undefined });
  if (q.bookmarkedOnly) add("bookmarked", t.explore.bookmarkedOnly, { bookmarked: undefined });
  return chips;
}
