import { test } from "node:test";
import assert from "node:assert/strict";

// Explore cards: who voted a name (display names, earliest first), first voter for provenance, filter chips.
const j = globalThis.__dvJiti;
const { getSqlite } = await j.import("@/db");
const ins = await j.import("@/lib/insights");
const ex = await j.import("@/lib/explore-params");
const chipsLib = await j.import("@/lib/explore-chips");
const browse = await j.import("@/lib/pool-browse");
const db = getSqlite();

// Fixtures are built inside the first test, not at import time: test files are imported while earlier
// files' tests already run, and a vote inserted now would break creation.test's before/after vote counts.
let fx;
function fixtures() {
  if (fx) return fx;
  const mk = (name, display = null) =>
    Number(db.prepare("INSERT INTO users (username, password_hash, role, created_at, display_name) VALUES (?, 'x', 'voter', 1, ?)").run(name, display).lastInsertRowid);
  const round = Number(db.prepare("INSERT INTO rounds (title, status, created_at) VALUES ('cards', 'open', 1)").run().lastInsertRowid);
  const dom = (name, pos) => Number(db.prepare("INSERT INTO domains (round_id, position, name) VALUES (?, ?, ?)").run(round, pos, name).lastInsertRowid);
  const vote = (d, u, at) => db.prepare("INSERT INTO votes (round_id, domain_id, user_id, created_at) VALUES (?, ?, ?, ?)").run(round, d, u, at);
  const early = mk("card_login_a", "Shown A");
  const late = mk("card_login_b"); // no display name: falls back to the login
  const lone = mk("card_login_c", "Shown C");
  const popular = dom("cardpop.com", 1);
  const single = dom("cardone.com", 2);
  dom("cardnone.com", 3);
  vote(popular, late, 2000);
  vote(popular, early, 1000);
  vote(single, lone, 3000);
  return (fx = { early, lone, round });
}

test("votersOfNames: shown names, earliest voter first, names without votes absent", () => {
  const { early, lone } = fixtures();
  const map = ins.votersOfNames(["cardpop.com", "cardone.com", "cardnone.com"]);
  assert.deepEqual(map.get("cardpop.com"), { voters: ["Shown A", "card_login_b"], firstVoterId: early });
  assert.deepEqual(map.get("cardone.com"), { voters: ["Shown C"], firstVoterId: lone });
  assert.equal(map.has("cardnone.com"), false);
  assert.equal(ins.votersOfNames([]).size, 0);
});

test("activity grouped by name: vote count, shown voter names and the first voter id", () => {
  const { early } = fixtures();
  const q = ex.parseExplore({ mode: "activity", kind: "vote", group: "name", q: "cardpop" });
  const res = ins.queryActivity(q);
  assert.equal(res.group, "name");
  const row = res.rows.find((r) => r.name === "cardpop.com");
  assert.ok(row, "grouped row present");
  assert.equal(row.votes, 2);
  assert.deepEqual(row.voterNames.split(",").sort(), ["Shown A", "card_login_b"]);
  assert.equal(row.firstVoterId, early);
});

test("browse chips: one chip per active filter, each link drops only its filter and resets paging", () => {
  const q = browse.parseBrowse({ q: "abc", sets: "1,3", src: "godaddy", min: "10", sort: "votes", page: "4", cursor: "x", direction: "next" });
  const chips = chipsLib.browseChips(q, []);
  assert.deepEqual(chips.map((c) => c.key), ["q", "usd", "src:godaddy", "sets:1", "sets:3"]);
  const dropSet = chips.find((c) => c.key === "sets:1").href;
  const params = new URL(dropSet, "http://x").searchParams;
  assert.equal(params.get("sets"), "3");
  assert.equal(params.get("q"), "abc");
  assert.equal(params.get("sort"), "votes", "sort is kept");
  assert.equal(params.has("page") || params.has("cursor") || params.has("direction"), false);
  const dropQ = new URL(chips.find((c) => c.key === "q").href, "http://x").searchParams;
  assert.equal(dropQ.has("q"), false);
  assert.equal(chipsLib.browseChips(browse.parseBrowse({ sort: "price_asc" }), []).length, 0, "sort alone is not a filter");
});

test("activity chips: the view mode is not a filter, user and round get readable labels", () => {
  const { early, round } = fixtures();
  const q = ex.parseExplore({ mode: "activity", group: "name", kind: "vote", user: String(early), round: String(round), voted: "1" });
  const chips = chipsLib.activityChips(q, [{ id: early, username: "Shown A" }], [{ id: round, title: "cards" }]);
  assert.deepEqual(chips.map((c) => c.key), ["kind", "user", "round", "voted"]);
  assert.ok(chips.find((c) => c.key === "user").label.includes("Shown A"));
  assert.ok(chips.find((c) => c.key === "round").label.includes("cards"));
  const href = new URL(chips.find((c) => c.key === "kind").href, "http://x").searchParams;
  assert.equal(href.get("mode"), "activity");
  assert.equal(href.get("group"), "name", "dropping a filter keeps the view mode");
  assert.equal(href.has("kind"), false);
});
