import test from "node:test";
import assert from "node:assert/strict";
import { createGameSessionStore, isSessionEnvelope } from "../src/session-persistence.ts";

const validState = (value) =>
  typeof value === "object" && value !== null &&
  Number.isInteger(value.turn) && value.turn >= 0;

function createMemoryDriver() {
  const data = new Map();
  let failGet = false;
  let failSet = false;
  let failRemove = false;
  const calls = [];
  return {
    calls,
    data,
    setFailures(next) {
      failGet = Boolean(next.get);
      failSet = Boolean(next.set);
      failRemove = Boolean(next.remove);
    },
    async getItem(key) {
      calls.push(["get", key]);
      if (failGet) throw new Error("simulated read failure");
      return data.get(key) ?? null;
    },
    async setItem(key, value) {
      calls.push(["set", key, value]);
      if (failSet) throw new Error("simulated write failure");
      data.set(key, value);
    },
    async removeItem(key) {
      calls.push(["remove", key]);
      if (failRemove) throw new Error("simulated remove failure");
      data.delete(key);
    },
  };
}

test("missing session is distinct from unavailable storage", async () => {
  const driver = createMemoryDriver();
  const store = createGameSessionStore(driver, { now: () => 1234 });
  assert.deepEqual(await store.load("remi", validState), { status: "missing" });
  driver.setFailures({ get: true });
  assert.deepEqual(await store.load("remi", validState), { status: "unavailable" });
});

test("save and load round-trip the versioned envelope", async () => {
  const driver = createMemoryDriver();
  const store = createGameSessionStore(driver, {
    schemaVersion: 3, keyPrefix: "@test/session", now: () => 1234,
  });
  const state = { turn: 9 };
  await store.save("remi", state);
  assert.deepEqual(await store.load("remi", validState), {
    status: "restored", state, updatedAt: 1234,
  });
  assert.equal(store.keyFor("remi"), "@test/session/remi");
});

test("invalid JSON, schema, game ID, timestamp, and state are rejected", async () => {
  const driver = createMemoryDriver();
  const store = createGameSessionStore(driver, { now: () => 1234 });
  const key = store.keyFor("remi");
  const cases = [
    "{broken",
    JSON.stringify({ schemaVersion: 2, gameId: "remi", updatedAt: 1, state: { turn: 1 } }),
    JSON.stringify({ schemaVersion: 1, gameId: "gaple", updatedAt: 1, state: { turn: 1 } }),
    JSON.stringify({ schemaVersion: 1, gameId: "remi", updatedAt: 0, state: { turn: 1 } }),
    JSON.stringify({ schemaVersion: 1, gameId: "remi", updatedAt: Infinity, state: { turn: 1 } }),
    JSON.stringify({ schemaVersion: 1, gameId: "remi", updatedAt: 1, state: { turn: -1 } }),
    JSON.stringify({ schemaVersion: 1, gameId: "remi", updatedAt: 1 }),
  ];
  for (const raw of cases) {
    driver.data.set(key, raw);
    assert.deepEqual(await store.load("remi", validState), { status: "invalid" });
  }
});

test("load catches validator exceptions as invalid stored data", async () => {
  const driver = createMemoryDriver();
  const store = createGameSessionStore(driver, { now: () => 10 });
  await store.save("remi", { turn: 1 });
  assert.deepEqual(await store.load("remi", () => { throw new Error("validator"); }), {
    status: "invalid",
  });
});

test("writes for one game are serialized and preserve call order", async () => {
  const driver = createMemoryDriver();
  const store = createGameSessionStore(driver, { now: (() => { let n = 0; return () => ++n; })() });
  await Promise.all([
    store.save("remi", { turn: 1 }),
    store.save("remi", { turn: 2 }),
    store.save("remi", { turn: 3 }),
  ]);
  assert.deepEqual((await store.load("remi", validState)).state, { turn: 3 });
  assert.deepEqual(driver.calls.filter(([op]) => op === "set").map(([, , raw]) => JSON.parse(raw).state.turn), [1, 2, 3]);
});

test("a failed write rejects but does not block the next queued write", async () => {
  const driver = createMemoryDriver();
  const store = createGameSessionStore(driver, { now: () => 10 });
  driver.setFailures({ set: true });
  await assert.rejects(store.save("remi", { turn: 1 }), /simulated write failure/);
  driver.setFailures({});
  await store.save("remi", { turn: 2 });
  assert.deepEqual((await store.load("remi", validState)).state, { turn: 2 });
});

test("clear waits for pending writes and removes the final value", async () => {
  const driver = createMemoryDriver();
  const store = createGameSessionStore(driver, { now: () => 10 });
  await Promise.all([
    store.save("remi", { turn: 1 }),
    store.save("remi", { turn: 2 }),
    store.clear("remi"),
  ]);
  assert.deepEqual(await store.load("remi", validState), { status: "missing" });
});

test("clear surfaces storage removal failures", async () => {
  const driver = createMemoryDriver();
  const store = createGameSessionStore(driver);
  driver.setFailures({ remove: true });
  await assert.rejects(store.clear("remi"), /simulated remove failure/);
});

test("envelope validator rejects arrays, null, wrong IDs, and invalid state", () => {
  assert.equal(isSessionEnvelope(null, "remi", 1, validState), false);
  assert.equal(isSessionEnvelope([], "remi", 1, validState), false);
  assert.equal(isSessionEnvelope({ schemaVersion: 1, gameId: "wrong", updatedAt: 1, state: { turn: 1 } }, "remi", 1, validState), false);
  assert.equal(isSessionEnvelope({ schemaVersion: 1, gameId: "remi", updatedAt: 1, state: { turn: -1 } }, "remi", 1, validState), false);
});
