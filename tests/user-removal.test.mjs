import { test } from "node:test";
import assert from "node:assert/strict";

// Admin user removal: self, last admin, users with history are refused; a clean user is deleted.
const j = globalThis.__dvJiti;
const { getSqlite } = await j.import("@/db");
const { removeUser, userRemovalInfo } = await j.import("@/lib/user-removal");
const db = getSqlite();

const mk = (name, role = "voter") => Number(db.prepare("INSERT INTO users (username, password_hash, role, created_at) VALUES (?, 'x', ?, 1)").run(name, role).lastInsertRowid);
const exists = (id) => !!db.prepare("SELECT 1 FROM users WHERE id = ?").get(id);

test("an admin cannot remove themselves", () => {
  const a = mk("rm_admin_a", "admin");
  const b = mk("rm_admin_b", "admin");
  assert.equal(removeUser(a, a).reason, "self");
  assert.ok(exists(a));
  assert.deepEqual(removeUser(b, a), { ok: true }); // another admin is fine while a remains
  assert.ok(!exists(b));
});

test("the last admin cannot be removed", () => {
  db.prepare("UPDATE users SET role = 'voter' WHERE role = 'admin'").run();
  const only = mk("rm_only_admin", "admin");
  const other = mk("rm_voter_acting");
  assert.equal(removeUser(only, other).reason, "lastAdmin"); // acting id differs (stale session)
  assert.ok(exists(only));
  assert.equal(userRemovalInfo(only).isLastAdmin, true);
});

test("a user with votes, views or assignments is refused and nothing is deleted", () => {
  const admin = mk("rm_admin_c", "admin");
  const round = Number(db.prepare("INSERT INTO rounds (title, status, created_at) VALUES ('r', 'open', 1)").run().lastInsertRowid);
  const dom = Number(db.prepare("INSERT INTO domains (round_id, position, name) VALUES (?, 1, 'x.com')").run(round).lastInsertRowid);
  const viewer = mk("rm_viewer");
  db.prepare("INSERT INTO views (round_id, domain_id, user_id, viewed_at) VALUES (?, ?, ?, 1)").run(round, dom, viewer);
  const voter = mk("rm_voted");
  db.prepare("INSERT INTO votes (round_id, domain_id, user_id, created_at) VALUES (?, ?, ?, 1)").run(round, dom, voter);
  const assigned = mk("rm_assigned");
  db.prepare("INSERT INTO round_assignees (round_id, user_id) VALUES (?, ?)").run(round, assigned);
  for (const [id, key] of [[viewer, "views"], [voter, "votes"], [assigned, "assignments"]]) {
    assert.equal(removeUser(id, admin).reason, "hasData");
    assert.ok(exists(id));
    assert.equal(userRemovalInfo(id)[key], 1);
  }
  assert.equal(db.prepare("SELECT COUNT(*) n FROM votes WHERE user_id = ?").get(voter).n, 1);
  assert.equal(db.prepare("SELECT COUNT(*) n FROM views WHERE user_id = ?").get(viewer).n, 1);
  assert.equal(db.prepare("SELECT COUNT(*) n FROM round_assignees WHERE user_id = ?").get(assigned).n, 1);
});

test("a clean user is deleted; unknown id reports gone", () => {
  const admin = mk("rm_admin_d", "admin");
  const clean = mk("rm_clean");
  assert.deepEqual(removeUser(clean, admin), { ok: true });
  assert.ok(!exists(clean));
  assert.equal(removeUser(clean, admin).reason, "gone");
  assert.equal(removeUser(Number.NaN, admin).reason, "gone");
});
