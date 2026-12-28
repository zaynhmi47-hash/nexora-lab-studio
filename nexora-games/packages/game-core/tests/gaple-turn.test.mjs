import test from "node:test";
import assert from "node:assert/strict";
import { createGapleSet } from "../src/table-games.ts";
import { isGapleSessionSnapshot } from "../src/game-session-validation.ts";
import { resolveGapleBotTurn } from "../src/gaple-turn.ts";

const makeSnapshot = ({ chainIds, botIds, handIds, stockIds, turn = "bot" }) => {
  const all = createGapleSet(() => 0.5);
  const byId = new Map(all.map((tile) => [tile.id, tile]));
  const chain = chainIds.map((id) => byId.get(id));
  const botHand = botIds.map((id) => byId.get(id));
  const hand = handIds.map((id) => byId.get(id));
  const stock = stockIds.map((id) => byId.get(id));
  const assigned = [...chainIds, ...botIds, ...handIds, ...stockIds];
  assert.equal(new Set(assigned).size, 28, "fixture must allocate every tile exactly once");
  assert.equal(assigned.length, 28);
  return {
    stock, hand, botHand, chain, selected: null, turn,
    roundResult: null, status: "playing", message: "Bot sedang berpikir.",
    animationKey: 2, motionAction: "turn",
  };
};

const allIds = createGapleSet(() => 0.5).map((tile) => tile.id);
const except = (...ids) => allIds.filter((id) => !ids.includes(id));

test("Gaple bot turn commits one legal placement as a complete snapshot", () => {
  const current = makeSnapshot({
    chainIds: ["0-0"],
    botIds: ["0-1", "1-1", "1-2", "2-2", "2-3", "3-3", "3-4"],
    handIds: ["4-4", "4-5", "5-5", "5-6", "6-6", "0-2", "0-3"],
    stockIds: except("0-0", "0-1", "1-1", "1-2", "2-2", "2-3", "3-3", "3-4", "4-4", "4-5", "5-5", "5-6", "6-6", "0-2", "0-3"),
  });
  const result = resolveGapleBotTurn(current);
  assert.equal(result.applied, true);
  assert.equal(result.snapshot.turn, "player");
  assert.equal(result.snapshot.botHand.length, 6);
  assert.equal(result.snapshot.chain.length, 2);
  assert.equal(result.snapshot.animationKey, current.animationKey + 1);
  assert.equal(isGapleSessionSnapshot(result.snapshot), true);
});

test("Gaple bot draws through stock until it can play, then commits once", () => {
  const current = makeSnapshot({
    chainIds: ["5-6"],
    botIds: ["0-0", "0-1", "1-1", "1-2", "2-2", "2-3", "3-3"],
    handIds: ["0-2", "0-3", "0-4", "1-3", "1-4", "2-4", "3-4"],
    stockIds: except("5-6", "0-0", "0-1", "1-1", "1-2", "2-2", "2-3", "3-3", "0-2", "0-3", "0-4", "1-3", "1-4", "2-4", "3-4"),
  });
  const result = resolveGapleBotTurn(current);
  assert.equal(result.applied, true);
  assert.equal(result.snapshot.turn, "player");
  assert.ok(result.snapshot.stock.length < current.stock.length);
  assert.equal(isGapleSessionSnapshot(result.snapshot), true);
});

test("Gaple blocked round scores from the final hands and restores a valid snapshot", () => {
  const chainIds = [
    "0-1", "1-1", "1-2", "0-2", "0-0", "0-3", "1-3",
    "1-4", "0-4", "0-5", "1-5", "1-6", "0-6",
  ];
  const current = makeSnapshot({
    chainIds,
    botIds: ["2-2", "2-3", "2-4", "2-5", "2-6", "3-3", "3-4"],
    handIds: ["3-5", "3-6", "4-4", "4-5", "4-6", "5-5", "5-6", "6-6"],
    stockIds: [],
  });
  current.chain = [
    { a: 0, b: 1, id: "0-1" },
    { a: 1, b: 1, id: "1-1" },
    { a: 1, b: 2, id: "1-2" },
    { a: 2, b: 0, id: "0-2" },
    { a: 0, b: 0, id: "0-0" },
    { a: 0, b: 3, id: "0-3" },
    { a: 3, b: 1, id: "1-3" },
    { a: 1, b: 4, id: "1-4" },
    { a: 4, b: 0, id: "0-4" },
    { a: 0, b: 5, id: "0-5" },
    { a: 5, b: 1, id: "1-5" },
    { a: 1, b: 6, id: "1-6" },
    { a: 6, b: 0, id: "0-6" },
  ];
  const result = resolveGapleBotTurn(current);
  assert.equal(result.applied, true);
  assert.notEqual(result.snapshot.status, "playing");
  assert.equal(result.snapshot.roundResult?.reason, "blocked");
  assert.equal(result.snapshot.roundResult?.winner, "player");
  assert.equal(isGapleSessionSnapshot(result.snapshot), true);
});

test("replaying a committed Gaple bot snapshot is a no-op", () => {
  const current = makeSnapshot({
    chainIds: ["0-0"],
    botIds: ["0-1", "1-1", "1-2", "2-2", "2-3", "3-3", "3-4"],
    handIds: ["4-4", "4-5", "5-5", "5-6", "6-6", "0-2", "0-3"],
    stockIds: except("0-0", "0-1", "1-1", "1-2", "2-2", "2-3", "3-3", "3-4", "4-4", "4-5", "5-5", "5-6", "6-6", "0-2", "0-3"),
  });
  const first = resolveGapleBotTurn(current);
  const replay = resolveGapleBotTurn(first.snapshot);
  assert.equal(first.applied, true);
  assert.equal(replay.applied, false);
  assert.deepEqual(replay.snapshot, first.snapshot);
});

test("Gaple bot empty-hand result uses consistent winner and pip totals", () => {
  const current = makeSnapshot({
    chainIds: ["0-0"],
    botIds: ["0-1"],
    handIds: ["1-1", "1-2", "2-2", "2-3", "3-3", "3-4", "4-4"],
    stockIds: except("0-0", "0-1", "1-1", "1-2", "2-2", "2-3", "3-3", "3-4", "4-4"),
  });
  const result = resolveGapleBotTurn(current);
  assert.equal(result.snapshot.status, "bot-won");
  assert.equal(result.snapshot.roundResult?.winner, "bot");
  assert.equal(result.snapshot.roundResult?.playerPips, result.snapshot.hand.reduce((sum, tile) => sum + tile.a + tile.b, 0));
  assert.equal(isGapleSessionSnapshot(result.snapshot), true);
});

test("non-bot and finished Gaple snapshots remain unchanged", () => {
  const current = makeSnapshot({
    chainIds: ["0-0"],
    botIds: ["0-1", "1-1", "1-2", "2-2", "2-3", "3-3", "3-4"],
    handIds: ["4-4", "4-5", "5-5", "5-6", "6-6", "0-2", "0-3"],
    stockIds: except("0-0", "0-1", "1-1", "1-2", "2-2", "2-3", "3-3", "3-4", "4-4", "4-5", "5-5", "5-6", "6-6", "0-2", "0-3"),
    turn: "player",
  });
  const result = resolveGapleBotTurn(current);
  assert.equal(result.applied, false);
  assert.equal(result.snapshot, current);
});
