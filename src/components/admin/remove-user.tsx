"use client";

import { useEffect, useRef, useState, useTransition } from "react";
import { createPortal } from "react-dom";
import { useRouter } from "next/navigation";
import { removeUserAction, userRemovalSummaryAction, type RemovalSummary } from "@/lib/actions/users";
import { t } from "@/lib/copy/fa";

const fa = (n: number) => n.toLocaleString("fa-IR");

/** Button + confirmation sheet for removing a user. The server re-checks every rule on confirm. */
export function RemoveUserButton({ id }: { id: number }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [info, setInfo] = useState<RemovalSummary | null>(null);
  const [error, setError] = useState("");
  const [pending, start] = useTransition();
  const cancelRef = useRef<HTMLButtonElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);

  function show() {
    setError("");
    setInfo(null);
    setOpen(true);
    userRemovalSummaryAction(id).then(setInfo).catch(() => setError(t.rmUser.failed));
  }
  function close() {
    if (pending) return;
    setOpen(false);
    triggerRef.current?.focus();
  }
  function confirm() {
    start(async () => {
      const result = await removeUserAction(id).catch(() => ({ ok: false as const, error: t.rmUser.failed }));
      if (!result.ok) return setError(result.error);
      setOpen(false);
      router.replace("/admin/users");
      router.refresh();
    });
  }

  useEffect(() => {
    if (!open) return;
    cancelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = overflow;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const blocked = !!info && (info.self || info.isLastAdmin || info.votes + info.views + info.assignments + info.other > 0);
  const rows: Array<[string, string]> = info
    ? [
        [t.rmUser.login, info.login],
        [t.rmUser.shown, info.name],
        [t.rmUser.votes, fa(info.votes)],
        [t.rmUser.views, fa(info.views)],
        [t.rmUser.rounds, fa(info.assignments)],
      ]
    : [];

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        onClick={show}
        data-testid="remove-user"
        className="press h-9 rounded-xl border border-line bg-card px-3 text-sm font-semibold text-danger hover:bg-danger-soft"
      >
        {t.rmUser.action}
      </button>
      {open
        ? createPortal(
            <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:p-6" dir="rtl">
              <div className="backdrop-in absolute inset-0 bg-ink/40 backdrop-blur-[2px]" onClick={close} aria-hidden />
              <div
                role="alertdialog"
                aria-modal="true"
                aria-labelledby={`rmu-${id}`}
                data-testid="remove-user-modal"
                className="sheet-in relative w-full max-w-md rounded-t-2xl border border-line bg-card px-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] pt-5 shadow-2xl sm:rounded-2xl"
              >
                <h2 id={`rmu-${id}`} className="font-display text-xl leading-snug">{t.rmUser.title}</h2>
                {info ? (
                  <>
                    <p className="mt-1 text-sm text-muted">{blocked ? t.rmUser.blockedLead : t.rmUser.lead}</p>
                    <dl className="mt-4 divide-y divide-line rounded-xl border border-line bg-paper text-sm" data-testid="remove-user-counts">
                      {rows.map(([k, v]) => (
                        <div key={k} className="flex justify-between gap-3 px-3 py-1.5">
                          <dt className="text-muted">{k}</dt>
                          <dd className="min-w-0 truncate font-semibold tabular-nums"><bdi>{v}</bdi></dd>
                        </div>
                      ))}
                    </dl>
                    {info.self ? <p className="mt-3 text-sm text-danger">{t.rmUser.err.self}</p> : null}
                    {info.isLastAdmin ? <p className="mt-3 text-sm text-danger">{t.rmUser.err.lastAdmin}</p> : null}
                    {!info.self && !info.isLastAdmin && blocked ? (
                      <p className="mt-3 text-sm text-danger">{t.rmUser.err.hasData(info.votes, info.views, info.assignments, info.other)}</p>
                    ) : null}
                  </>
                ) : error ? null : (
                  <div className="mt-4 h-24 animate-pulse rounded-xl bg-paper" />
                )}
                {error ? <p className="mt-3 text-sm text-danger">{error}</p> : null}
                <div className="mt-5 grid grid-cols-2 gap-2">
                  <button ref={cancelRef} type="button" onClick={close} disabled={pending} className="press h-11 rounded-xl border border-line bg-card text-sm font-semibold text-ink hover:bg-hover disabled:opacity-50">
                    {t.rmUser.cancel}
                  </button>
                  <button
                    type="button"
                    onClick={confirm}
                    disabled={pending || !info || blocked}
                    data-testid="remove-user-confirm"
                    className="press h-11 rounded-xl bg-danger text-sm font-semibold text-paper hover:opacity-90 disabled:opacity-50"
                  >
                    {pending ? <span className="inline-block size-4 animate-spin rounded-full border-2 border-current/30 border-t-current align-middle" /> : t.rmUser.confirm}
                  </button>
                </div>
              </div>
            </div>,
            document.body,
          )
        : null}
    </>
  );
}
