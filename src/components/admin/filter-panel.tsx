"use client";

import { useState, type ReactNode } from "react";
import { NavLink } from "@/components/admin/explore-nav";
import { FILTER_PANEL_COOKIE } from "@/lib/explore-ui";
import { t } from "@/lib/copy/fa";

export type PanelChip = { key: string; label: string; href: string };

const fa = (n: number) => n.toLocaleString("fa-IR");

/**
 * Collapsible shell for the Explore filters. Open: the full form. Collapsed: one bar with the number of
 * active filters, each as a removable chip, and a clear-all. The form stays mounted while collapsed.
 */
export function FilterPanel({ initialOpen, chips, clearHref, children }: { initialOpen: boolean; chips: PanelChip[]; clearHref: string; children: ReactNode }) {
  const [open, setOpen] = useState(initialOpen);
  function toggle() {
    const next = !open;
    setOpen(next);
    document.cookie = `${FILTER_PANEL_COOKIE}=${next ? "open" : "closed"}; path=/admin; max-age=31536000; samesite=lax`;
  }
  const clearAll = (className: string) => (
    <NavLink href={clearHref} scroll={false} className={`inline-flex h-7 items-center rounded-full px-2.5 text-xs font-semibold text-accent hover:bg-hover ${className}`} data-testid="explore-filter-clear-all">
      {t.explore.clearAll}
    </NavLink>
  );
  return (
    <section className="mt-3" aria-label={t.explore.filters} data-testid="explore-filter-panel" data-open={open ? "1" : "0"}>
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-card px-3 py-2">
        <button
          type="button"
          onClick={toggle}
          aria-expanded={open}
          aria-controls="explore-filter-body"
          title={open ? t.explore.filtersClose : t.explore.filtersOpen}
          data-testid="explore-filter-toggle"
          className="press order-1 inline-flex h-8 items-center gap-1.5 rounded-lg px-2 text-sm font-semibold text-ink hover:bg-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <svg viewBox="0 0 16 16" className={`size-3.5 transition-transform ${open ? "rotate-90" : "rtl:-scale-x-100"}`} aria-hidden>
            <path d="M6 3.5 10.5 8 6 12.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          {t.explore.filters}
          {chips.length ? (
            <span className="rounded-full bg-accent-soft px-1.5 text-xs tabular-nums text-ink" data-testid="explore-filter-count">
              {fa(chips.length)}
            </span>
          ) : null}
        </button>
        {!open ? (
          chips.length ? (
            <>
              <ul className="order-3 flex w-full min-w-0 flex-wrap items-center gap-1.5 sm:order-2 sm:w-auto sm:flex-1" data-testid="explore-filter-chips">
                {chips.map((chip) => (
                  <li key={chip.key} className="max-w-full">
                    <NavLink
                      href={chip.href}
                      scroll={false}
                      aria-label={t.explore.removeFilter(chip.label)}
                      title={t.explore.removeFilter(chip.label)}
                      className="inline-flex h-7 max-w-full items-center gap-1 rounded-full border border-accent/40 bg-accent-soft ps-2.5 pe-1.5 text-xs font-semibold text-ink hover:border-accent"
                    >
                      <span className="truncate">{chip.label}</span>
                      <span aria-hidden className="text-muted">
                        ×
                      </span>
                    </NavLink>
                  </li>
                ))}
              </ul>
              {clearAll("order-2 ms-auto sm:order-3 sm:ms-0")}
            </>
          ) : (
            <span className="text-xs text-muted">{t.explore.noFilters}</span>
          )
        ) : chips.length ? (
          clearAll("order-2 ms-auto")
        ) : null}
      </div>
      <div id="explore-filter-body" hidden={!open}>
        {children}
      </div>
    </section>
  );
}
