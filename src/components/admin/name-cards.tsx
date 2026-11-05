"use client";

import { useState } from "react";
import { setBookmarkAction } from "@/lib/actions/bookmarks";
import { t } from "@/lib/copy/fa";

export type NameCard = {
  name: string;
  /** Sale page when the pool knows one, else the card links to https://name. */
  url: string | null;
  /** Already formatted (formatMoney); null = show no price. */
  price: string | null;
  /** Shown names of the people who voted this name, earliest first. */
  voters: string[];
  votes: number;
  starred: boolean;
  /** Voter recorded as the source when this card is starred (first voter). */
  sourceUserId: number | null;
};

function splitDomain(name: string) {
  const dot = name.indexOf(".");
  if (dot <= 0) return { label: name, suffix: "" };
  return { label: name.slice(0, dot), suffix: name.slice(dot) };
}

const fa = (n: number) => n.toLocaleString("fa-IR");

/**
 * The voter card grid for admins: one card per domain name, and clicking a card stars it
 * (the admin pick). The star shows at once and is rolled back if the server refuses.
 */
export function NameCards({ cards, empty }: { cards: NameCard[]; empty: string }) {
  // Starred state the admin changed on this page, by name. Dropped whenever the server sends new cards.
  const [marks, setMarks] = useState<Record<string, boolean>>({});
  const [seen, setSeen] = useState(cards);
  const [error, setError] = useState("");
  if (seen !== cards) {
    setSeen(cards);
    setMarks({});
    setError("");
  }

  async function toggle(card: NameCard) {
    const before = marks[card.name] ?? card.starred;
    const next = !before;
    setError("");
    setMarks((m) => ({ ...m, [card.name]: next }));
    const rollback = () => {
      setMarks((m) => (m[card.name] === next ? { ...m, [card.name]: before } : m));
      setError(t.bookmark.failed);
    };
    try {
      const result = await setBookmarkAction(card.name, next, card.sourceUserId);
      if (!result.ok) rollback();
    } catch {
      rollback();
    }
  }

  if (cards.length === 0) {
    return <p className="mt-2 rounded-xl border border-line bg-card px-3 py-10 text-center text-muted">{empty}</p>;
  }

  return (
    <div className="mt-2">
      {error ? (
        <p role="alert" className="mb-2 text-sm text-danger">
          {error}
        </p>
      ) : null}
      <ul className="grid auto-rows-[8.5rem] grid-cols-2 gap-2 p-1 sm:grid-cols-4 lg:grid-cols-5" data-testid="explore-cards">
        {cards.map((card, index) => {
          const starred = marks[card.name] ?? card.starred;
          const domain = splitDomain(card.name);
          const voters = card.voters.join(" · ");
          return (
            <li key={card.name} className="vote-enter relative min-h-0" style={{ animationDelay: `${Math.min(index, 12) * 28}ms` }}>
              <button
                type="button"
                aria-pressed={starred}
                title={starred ? t.bookmark.cardUnstar : t.bookmark.cardStar}
                data-name={card.name}
                onClick={() => void toggle(card)}
                className={`vote-tile @container relative flex h-full w-full flex-col overflow-hidden rounded-xl border px-3 pb-2.5 pt-8 text-start focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-paper ${
                  starred
                    ? "border-gold/70 bg-gold-soft shadow-[0_0_0_1px_color-mix(in_srgb,var(--gold)_45%,transparent),0_8px_22px_-10px_var(--gold)]"
                    : "border-line bg-card hover:border-accent/40"
                }`}
              >
                <span dir="ltr" className="flex min-h-0 w-full flex-1 items-center justify-start text-left">
                  <span className="flex min-w-0 items-baseline">
                    <span
                      className="truncate font-mono leading-none font-semibold tracking-tight text-ink"
                      style={{ fontSize: `clamp(1.15rem, ${Math.round(84 / Math.max(domain.label.length, 1))}cqw, 2.15rem)` }}
                    >
                      {domain.label}
                    </span>
                    {domain.suffix ? <span className="shrink-0 font-mono text-sm leading-none font-medium text-muted">{domain.suffix}</span> : null}
                  </span>
                </span>
                {voters ? (
                  <span title={voters} dir="auto" className="mt-1 line-clamp-2 text-xs leading-4 text-muted">
                    <span className="sr-only">{t.explore.voterList}: </span>
                    {voters}
                  </span>
                ) : null}
                <span className="mt-auto flex min-h-6 items-end justify-between gap-2 pt-1.5">
                  {card.price ? (
                    <span dir="ltr" className="truncate rounded-md bg-chip px-1.5 py-0.5 font-mono text-xs leading-4 font-semibold tabular-nums text-ink/80">
                      {card.price}
                    </span>
                  ) : (
                    <span aria-hidden />
                  )}
                  {card.votes > 1 ? (
                    <span className="shrink-0 rounded-full bg-accent-soft px-2 py-0.5 text-xs font-semibold tabular-nums text-accent">{t.explore.cardVotes(fa(card.votes))}</span>
                  ) : null}
                </span>
                <span aria-hidden className="pointer-events-none absolute end-2 top-2 size-5">
                  <svg viewBox="0 0 20 20" className={`absolute inset-0 size-5 transition-opacity ${starred ? "opacity-0" : "text-muted opacity-40"}`}>
                    <path d="m10 2.8 2.2 4.6 5 .7-3.6 3.5.9 5-4.5-2.4-4.5 2.4.9-5L2.8 8.1l5-.7L10 2.8Z" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
                  </svg>
                  <svg viewBox="0 0 20 20" className="vote-mark absolute inset-0 size-5 text-gold drop-shadow-[0_0_6px_var(--gold)]">
                    <path d="m10 2.8 2.2 4.6 5 .7-3.6 3.5.9 5-4.5-2.4-4.5 2.4.9-5L2.8 8.1l5-.7L10 2.8Z" fill="currentColor" stroke="currentColor" strokeWidth="1.2" strokeLinejoin="round" />
                  </svg>
                </span>
              </button>
              <a
                href={card.url ?? `https://${card.name}`}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={t.vote.openSale(card.name)}
                title={t.vote.openSale(card.name)}
                onClick={(event) => event.stopPropagation()}
                className="absolute start-1 top-1 z-10 grid size-7 place-items-center rounded-md text-muted hover:bg-chip hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              >
                <svg viewBox="0 0 16 16" className="size-3.5" aria-hidden>
                  <path d="M9 3h4v4M13 3 7.5 8.5M11.5 9.5V12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5.5a1 1 0 0 1 1-1h2.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </a>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
