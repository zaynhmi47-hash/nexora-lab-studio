import test from "node:test";
import assert from "node:assert/strict";
import { createGameSessionLifecycle } from "../src/session-lifecycle.ts";

const isSnapshot = (value) => typeof value === "object" && value !== null && Number.isInteger(value.revision);

function fakeStore() {
  const saved = new Map();
  const calls = [];
  let loadResult = { status: "missing" };
  let failLoad = false;
  let failSave = false;
  return {
    saved,
    calls,
    setLoadResult(value) { loadResult = value; },
    setFailures({ load = false, save = false } = {}) { failLoad = load; failSave = save; },
    async load(gameId, validator) {
      calls.push(["load", gameId]);
      if (failLoad) throw new Error("read failed");
      if (loadResult.status === "restored" && !validator(loadResult.state)) return { status: "invalid" };
      return loadResult;
    },
    async save(gameId, state) {
      calls.push(["save", gameId, state]);
      if (failSave) throw new Error("write failed");
      saved.set(gameId, structuredClone(state));
    },
  };
}

test("hydration applies a restored snapshot before enabling persistence", async () => {
  const store = fakeStore();
  store.setLoadResult({ status: "restored", state: { revision: 7 }, updatedAt: 10 });
  const lifecycle = createGameSessionLifecycle("remi", store, isSnapshot);
  let applied;
  assert.equal(await lifecycle.persist({ revision: 8 }), false);
  const result = await lifecycle.hydrate((loaded) => {
    if (loaded.status === "restored") applied = loaded.state;
  });
  assert.deepEqual(applied, { revision: 7 });
  assert.equal(result.status, "restored");
  assert.equal(lifecycle.isHydrated(), true);
  assert.equal(await lifecycle.persist({ revision: 8 }), true);
});

test("a rejected loader settles as unavailable and unblocks later saves", async () => {
  const store = fakeStore();
  store.setFailures({ load: true });
  const lifecycle = createGameSessionLifecycle("gaple", store, isSnapshot);
  assert.deepEqual(await lifecycle.hydrate(), { status: "unavailable" });
  assert.equal(lifecycle.isHydrated(), true);
  store.setFailures({});
  assert.equal(await lifecycle.persist({ revision: 1 }), true);
});

test("background checkpoint persists the supplied latest snapshot", async () => {
  const store = fakeStore();
  const lifecycle = createGameSessionLifecycle("remi", store, isSnapshot);
  await lifecycle.hydrate();
  assert.equal(await lifecycle.saveOnBackground({ revision: 11 }), true);
  assert.deepEqual(store.saved.get("remi"), { revision: 11 });
});

test("failed save reports false and a later successful checkpoint recovers", async () => {
  const store = fakeStore();
  const lifecycle = createGameSessionLifecycle("gaple", store, isSnapshot);
  await lifecycle.hydrate();
  store.setFailures({ save: true });
  assert.equal(await lifecycle.persist({ revision: 2 }), false);
  store.setFailures({});
  assert.equal(await lifecycle.persist({ revision: 3 }), true);
  assert.deepEqual(store.saved.get("gaple"), { revision: 3 });
});

test("replacing a session writes a clean reset snapshot over the previous match", async () => {
  const store = fakeStore();
  const lifecycle = createGameSessionLifecycle("remi", store, isSnapshot);
  await lifecycle.hydrate();
  await lifecycle.persist({ revision: 20, score: 450, hand: ["old"] });
  assert.equal(await lifecycle.replace({ revision: 1, score: 0, hand: ["new"] }), true);
  assert.deepEqual(store.saved.get("remi"), { revision: 1, score: 0, hand: ["new"] });
});

test("Remi and Gaple lifecycle coordinators use isolated game keys", async () => {
  const store = fakeStore();
  const remi = createGameSessionLifecycle("remi", store, isSnapshot);
  const gaple = createGameSessionLifecycle("gaple", store, isSnapshot);
  await Promise.all([remi.hydrate(), gaple.hydrate()]);
  await Promise.all([remi.persist({ revision: 1 }), gaple.persist({ revision: 2 })]);
  assert.deepEqual(store.saved.get("remi"), { revision: 1 });
  assert.deepEqual(store.saved.get("gaple"), { revision: 2 });
});
