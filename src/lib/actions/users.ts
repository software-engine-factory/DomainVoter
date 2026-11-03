"use server";

import { revalidatePath } from "next/cache";
import { requireAdmin } from "@/lib/auth";
import { shownNameFor } from "@/lib/display-name";
import { removeUser, userRemovalInfo, type RemovalInfo } from "@/lib/user-removal";
import { t } from "@/lib/copy/fa";

export type RemovalSummary = RemovalInfo & { name: string; self: boolean };

/** Numbers for the confirmation modal. Admin only; recomputed server-side. */
export async function userRemovalSummaryAction(userId: number): Promise<RemovalSummary | null> {
  const session = await requireAdmin();
  const id = Math.floor(Number(userId));
  const info = userRemovalInfo(id);
  if (!info) return null;
  return { ...info, name: shownNameFor(info.id, info.login), self: info.id === session.userId };
}

export async function removeUserAction(userId: number) {
  const session = await requireAdmin();
  const result = removeUser(Math.floor(Number(userId)), session.userId);
  if (result.ok) {
    revalidatePath("/admin", "layout");
    return { ok: true as const };
  }
  const info = result.info;
  const error =
    result.reason === "gone" ? t.rmUser.err.gone
    : result.reason === "self" ? t.rmUser.err.self
    : result.reason === "lastAdmin" ? t.rmUser.err.lastAdmin
    : t.rmUser.err.hasData(info?.votes ?? 0, info?.views ?? 0, info?.assignments ?? 0, info?.other ?? 0);
  return { ok: false as const, error };
}
