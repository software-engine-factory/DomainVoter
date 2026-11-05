"use client";

import { useState } from "react";
import { useExploreNav } from "@/components/admin/explore-nav";
import { withParams } from "@/lib/format";
import { clampPage, groupDigits, parseGrouped } from "@/lib/vote-view";
import { t } from "@/lib/copy/fa";

// Same pager as the voter page (src/app/vote/[roundId]/pager.tsx), driven by the URL instead of client state.
// Explicit geometry (not glyphs, which the bidi algorithm mirrors in RTL): "previous" on the right, "next" on the left.
function Chevron({ dir }: { dir: "left" | "right" }) {
  return (
    <svg viewBox="0 0 16 16" className="size-4" aria-hidden>
      <path d={dir === "left" ? "M10 3.5 5.5 8l4.5 4.5" : "M6 3.5 10.5 8 6 12.5"} fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/**
 * Prev / "page [n] of N · go" / next. `pages` is null while the total is still being counted (or unknown);
 * then only the current page number shows. prevHref/nextHref are given by the caller so cursor paging keeps working.
 */
export function ExplorePager({
  path,
  params,
  page,
  pages,
  prevHref,
  nextHref,
}: {
  path: string;
  params: Record<string, string | number | undefined>;
  page: number;
  pages: number | null;
  prevHref: string | null;
  nextHref: string | null;
}) {
  const nav = useExploreNav();
  const [draft, setDraft] = useState<string | null>(null);
  const value = draft ?? groupDigits(page);
  const go = (href: string) => (nav ? nav.go(href) : window.location.assign(href));

  function submit() {
    if (pages == null) return;
    const typed = parseGrouped(value);
    const next = typed == null ? page : clampPage(String(typed), page, pages);
    setDraft(null);
    if (next !== page) go(withParams(path, { ...params, page: next, cursor: undefined, direction: undefined }));
  }

  const arrow = "press grid size-9 shrink-0 place-items-center rounded-full border border-line bg-card text-lg leading-none text-ink disabled:opacity-30";

  return (
    <nav aria-label={t.vote.goToLabel} className="mt-3 flex shrink-0 items-center justify-between gap-2" data-testid="explore-pager">
      <button type="button" className={arrow} disabled={!prevHref} onClick={() => prevHref && go(prevHref)} aria-label={t.common.prev}>
        <Chevron dir="right" />
      </button>
      {pages == null ? (
        <span className="text-sm text-muted">
          {t.vote.pageWord} <span className="tabular-nums font-semibold text-ink">{groupDigits(page)}</span>
        </span>
      ) : (
        <form
          className="flex items-center gap-1.5 text-sm text-muted"
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
        >
          <label htmlFor="explore-goto-page">{t.vote.pageWord}</label>
          <input
            id="explore-goto-page"
            dir="ltr"
            inputMode="numeric"
            enterKeyHint="go"
            autoComplete="off"
            aria-label={t.vote.goToLabel}
            value={value}
            onFocus={(event) => event.currentTarget.select()}
            onChange={(event) => setDraft(event.target.value.slice(0, 7))}
            onBlur={() => setDraft(null)}
            className="h-9 w-14 rounded-lg border border-line bg-card px-1 text-center text-base font-semibold tabular-nums text-ink outline-none focus:border-accent focus:ring-2 focus:ring-accent/25"
          />
          <span className="tabular-nums">{t.vote.ofPages(groupDigits(pages))}</span>
          <button
            type="submit"
            // Keep the click from blurring (and resetting) the box before submit reads it.
            onMouseDown={(event) => event.preventDefault()}
            disabled={pages <= 1}
            className="press h-9 rounded-lg bg-accent px-3 text-sm font-semibold text-on-accent disabled:opacity-40"
          >
            {t.vote.goTo}
          </button>
        </form>
      )}
      <button type="button" className={arrow} disabled={!nextHref} onClick={() => nextHref && go(nextHref)} aria-label={t.common.next}>
        <Chevron dir="left" />
      </button>
    </nav>
  );
}
