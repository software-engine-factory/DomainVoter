"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useMemo, useTransition, type ComponentProps, type ReactNode } from "react";
import { t } from "@/lib/copy/fa";

type Nav = { pending: boolean; go: (href: string) => void };
const NavContext = createContext<Nav | null>(null);

/**
 * One shared "the server is working on the next view" flag for the Explore page. The filter form, the
 * pager and the filter chips all navigate through `go`, so the grid can dim and show a spinner
 * no matter which of them was used.
 */
export function ExploreNavProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const go = useCallback((href: string) => startTransition(() => router.push(href)), [router]);
  const value = useMemo(() => ({ pending, go }), [pending, go]);
  return <NavContext.Provider value={value}>{children}</NavContext.Provider>;
}

/** Null outside the provider, so shared components (AutoSubmitForm) keep working on other pages. */
export function useExploreNav() {
  return useContext(NavContext);
}

/** A Link that reports its navigation through the shared pending flag. Modified clicks keep default behaviour. */
export function NavLink({ href, onClick, children, ...rest }: ComponentProps<typeof Link>) {
  const nav = useExploreNav();
  return (
    <Link
      {...rest}
      href={href}
      onClick={(event) => {
        onClick?.(event);
        if (!nav || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        nav.go(typeof href === "string" ? href : String(href));
      }}
    >
      {children}
    </Link>
  );
}

/** Wraps the results: dims them and shows a spinner pill while the next filter or page loads. */
export function PendingRegion({ children }: { children: ReactNode }) {
  const nav = useExploreNav();
  const pending = !!nav?.pending;
  return (
    <div className="relative" aria-busy={pending || undefined} data-testid="explore-results" data-pending={pending ? "1" : undefined}>
      <div className={`transition-opacity duration-200 ${pending ? "pointer-events-none opacity-40" : ""}`}>{children}</div>
      {pending ? (
        <div className="pointer-events-none absolute inset-0 z-20">
          <div className="sticky top-28 flex justify-center">
            <span role="status" className="inline-flex items-center gap-2 rounded-full border border-line bg-card px-4 py-2 text-sm font-semibold text-ink shadow-lg">
              <span aria-hidden className="size-4 animate-spin rounded-full border-2 border-accent border-t-transparent" />
              {t.explore.updating}
            </span>
          </div>
        </div>
      ) : null}
    </div>
  );
}
