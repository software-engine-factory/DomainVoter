/**
 * Split the unseen tail of a round into N new pool rounds, one assignee each, and drop an account from the source.
 * Ops CLI, bundled like migrate.ts and run in a throwaway container of the app image as the app user:
 *   node split-round.cjs --db /app/data/voting.db --round 59 --from 601 --assign user7 --assign user9 \
 *        --title "…" --drop user17 [--dry-run]
 * Names are taken in the source round's position order (positions >= --from) and cut into equal consecutive parts.
 * The source round, its views and votes are not changed; only the --drop user's assignment to it is removed.
 */
import path from "path";
import { getSqlite } from "@/db";
import { createPoolRound } from "@/lib/bulk-fill";

const args = process.argv.slice(2);
const opt = (k: string) => { const i = args.indexOf(`--${k}`); return i >= 0 ? args[i + 1] : undefined; };
const all = (k: string) => args.flatMap((a, i) => (a === `--${k}` && i + 1 < args.length ? [args[i + 1]] : []));
const fail = (msg: string, extra?: unknown) => { console.log(JSON.stringify({ ok: false, error: msg, extra })); process.exit(2); };
const db = opt("db") ?? fail("--db required");
process.env.DATA_DIR = path.dirname(db!);
const roundId = Number(opt("round")), from = Number(opt("from")), title = opt("title") ?? fail("--title required");
const assign = all("assign"), drop = opt("drop"), dry = args.includes("--dry-run");
if (!Number.isInteger(roundId) || !Number.isInteger(from) || from < 1 || !assign.length) fail("bad --round/--from/--assign");

(async () => {
  const s = getSqlite();
  const src = s.prepare("SELECT id, title, status FROM rounds WHERE id = ?").get(roundId) as { id: number; title: string } | undefined;
  if (!src) fail("no such round");
  const users = assign.map((u) => s.prepare("SELECT id, username, display_name AS d FROM users WHERE username = ?").get(u) as { id: number; username: string; d: string | null } | undefined);
  if (users.some((u) => !u)) fail("unknown --assign user", assign);
  const dropUser = drop ? (s.prepare("SELECT id FROM users WHERE username = ?").get(drop) as { id: number } | undefined) : undefined;
  if (drop && !dropUser) fail("unknown --drop user");
  const rows = s.prepare("SELECT pool_name AS n FROM domain_catalog WHERE round_id = ? AND position >= ? ORDER BY position").all(roundId, from) as Array<{ n: string | null }>;
  if (rows.some((r) => !r.n)) fail("source round has rows without pool_name");
  const names = rows.map((r) => r.n as string);
  const parts = users.map((_, i) => names.slice(Math.floor((i * names.length) / users.length), Math.floor(((i + 1) * names.length) / users.length)));
  const plan = parts.map((p, i) => ({ title: `${title} · ${i + 1}/${parts.length}`, user: users[i]!.username, display: users[i]!.d, count: p.length, first: p[0], last: p[p.length - 1] }));
  if (dry) { console.log(JSON.stringify({ ok: true, dryRun: true, source: src, tail: names.length, plan })); return; }
  const made = [];
  for (let i = 0; i < parts.length; i++) {
    const filterJson = JSON.stringify({ splitFrom: roundId, fromPosition: from, part: `${i + 1}/${parts.length}` });
    const r = await createPoolRound({ title: plan[i].title, filterJson, sortMode: "original" }, parts[i].join(String.fromCharCode(10)));
    if (!r.id || r.count !== parts[i].length) fail("round creation mismatch", { i, r, want: parts[i].length });
    s.prepare("INSERT OR IGNORE INTO round_assignees (round_id, user_id) VALUES (?, ?)").run(r.id, users[i]!.id);
    made.push({ id: r.id, ...plan[i] });
  }
  const dropped = dropUser ? s.prepare("DELETE FROM round_assignees WHERE round_id = ? AND user_id = ?").run(roundId, dropUser.id).changes : 0;
  const check = made.map((m) => s.prepare("SELECT r.id, r.status, (SELECT count(*) FROM domain_catalog d WHERE d.round_id = r.id) n, (SELECT group_concat(user_id) FROM round_assignees a WHERE a.round_id = r.id) who FROM rounds r WHERE r.id = ?").get(m.id));
  const srcLeft = s.prepare("SELECT group_concat(user_id) who, (SELECT count(*) FROM votes WHERE round_id = ?) votes, (SELECT count(*) FROM views WHERE round_id = ?) views FROM round_assignees WHERE round_id = ?").get(roundId, roundId, roundId);
  console.log(JSON.stringify({ ok: true, made, dropped, check, source_after: srcLeft }));
})().catch((e) => fail(String(e)));
