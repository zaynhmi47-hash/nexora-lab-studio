import test from "node:test";
import assert from "node:assert/strict";
import { createRemiDeck, createGapleSet } from "../src/table-games.ts";
import { createGameSessionStore } from "../src/session-persistence.ts";
import { createGameSessionLifecycle } from "../src/session-lifecycle.ts";
import { isRemiSessionSnapshot, isGapleSessionSnapshot } from "../src/game-session-validation.ts";
import { resolveRemiBotTurn } from "../src/remi-turn.ts";
import { resolveGapleBotTurn } from "../src/gaple-turn.ts";

function memoryDriver() {
  const data = new Map();
  let failWrites = false;
  return {
    data,
    failWrites(value) { failWrites = value; },
    async getItem(key) { return data.get(key) ?? null; },
    async setItem(key, value) {
      if (failWrites) throw new Error("simulated storage write failure");
      data.set(key, value);
    },
    async removeItem(key) { data.delete(key); },
  };
}

function remiSnapshot() {
  const cards = createRemiDeck(() => 0.5);
  return {
    deck: cards.slice(14), hand: cards.slice(0, 7), botHand: cards.slice(7, 14),
    selected: [], discard: [], tableMelds: [], roundResult: null,
    matchScore: { player: 12, bot: 8 }, roundNumber: 2,
    turn: "bot", phase: "draw", status: "playing",
    message: "Bot sedang berpikir.", animationKey: 4, motionAction: "discard",
  };
}

function gapleSnapshot() {
  const all = createGapleSet(() => 0.5);
  const byId = new Map(all.map((tile) => [tile.id, tile]));
  const chainIds = ["0-0"];
  const botIds = ["0-1", "1-1", "1-2", "2-2", "2-3", "3-3", "3-4"];
  const handIds = ["4-4", "4-5", "5-5", "5-6", "6-6", "0-2", "0-3"];
  const used = new Set([...chainIds, ...botIds, ...handIds]);
  const stockIds = all.map((tile) => tile.id).filter((id) => !used.has(id));
  return {
    stock: stockIds.map((id) => byId.get(id)),
    hand: handIds.map((id) => byId.get(id)),
    botHand: botIds.map((id) => byId.get(id)),
    chain: chainIds.map((id) => byId.get(id)),
    selected: null, turn: "bot", roundResult: null, status: "playing",
    message: "Bot sedang berpikir.", animationKey: 2, motionAction: "turn",
  };
}

test("unified recovery: Remi bot turn survives commit, cold restart, and replay without double scoring", async () => {
  const driver = memoryDriver();
  const store = createGameSessionStore(driver, { now: () => 100 });
  const lifecycle = createGameSessionLifecycle("remi", store, isRemiSessionSnapshot);
  const initial = remiSnapshot();
  assert.equal(isRemiSessionSnapshot(initial), true);
  await lifecycle.hydrate();
  assert.equal(await lifecycle.persist(initial), true);

  const committed = resolveRemiBotTurn(initial);
  assert.equal(committed.applied, true);
  assert.equal(isRemiSessionSnapshot(committed.snapshot), true);
  assert.equal(await lifecycle.persist(committed.snapshot), true);

  const restarted = createGameSessionStore(driver, { now: () => 200 });
  const restored = await restarted.load("remi", isRemiSessionSnapshot);
  assert.equal(restored.status, "restored");
  assert.deepEqual(restored.state, committed.snapshot);
  const replay = resolveRemiBotTurn(restored.state);
  assert.equal(replay.applied, false);
  assert.deepEqual(replay.snapshot.matchScore, committed.snapshot.matchScore);
  assert.equal(isRemiSessionSnapshot(replay.snapshot), true);
});

test("unified recovery: Gaple bot turn restores the committed 28-tile inventory exactly once", async () => {
  const driver = memoryDriver();
  const store = createGameSessionStore(driver, { now: () => 300 });
  const lifecycle = createGameSessionLifecycle("gaple", store, isGapleSessionSnapshot);
  const initial = gapleSnapshot();
  assert.equal(isGapleSessionSnapshot(initial), true);
  await lifecycle.hydrate();
  assert.equal(await lifecycle.persist(initial), true);

  const committed = resolveGapleBotTurn(initial);
  assert.equal(committed.applied, true);
  assert.equal(isGapleSessionSnapshot(committed.snapshot), true);
  assert.equal(await lifecycle.saveOnBackground(committed.snapshot), true);

  const restarted = createGameSessionStore(driver, { now: () => 400 });
  const restored = await restarted.load("gaple", isGapleSessionSnapshot);
  assert.equal(restored.status, "restored");
  assert.deepEqual(restored.state, committed.snapshot);
  const replay = resolveGapleBotTurn(restored.state);
  assert.equal(replay.applied, false);
  assert.deepEqual(replay.snapshot, committed.snapshot);
  assert.equal(isGapleSessionSnapshot(replay.snapshot), true);
});

test("unified recovery: failed checkpoint retains the prior bot-turn snapshot for deterministic replay", async () => {
  const driver = memoryDriver();
  const store = createGameSessionStore(driver, { now: () => 500 });
  const lifecycle = createGameSessionLifecycle("remi", store, isRemiSessionSnapshot);
  const initial = remiSnapshot();
  await lifecycle.hydrate();
  assert.equal(await lifecycle.persist(initial), true);

  const next = resolveRemiBotTurn(initial).snapshot;
  driver.failWrites(true);
  assert.equal(await lifecycle.persist(next), false);
  driver.failWrites(false);

  const coldStore = createGameSessionStore(driver, { now: () => 600 });
  const recovered = await coldStore.load("remi", isRemiSessionSnapshot);
  assert.equal(recovered.status, "restored");
  assert.deepEqual(recovered.state, initial);
  const replayed = resolveRemiBotTurn(recovered.state);
  assert.equal(replayed.applied, true);
  assert.deepEqual(replayed.snapshot, next);
  assert.equal(isRemiSessionSnapshot(replayed.snapshot), true);
});

test("unified recovery: invalid or cross-game envelopes never restore as another game", async () => {
  const driver = memoryDriver();
  const store = createGameSessionStore(driver, { now: () => 700 });
  const remi = remiSnapshot();
  const gaple = gapleSnapshot();
  await store.save("remi", remi);
  await store.save("gaple", gaple);

  assert.equal((await store.load("remi", isRemiSessionSnapshot)).status, "restored");
  assert.equal((await store.load("gaple", isGapleSessionSnapshot)).status, "restored");
  assert.equal((await store.load("remi", isGapleSessionSnapshot)).status, "invalid");
  assert.equal((await store.load("gaple", isRemiSessionSnapshot)).status, "invalid");

  driver.data.set(store.keyFor("gaple"), "{corrupt-json");
  assert.equal((await store.load("gaple", isGapleSessionSnapshot)).status, "invalid");
  assert.equal((await store.load("remi", isRemiSessionSnapshot)).status, "restored");
});

test("unified recovery: retry after a storage failure writes the latest snapshot for each game independently", async () => {
  const driver = memoryDriver();
  const store = createGameSessionStore(driver, { now: () => 800 });
  const remiLife = createGameSessionLifecycle("remi", store, isRemiSessionSnapshot);
  const gapleLife = createGameSessionLifecycle("gaple", store, isGapleSessionSnapshot);
  await Promise.all([remiLife.hydrate(), gapleLife.hydrate()]);
  driver.failWrites(true);
  assert.deepEqual(await Promise.all([
    remiLife.persist(remiSnapshot()), gapleLife.persist(gapleSnapshot()),
  ]), [false, false]);
  driver.failWrites(false);
  const remiNext = remiSnapshot();
  const gapleNext = gapleSnapshot();
  assert.deepEqual(await Promise.all([
    remiLife.persist(remiNext), gapleLife.persist(gapleNext),
  ]), [true, true]);
  assert.deepEqual((await store.load("remi", isRemiSessionSnapshot)).state, remiNext);
  assert.deepEqual((await store.load("gaple", isGapleSessionSnapshot)).state, gapleNext);
});


test("unified recovery: failed Gaple background checkpoint preserves the last 28-tile state and can replay", async () => {
  const driver = memoryDriver();
  const store = createGameSessionStore(driver, { now: () => 900 });
  const lifecycle = createGameSessionLifecycle("gaple", store, isGapleSessionSnapshot);
  const initial = gapleSnapshot();
  await lifecycle.hydrate();
  assert.equal(await lifecycle.persist(initial), true);

  const next = resolveGapleBotTurn(initial).snapshot;
  driver.failWrites(true);
  assert.equal(await lifecycle.saveOnBackground(next), false);
  driver.failWrites(false);

  const coldStore = createGameSessionStore(driver, { now: () => 1000 });
  const restored = await coldStore.load("gaple", isGapleSessionSnapshot);
  assert.equal(restored.status, "restored");
  assert.deepEqual(restored.state, initial);
  const replay = resolveGapleBotTurn(restored.state);
  assert.equal(replay.applied, true);
  assert.deepEqual(replay.snapshot, next);
  assert.equal(isGapleSessionSnapshot(replay.snapshot), true);
});

test("unified recovery: concurrent Remi and Gaple checkpoints remain isolated across cold restart", async () => {
  const driver = memoryDriver();
  const store = createGameSessionStore(driver, { now: (() => { let n = 1000; return () => ++n; })() });
  const remiLife = createGameSessionLifecycle("remi", store, isRemiSessionSnapshot);
  const gapleLife = createGameSessionLifecycle("gaple", store, isGapleSessionSnapshot);
  const remiInitial = remiSnapshot();
  const gapleInitial = gapleSnapshot();
  await Promise.all([remiLife.hydrate(), gapleLife.hydrate()]);
  assert.deepEqual(await Promise.all([
    remiLife.persist(remiInitial), gapleLife.persist(gapleInitial),
  ]), [true, true]);

  const remiNext = resolveRemiBotTurn(remiInitial).snapshot;
  const gapleNext = resolveGapleBotTurn(gapleInitial).snapshot;
  assert.deepEqual(await Promise.all([
    remiLife.persist(remiNext), gapleLife.saveOnBackground(gapleNext),
  ]), [true, true]);

  const coldStore = createGameSessionStore(driver, { now: () => 2000 });
  const [remiRestored, gapleRestored] = await Promise.all([
    coldStore.load("remi", isRemiSessionSnapshot),
    coldStore.load("gaple", isGapleSessionSnapshot),
  ]);
  assert.equal(remiRestored.status, "restored");
  assert.equal(gapleRestored.status, "restored");
  assert.deepEqual(remiRestored.state, remiNext);
  assert.deepEqual(gapleRestored.state, gapleNext);
  assert.equal(resolveRemiBotTurn(remiRestored.state).applied, false);
  assert.equal(resolveGapleBotTurn(gapleRestored.state).applied, false);
});
