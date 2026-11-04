import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "fs";
import path from "path";
import Database from "better-sqlite3";

// Sets 9-10 (migration 21): short names split by digits. Fixture names start with "zqt" or are short on purpose;
// short names are removed again so other files' counts are not disturbed.
const j = globalThis.__dvJiti;
const { getSqlite } = await j.import("@/db");
const { runMigrations, LATEST_SCHEMA_VERSION } = await j.import("@/db/migrations");
const { moveFreeNamesNow } = await j.import("@/db/free-move");
const { normalizeSetIds, ACTIVE_SETS, setFamily } = await j.import("@/lib/sets");
const pool = await j.import("@/lib/pool");
const browse = await j.import("@/lib/pool-browse");
const batches = await j.import("@/lib/batches");
const free = await j.import("@/lib/free-names");
const { importFile } = await j.import("@/lib/pool-import");
const cache = await j.import("@/lib/data-cache");
const db = getSqlite();

const cols = (d, t) => d.prepare(`PRAGMA table_info(${t})`).all();
const versions = (d) => d.prepare("SELECT version FROM schema_migrations ORDER BY version").all().map((r) => r.version);
const flags = (d, t = "pool") => Object.fromEntries(d.prepare(`SELECT name, set_9, set_10 FROM ${t} ORDER BY name`).all().map((r) => [r.name, `${r.set_9}${r.set_10}`]));

// name -> expected "set_9 set_10"
const EXPECTED = {
  "ab.com": "01", // 2 letters
  "a1.com": "10", // 2 chars with a digit
  "1a.com": "10",
  "abc.com": "01", // 3 letters
  "ab1.com": "10", // 3 with a digit
  "123.com": "10",
  "a-b.com": "01", // hyphen is not a digit
  "abcd.com": "00", // 4 letters: neither
  "ab12.com": "10", // 4 with digits: set 9 only
  "abcde.com": "00",
  "zqtabcde1.com": "10", // long with digit
};

test("migration 21 on a fresh database: columns, defaults, partial indexes, triggers; replay applies nothing", () => {
  assert.ok(LATEST_SCHEMA_VERSION >= 21);
  assert.ok(versions(db).includes(21));
  assert.equal(db.pragma("user_version", { simple: true }), LATEST_SCHEMA_VERSION);
  for (const t of ["pool", "free_names"]) {
    for (const c of ["set_9", "set_10"]) {
      const info = cols(db, t).find((x) => x.name === c);
      assert.ok(info, `${t}.${c}`);
      assert.equal(info.notnull, 1);
      assert.equal(info.dflt_value, "0");
    }
  }
  const idx = db.prepare("SELECT name, sql FROM sqlite_master WHERE type = 'index' AND name IN ('pool_len_set9_idx', 'pool_len_set10_idx')").all();
  assert.equal(idx.length, 2);
  assert.ok(idx.every((i) => /WHERE set_\d+ = 1/.test(i.sql) && /name_len, avail/.test(i.sql)));
  const triggers = db.prepare("SELECT name FROM sqlite_master WHERE type = 'trigger' AND name LIKE '%short_sets_insert' ORDER BY name").all().map((r) => r.name);
  assert.deepEqual(triggers, ["free_names_short_sets_insert", "pool_short_sets_insert"]);
  const before = db.prepare("SELECT version, applied_at FROM schema_migrations ORDER BY version").all();
  runMigrations(db);
  assert.deepEqual(db.prepare("SELECT version, applied_at FROM schema_migrations ORDER BY version").all(), before);
});

test("migration 21 on a v20 database: targeted backfill, nothing else changes, replay is a no-op", () => {
  const file = path.join(process.env.DATA_DIR, "v20.db");
  fs.rmSync(file, { force: true });
  db.prepare("VACUUM INTO ?").run(file);
  const old = new Database(file);
  try {
    // Turn the copy back into the exact v20 shape.
    old.exec(`
      DROP TRIGGER pool_short_sets_insert; DROP TRIGGER free_names_short_sets_insert;
      DROP INDEX pool_len_set9_idx; DROP INDEX pool_len_set10_idx;
      ALTER TABLE pool DROP COLUMN set_9; ALTER TABLE pool DROP COLUMN set_10;
      ALTER TABLE free_names DROP COLUMN set_9; ALTER TABLE free_names DROP COLUMN set_10;
      DELETE FROM schema_migrations WHERE version = 21;
      PRAGMA user_version = 20;
    `);
    assert.ok(!cols(old, "pool").some((c) => c.name === "set_9"));
    const ins = old.prepare("INSERT INTO pool (name, set_1, set_3, set_6, price_usd, imported_at) VALUES (?, 1, 1, 1, 42, 7)");
    for (const name of Object.keys(EXPECTED)) ins.run(name);
    old.prepare("INSERT INTO free_names (name, set_1, imported_at) VALUES ('fz1.com', 1, 7), ('fzz.com', 1, 7), ('fzzzz.com', 1, 7)").run();
    const poolBefore = old.prepare("SELECT * FROM pool ORDER BY name").all();
    const totals = old.prepare("SELECT * FROM pool_length_totals ORDER BY name_len, avail").all();
    const digitsInPool = old.prepare("SELECT COUNT(*) AS n FROM pool WHERE substr(name, 1, instr(name, '.') - 1) GLOB '*[0-9]*'").get().n;
    const shortLetters = old.prepare("SELECT COUNT(*) AS n FROM pool WHERE name_len <= 3 AND substr(name, 1, instr(name, '.') - 1) NOT GLOB '*[0-9]*'").get().n;

    runMigrations(old);
    assert.equal(versions(old).filter((v) => v === 21).length, 1);
    assert.equal(old.pragma("user_version", { simple: true }), LATEST_SCHEMA_VERSION);

    const got = flags(old);
    for (const [name, want] of Object.entries(EXPECTED)) assert.equal(got[name], want, name);
    assert.deepEqual(flags(old, "free_names"), { "fz1.com": "10", "fzz.com": "01", "fzzzz.com": "00" });
    assert.equal(old.prepare("SELECT SUM(set_9) AS n FROM pool").get().n, digitsInPool);
    assert.equal(old.prepare("SELECT SUM(set_10) AS n FROM pool").get().n, shortLetters);
    assert.equal(old.prepare("SELECT COUNT(*) AS n FROM pool WHERE set_9 = 1 AND set_10 = 1").get().n, 0, "9 and 10 never overlap");

    // Every other column of every row is exactly as before; sets 1-8 untouched.
    const poolAfter = old.prepare("SELECT * FROM pool ORDER BY name").all();
    assert.equal(poolAfter.length, poolBefore.length);
    poolAfter.forEach((row, i) => {
      const { set_9, set_10, ...rest } = row;
      assert.ok(set_9 === 0 || set_9 === 1);
      assert.deepEqual(rest, poolBefore[i]);
    });
    assert.deepEqual(old.prepare("SELECT * FROM pool_length_totals ORDER BY name_len, avail").all(), totals);
    assert.deepEqual(old.prepare("SELECT set_1, set_3, set_6, price_usd FROM pool WHERE name = 'ab1.com'").get(), { set_1: 1, set_3: 1, set_6: 1, price_usd: 42 });

    // The partial indexes serve the set filters.
    const plan = old.prepare("EXPLAIN QUERY PLAN SELECT COUNT(*) FROM pool WHERE set_10 = 1 AND name_len = 3").all().map((r) => r.detail).join(" ");
    assert.match(plan, /pool_len_set10_idx/);

    // Replay: nothing is applied again, and the migration body itself is safe to run twice.
    const replay = old.prepare("SELECT version, applied_at FROM schema_migrations ORDER BY version").all();
    runMigrations(old);
    assert.deepEqual(old.prepare("SELECT version, applied_at FROM schema_migrations ORDER BY version").all(), replay);
    old.prepare("DELETE FROM schema_migrations WHERE version = 21").run();
    old.pragma("user_version = 20");
    runMigrations(old);
    assert.deepEqual(flags(old), got);
    assert.equal(old.pragma("user_version", { simple: true }), LATEST_SCHEMA_VERSION);

    // Triggers on the migrated copy mark new rows from their own name, whatever the insert supplies.
    old.exec(`
      INSERT INTO pool (name, imported_at) VALUES ('q9.com', 1), ('qqq.com', 1), ('qqqq.com', 1), ('qqq4.com', 1);
      INSERT INTO pool (name, set_9, set_10, imported_at) VALUES ('wrong1.com', 0, 1, 1), ('wrong.com', 1, 1, 1);
      INSERT INTO free_names (name, imported_at) VALUES ('ff2.com', 1), ('fff.com', 1);
      INSERT OR REPLACE INTO pool (name, imported_at) VALUES ('ab12.com', 2);
    `);
    assert.deepEqual(
      Object.fromEntries(Object.entries(flags(old)).filter(([k]) => /^(q9|qqq|wrong|ab12)/.test(k))),
      { "q9.com": "10", "qqq.com": "01", "qqqq.com": "00", "qqq4.com": "10", "wrong1.com": "10", "wrong.com": "00", "ab12.com": "10" },
    );
    assert.deepEqual(Object.fromEntries(Object.entries(flags(old, "free_names")).filter(([k]) => /^ff/.test(k))), { "ff2.com": "10", "fff.com": "01" });
    // Draining free_names into pool keeps the flags.
    moveFreeNamesNow(old);
    assert.equal(flags(old)["fz1.com"], "10");
    assert.equal(flags(old)["fzz.com"], "01");
    assert.equal(old.pragma("integrity_check", { simple: true }), "ok");
  } finally {
    old.close();
    fs.rmSync(file, { force: true });
  }
});

test("every import path marks new rows: admin pool upload, free-names upload", async () => {
  const f = path.join(process.env.DATA_DIR, "short.csv");
  try {
    fs.writeFileSync(f, "name,set_1,set_3,import_tag\nzqtp1,1,0,zqt\nzqtpa,0,1,zqt\nzqtp123,1,0,zqt\n");
    assert.equal((await importFile(f, "zqt")).error, undefined);
    assert.deepEqual(flags(db), { ...flags(db), "zqtp1.com": "10", "zqtpa.com": "00", "zqtp123.com": "10" });
    // Re-importing (the upsert path) keeps them.
    await importFile(f, "zqt");
    assert.equal(flags(db)["zqtp1.com"], "10");

    fs.writeFileSync(f, "name,set_1,ord\nzq1,1,1\nzqz,1,2\nzqzz1,1,3\n");
    assert.equal((await free.importFreeCsv(f, "zqt-free")).upserted, 3);
    const got = flags(db);
    assert.deepEqual([got["zq1.com"], got["zqz.com"], got["zqzz1.com"]], ["10", "01", "10"]);
    assert.equal(db.prepare("SELECT avail FROM pool WHERE name = 'zqz.com'").get().avail, "free");
  } finally {
    db.prepare("DELETE FROM pool WHERE name LIKE 'zqt%' OR name IN ('zq1.com', 'zqz.com', 'zqzz1.com')").run();
    fs.rmSync(f, { force: true });
    cache.bumpData();
  }
});

test("sets 9-10: labels, ids, family, Explore filters, round-builder counts and block sizes", async () => {
  const names = ["zqtaa.com", "zqt1.com", "zqtab.com"]; // longer names: in neither collection, except zqt1 in 9
  const short = ["jx.com", "jx1.com", "jxa.com", "jxb.com", "j12.com"]; // 2/3/3/3/3
  const ins = db.prepare("INSERT INTO pool (name, set_1, set_3, imported_at) VALUES (?, 1, 0, 1)");
  try {
    db.transaction(() => [...names, ...short].forEach((n) => ins.run(n)))();
    cache.bumpData();
    assert.deepEqual([...ACTIVE_SETS], [1, 3, 4, 5, 6, 7, 8, 9, 10]);
    assert.deepEqual(normalizeSetIds(["10", 9, 11, 2]), [3, 9, 10]);
    assert.deepEqual([9, 10].map((n) => pool.SET_LABELS[n]), ["حروف + عدد", "فقط حروف (کوتاه)"]);
    assert.deepEqual([1, 3, 6, 8, 9, 10].map(setFamily), [0, 0, 1, 1, 2, 2]);

    const list = async (params) => (await browse.browsePool(browse.parseBrowse({ q: "j", sort: "name", ...params }), 50, false)).rows.map((r) => r.name).filter((n) => /^jx|^j12/.test(n));
    assert.deepEqual(await list({ sets: "9" }), ["j12.com", "jx1.com"]);
    assert.deepEqual(await list({ sets: "10" }), ["jx.com", "jxa.com", "jxb.com"]);
    assert.deepEqual(await list({ sets: "9,10", sm: "all" }), [], "exclusive");
    assert.deepEqual(await list({ sets: "1,10", sm: "all" }), ["jx.com", "jxa.com", "jxb.com"], "overlaps the phonetic sets");
    const listed = (await browse.browsePool(browse.parseBrowse({ q: "jx1", sort: "name" }), 50, false)).rows.map((r) => r.sets);
    assert.ok(listed.includes("1,9"));

    // Round builder: label length x collection.
    const block = (sets, length) => batches.countBlock(pool.normalizePoolFilters({ length: String(length), sets, setMode: "any", evidence: "any", includeUnpriced: "1", avail: "any" }).filters, null, false);
    const count = (len, set) => db.prepare(`SELECT COUNT(*) AS n FROM pool WHERE name_len = ${len} AND set_${set} = 1`).get().n;
    assert.equal(await block(["10"], 3), count(3, 10));
    assert.equal(await block(["9"], 3), count(3, 9));
    assert.equal(await block(["10"], 2), count(2, 10));
    assert.equal(await block(["9"], 2), count(2, 9));
    assert.ok(count(3, 10) >= 2 && count(3, 9) >= 2 && count(2, 10) >= 1 && count(2, 9) >= 0);
    assert.equal(await block(["9", "10"], 3), count(3, 9) + count(3, 10), "3-char split is complete: letters + digits, letters only");

    const { totals } = await pool.poolFacets();
    assert.equal(totals.s9, db.prepare("SELECT SUM(set_9) AS n FROM pool").get().n);
    assert.equal(totals.s10, db.prepare("SELECT SUM(set_10) AS n FROM pool").get().n);
    assert.ok(totals.s9 >= 3 && totals.s10 >= 4);
    const overview = await browse.poolOverview();
    const bySet = Object.fromEntries(overview.bySet.map((r) => [r.key, r]));
    assert.equal(bySet[9].total, totals.s9);
    assert.equal(bySet[10].total, totals.s10);
    assert.equal(overview.byLength.find((r) => r.key === "3").perSet.length, ACTIVE_SETS.length);
    assert.equal(free.parseFreeQuery({ set: "9" }).set, 9);

    // "By set" batch order is unchanged by the new sets.
    assert.ok(!/set_9|set_10/.test(batches.orderSql("set")));
  } finally {
    db.prepare("DELETE FROM pool WHERE name IN ('zqtaa.com','zqt1.com','zqtab.com','jx.com','jx1.com','jxa.com','jxb.com','j12.com')").run();
    cache.bumpData();
  }
});
