/**
 * Star (bookmark) every name a user voted, as that user. Ops CLI, bundled like migrate.ts and run in a throwaway
 * container of the app image as the app user:
 *   node votes-to-stars.cjs --db /app/data/voting.db --user hadadi [--dry-run]
 *   node votes-to-stars.cjs --db /app/data/voting.db --undo /app/data/votes-to-stars-<ts>.json
 * Uses the app's own addBookmark (picks row + pick_provenance of every voter). Names already starred are left
 * exactly as they are. Votes are not touched. Every run writes the list of names it starred next to the DB, so
 * --undo removes exactly those (and nothing that was starred before).
 */
import fs from "fs";
import path from "path";
import { getSqlite } from "@/db";
import { addBookmark, removeBookmark } from "@/lib/bookmarks";

const args = process.argv.slice(2);
const opt = (k: string) => { const i = args.indexOf(`--${k}`); return i >= 0 ? args[i + 1] : undefined; };
const out = (o: unknown) => console.log(JSON.stringify(o));
const fail = (error: string, extra?: unknown) => { out({ ok: false, error, extra }); process.exit(2); };
const db = opt("db") ?? fail("--db required");
process.env.DATA_DIR = path.dirname(db!);
const s = getSqlite();
const picks = () => (s.prepare("SELECT count(*) n FROM picks").get() as { n: number }).n;

const undo = opt("undo");
if (undo) {
  const log = JSON.parse(fs.readFileSync(undo, "utf8")) as { added: string[] };
  const before = picks();
  for (const name of log.added) removeBookmark(name);
  out({ ok: true, undo, removed: before - picks(), picks: picks() });
  process.exit(0);
}

const username = opt("user") ?? fail("--user required");
const user = s.prepare("SELECT id, username, role FROM users WHERE username = ?").get(username) as { id: number; username: string; role: string } | undefined;
if (!user) fail("unknown user");
const voted = s
  .prepare(
    `SELECT lower(d.name) AS name, min(v.round_id) AS round,
            (SELECT v2.user_id FROM votes v2 JOIN domains d2 ON d2.id = v2.domain_id
              WHERE lower(d2.name) = lower(d.name) AND v2.user_id <> ? ORDER BY v2.created_at LIMIT 1) AS firstOther
       FROM votes v JOIN domains d ON d.id = v.domain_id
      WHERE v.user_id = ? GROUP BY lower(d.name)`,
  )
  .all(user!.id, user!.id) as Array<{ name: string; round: number; firstOther: number | null }>;
const already = new Set((s.prepare("SELECT name FROM picks").all() as Array<{ name: string }>).map((r) => r.name));
const todo = voted.filter((v) => !already.has(v.name));
const byRound: Record<number, number> = {};
for (const v of voted) byRound[v.round] = (byRound[v.round] ?? 0) + 1;
const summary = { user: user!.username, voted: voted.length, byRound, alreadyStarred: voted.length - todo.length, toStar: todo.length, picksBefore: picks() };
if (args.includes("--dry-run")) { out({ ok: true, dryRun: true, ...summary, sample: todo.slice(0, 5) }); process.exit(0); }

// The undo log is written first: a crash mid-run still leaves a complete list (removing a name never starred is a no-op).
const file = path.join(path.dirname(db!), `votes-to-stars-${Date.now()}.json`);
fs.writeFileSync(file, JSON.stringify({ user: user!.username, at: new Date().toISOString(), added: todo.map((v) => v.name) }));
for (const v of todo) addBookmark(v.name, user!.id, v.firstOther ?? user!.id, null);
const check = s.prepare(`SELECT count(*) n FROM picks WHERE name IN (SELECT value FROM json_each(?))`).get(JSON.stringify(todo.map((v) => v.name))) as { n: number };
out({ ok: check.n === todo.length, ...summary, starred: check.n, picksAfter: picks(), undoFile: file });
