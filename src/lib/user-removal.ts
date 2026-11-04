import { getSqlite } from "@/db";

export type RemovalInfo = {
  id: number;
  login: string;
  role: string;
  votes: number;
  views: number;
  /** Rounds + batches the user is assigned to. */
  assignments: number;
  /** Picks, bookmark provenance, creation jobs and "created by" marks that point at the user. */
  other: number;
  isLastAdmin: boolean;
};

function count(sql: string, ...args: number[]) {
  return (getSqlite().prepare(sql).get(...args) as { n: number }).n;
}

/** Everything that ties a user to data. Read fresh from the DB every time. */
export function userRemovalInfo(userId: number): RemovalInfo | undefined {
  if (!Number.isInteger(userId)) return undefined;
  const u = getSqlite().prepare("SELECT id, username, role FROM users WHERE id = ?").get(userId) as { id: number; username: string; role: string } | undefined;
  if (!u) return undefined;
  const admins = count("SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND id <> ?", userId);
  return {
    id: u.id,
    login: u.username,
    role: u.role,
    votes: count("SELECT COUNT(*) AS n FROM votes WHERE user_id = ?", userId),
    views: count("SELECT COUNT(*) AS n FROM views WHERE user_id = ?", userId),
    assignments:
      count("SELECT COUNT(*) AS n FROM round_assignees WHERE user_id = ?", userId) +
      count("SELECT COUNT(*) AS n FROM round_batch_assignees WHERE user_id = ?", userId),
    other:
      count("SELECT COUNT(*) AS n FROM picks WHERE created_by = ? OR source_user_id = ? OR bonus_user_id = ?", userId, userId, userId) +
      count("SELECT COUNT(*) AS n FROM pick_provenance WHERE user_id = ?", userId) +
      count("SELECT COUNT(*) AS n FROM creation_jobs WHERE owner_id = ?", userId) +
      count("SELECT COUNT(*) AS n FROM round_batches WHERE created_by = ?", userId) +
      count("SELECT COUNT(*) AS n FROM round_supplements WHERE created_by = ?", userId) +
      count("SELECT COUNT(*) AS n FROM app_settings WHERE updated_by = ?", userId),
    isLastAdmin: u.role === "admin" && admins === 0,
  };
}

export type RemoveResult = { ok: true } | { ok: false; reason: "gone" | "self" | "lastAdmin" | "hasData"; info?: RemovalInfo };

/**
 * Hard-deletes a user only if nothing refers to them. Votes, views and assignments are never
 * cascaded away: a user with any history is refused. Sessions are signed cookies (no DB rows),
 * so deleting the row ends the login: the proxy/getSession re-checks the user.
 */
export function removeUser(userId: number, actingAdminId: number): RemoveResult {
  const sqlite = getSqlite();
  return sqlite.transaction((): RemoveResult => {
    const info = userRemovalInfo(userId);
    if (!info) return { ok: false, reason: "gone" };
    if (info.id === actingAdminId) return { ok: false, reason: "self", info };
    if (info.isLastAdmin) return { ok: false, reason: "lastAdmin", info };
    if (info.votes || info.views || info.assignments || info.other) return { ok: false, reason: "hasData", info };
    sqlite.prepare("DELETE FROM users WHERE id = ?").run(userId);
    return { ok: true };
  }).immediate();
}
