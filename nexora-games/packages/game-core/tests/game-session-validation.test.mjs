import test from "node:test";
import assert from "node:assert/strict";
import { createGapleSet, createRemiDeck } from "../src/table-games.ts";
import { isGapleSessionSnapshot, isRemiSessionSnapshot } from "../src/game-session-validation.ts";

const remiSnapshot = () => ({
  deck: createRemiDeck(() => 0.5).slice(14),
  hand: createRemiDeck(() => 0.5).slice(0, 7),
  botHand: createRemiDeck(() => 0.5).slice(7, 14),
  selected: [],
  discard: [],
  tableMelds: [],
  roundResult: null,
  matchScore: { player: 0, bot: 0 },
  roundNumber: 1,
  turn: "player",
  phase: "draw",
  status: "playing",
  message: "Giliran Anda.",
  animationKey: 0,
  motionAction: "deal",
});

const gapleSnapshot = () => {
  const tiles = createGapleSet(() => 0.5);
  return {
    stock: tiles.slice(14),
    hand: tiles.slice(0, 7),
    botHand: tiles.slice(7, 14),
    chain: [tiles[0]],
    selected: null,
    turn: "player",
    roundResult: null,
    status: "playing",
    message: "Giliran Anda.",
    animationKey: 0,
    motionAction: "deal",
  };
};

test("Remi accepts a complete canonical 52-card snapshot", () => {
  assert.equal(isRemiSessionSnapshot(remiSnapshot()), true);
});

test("Remi rejects missing, duplicate, and malformed cards", () => {
  const missing = remiSnapshot();
  missing.deck.pop();
  assert.equal(isRemiSessionSnapshot(missing), false);

  const duplicate = remiSnapshot();
  duplicate.deck[0] = { ...duplicate.hand[0] };
  assert.equal(isRemiSessionSnapshot(duplicate), false);

  const malformed = remiSnapshot();
  malformed.hand[0] = { ...malformed.hand[0], color: "#FFFFFF" };
  assert.equal(isRemiSessionSnapshot(malformed), false);
});

test("Remi rejects selected IDs outside the player's hand", () => {
  const snapshot = remiSnapshot();
  snapshot.selected = ["not-a-card"];
  assert.equal(isRemiSessionSnapshot(snapshot), false);
});

test("Remi rejects malformed meld identity and invalid meld combinations", () => {
  const snapshot = remiSnapshot();
  const cards = [
    { rank: "2", suit: "♠", color: "#172333", id: "2♠" },
    { rank: "4", suit: "♠", color: "#172333", id: "4♠" },
    { rank: "6", suit: "♠", color: "#172333", id: "6♠" },
  ];
  snapshot.deck = snapshot.deck.filter((card) => !cards.some((item) => item.id === card.id));
  snapshot.tableMelds = [{ id: cards.map((card) => card.id).sort().join("|"), kind: "run", cards }];
  assert.equal(isRemiSessionSnapshot(snapshot), false);
});

test("Remi requires round result and status to agree", () => {
  const snapshot = remiSnapshot();
  snapshot.status = "round-ended";
  assert.equal(isRemiSessionSnapshot(snapshot), false);
});

test("Gaple accepts a complete canonical 28-tile snapshot", () => {
  assert.equal(isGapleSessionSnapshot(gapleSnapshot()), true);
});

test("Gaple rejects missing, duplicate, and out-of-range tiles", () => {
  const missing = gapleSnapshot();
  missing.stock.pop();
  assert.equal(isGapleSessionSnapshot(missing), false);

  const duplicate = gapleSnapshot();
  duplicate.stock[0] = { ...duplicate.hand[0] };
  assert.equal(isGapleSessionSnapshot(duplicate), false);

  const invalid = gapleSnapshot();
  invalid.hand[0] = { a: 7, b: 7, id: "7-7" };
  assert.equal(isGapleSessionSnapshot(invalid), false);
});

test("Gaple rejects a selected tile that is not in the player's hand", () => {
  const snapshot = gapleSnapshot();
  snapshot.selected = "missing-tile";
  assert.equal(isGapleSessionSnapshot(snapshot), false);
});

test("Gaple rejects a disconnected domino chain", () => {
  const snapshot = gapleSnapshot();
  snapshot.chain = [
    { a: 0, b: 1, id: "0-1" },
    { a: 2, b: 3, id: "2-3" },
  ];
  assert.equal(isGapleSessionSnapshot(snapshot), false);
});

test("Gaple rejects a result whose status or remaining pip totals disagree", () => {
  const snapshot = gapleSnapshot();
  snapshot.status = "player-won";
  snapshot.roundResult = {
    winner: "bot", playerPips: 0, botPips: 0, pointsAwarded: 0, reason: "blocked",
  };
  assert.equal(isGapleSessionSnapshot(snapshot), false);
});
