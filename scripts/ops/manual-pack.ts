/**
 * Manual "pack": make sure every listed name is in the pool, set the given prices, and star (bookmark) all of them.
 * Ops CLI, bundled like migrate.ts, run in a throwaway container of the app image as the app user:
 *   node manual-pack.cjs --db /app/data/voting.db --as hadadi --tag manual-2026-11-05 --file /w/pack.tsv [--dry-run]
 *   node manual-pack.cjs --db /app/data/voting.db --undo /app/data/manual-pack-<ts>.json
 * pack.tsv (header row): name  avail(sale|free)  price_usd  price_note  price_source
 *   - names not in the pool are inserted (set_1..5 = 0, import_tag = --tag; sets 9/10 come from the v21 trigger);
 *   - a price is written only when the row has none yet (old values kept in the undo log);
 *   - every name is starred as --as, with the first voter (if any) as source; names already starred stay as they are.
 * One finished `imports` row is written when pool rows change, so the app's caches refresh.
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
const bump = (n: number, note: string) => {
  const t = Date.now();
  s.prepare("INSERT INTO imports (source, started_at, finished_at, rows_read, rows_upserted, rows_skipped, error) VALUES (?,?,?,?,?,0,NULL)").run(note, t, t, n, n);
};

type Log = { tag: string; inserted: string[]; priced: Array<{ name: string; old: unknown }>; starred: string[] };
const undo = opt("undo");
if (undo) {
  const log = JSON.parse(fs.readFileSync(undo, "utf8")) as Log;
  for (const n of log.starred) removeBookmark(n);
  s.transaction(() => {
    for (const p of log.priced) {
      const o = p.old as { price_usd: number | null; best_price: number | null; best_currency: string | null; best_source: string | null; reg_price_usd: number | null; reg_registrar: string | null };
      s.prepare("UPDATE pool SET price_usd=?, best_price=?, best_currency=?, best_source=?, reg_price_usd=?, reg_registrar=? WHERE name=?")
        .run(o.price_usd, o.best_price, o.best_currency, o.best_source, o.reg_price_usd, o.reg_registrar, p.name);
    }
    for (const n of log.inserted) s.prepare("DELETE FROM pool WHERE name = ? AND import_tag = ?").run(n, log.tag);
    bump(log.inserted.length + log.priced.length, `manual-pack undo ${log.tag}`);
  })();
  out({ ok: true, undo, unstarred: log.starred.length, unpriced: log.priced.length, removed: log.inserted.length });
  process.exit(0);
}

const tag = opt("tag") ?? fail("--tag required");
const as = s.prepare("SELECT id FROM users WHERE username = ?").get(opt("as") ?? "") as { id: number } | undefined;
if (!as) fail("unknown --as user");
const lines = fs.readFileSync(opt("file") ?? fail("--file required")!, "utf8").split(/\r?\n/).filter(Boolean).slice(1);
const rows = lines.map((l) => {
  const [name, avail, price, note, source] = l.split("\t");
  if (price && !Number.isFinite(Number(price))) fail("bad price", l);
  if (avail && avail !== "sale" && avail !== "free") fail("bad avail", l);
  return { name: name.trim().toLowerCase(), avail: avail === "free" ? "free" : "sale", price: price ? Number(price) : null, note: note || null, source: source || null };
});
if (rows.some((r) => !/^[a-z0-9-]+\.com$/.test(r.name))) fail("bad name in file");
const inPool = (n: string) => s.prepare("SELECT price_usd, best_price, best_currency, best_source, reg_price_usd, reg_registrar, avail FROM pool WHERE name = ?").get(n) as Record<string, unknown> | undefined;
const starredAlready = new Set((s.prepare("SELECT name FROM picks").all() as Array<{ name: string }>).map((r) => r.name));
const plan = rows.map((r) => {
  const p = inPool(r.name);
  const needsPrice = r.price != null && (!p || (r.avail === "free" ? p.reg_price_usd == null : p.price_usd == null));
  return { ...r, insert: !p, setPrice: needsPrice, star: !starredAlready.has(r.name) };
});
const summary = { rows: rows.length, insert: plan.filter((p) => p.insert).length, setPrice: plan.filter((p) => p.setPrice).length, star: plan.filter((p) => p.star).length, alreadyStarred: plan.filter((p) => !p.star).length };
if (args.includes("--dry-run")) { out({ ok: true, dryRun: true, ...summary, plan }); process.exit(0); }

const log: Log = { tag: tag!, inserted: [], priced: [], starred: [] };
const now = Date.now();
// The undo log is written after the pool transaction and before starring, so a crash at any point leaves it complete.
const file = path.join(path.dirname(db!), `manual-pack-${Date.now()}.json`);
s.transaction(() => {
  for (const p of plan) {
    if (p.insert) {
      s.prepare(`INSERT INTO pool (name, set_1, set_2, set_3, set_4, set_5, imported_at, import_tag, avail, evidence)
                 VALUES (?, 0, 0, 0, 0, 0, ?, ?, ?, NULL)`).run(p.name, now, tag, p.avail);
      log.inserted.push(p.name);
    }
    if (p.setPrice) {
      log.priced.push({ name: p.name, old: p.insert ? { price_usd: null, best_price: null, best_currency: null, best_source: null, reg_price_usd: null, reg_registrar: null } : inPool(p.name) });
      if (p.avail === "free") s.prepare("UPDATE pool SET reg_price_usd = ?, reg_registrar = ? WHERE name = ?").run(p.price, p.source ?? "manual", p.name);
      else s.prepare("UPDATE pool SET price_usd = ?, best_price = ?, best_currency = 'USD', best_source = ? WHERE name = ?").run(p.price, p.price, `manual:${p.source ?? "k"}`, p.name);
    }
  }
  if (log.inserted.length || log.priced.length) bump(log.inserted.length + log.priced.length, `manual-pack ${tag}`);
})();
log.starred = plan.filter((p) => p.star).map((p) => p.name);
fs.writeFileSync(file, JSON.stringify(log));
for (const p of plan) {
  if (!p.star) continue;
  const first = s.prepare(`SELECT v.user_id u FROM votes v JOIN domains d ON d.id = v.domain_id WHERE lower(d.name) = ? ORDER BY v.created_at LIMIT 1`).get(p.name) as { u: number } | undefined;
  addBookmark(p.name, as!.id, first?.u ?? as!.id, p.note);
}
const missing = rows.filter((r) => !s.prepare("SELECT 1 FROM picks WHERE name = ?").get(r.name) || !inPool(r.name)).map((r) => r.name);
out({ ok: missing.length === 0, ...summary, inserted: log.inserted.length, priced: log.priced.length, starred: log.starred.length, missing, undoFile: file });
