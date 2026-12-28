import test from "node:test";
import assert from "node:assert/strict";
import { createRemiDeck } from "../src/table-games.ts";
import { isRemiSessionSnapshot } from "../src/game-session-validation.ts";
import { resolveRemiBotTurn } from "../src/remi-turn.ts";

const snapshot = () => {
  const cards = createRemiDeck(() => 0.5);
  return {
    deck: cards.slice(14),
    hand: cards.slice(0, 7),
    botHand: cards.slice(7, 14),
    selected: [],
    discard: [],
    tableMelds: [],
    roundResult: null,
    matchScore: { player: 12, bot: 8 },
    roundNumber: 2,
    turn: "bot",
    phase: "draw",
    status: "playing",
    message: "Bot sedang berpikir.",
    animationKey: 4,
    motionAction: "discard",
  };
};

test("Remi bot turn commits one complete valid snapshot", () => {
  const current = snapshot();
  const result = resolveRemiBotTurn(current);
  assert.equal(result.applied, true);
  assert.equal(result.snapshot.turn, "player");
  assert.equal(result.snapshot.botHand.length, 7);
  assert.equal(result.snapshot.deck.length + result.snapshot.discard.length, 38);
  assert.equal(result.snapshot.animationKey, current.animationKey + 1);
  assert.equal(isRemiSessionSnapshot(result.snapshot), true);
  assert.equal(isRemiSessionSnapshot(current), true);
});

test("replaying a committed Remi bot snapshot is idempotent", () => {
  const first = resolveRemiBotTurn(snapshot());
  const replay = resolveRemiBotTurn(first.snapshot);
  assert.equal(first.applied, true);
  assert.equal(replay.applied, false);
  assert.deepEqual(replay.snapshot, first.snapshot);
});

test("empty stock ends the bot turn and awards match score only once", () => {
  const current = snapshot();
  const cards = [...current.deck, ...current.discard];
  current.deck = [];
  current.discard = cards;
  const result = resolveRemiBotTurn(current);
  assert.equal(result.applied, true);
  assert.equal(result.snapshot.status, "round-ended");
  assert.ok(result.snapshot.roundResult);
  assert.equal(
    result.snapshot.matchScore.player,
    current.matchScore.player + result.snapshot.roundResult.playerScore,
  );
  assert.equal(
    result.snapshot.matchScore.bot,
    current.matchScore.bot + result.snapshot.roundResult.botScore,
  );
  assert.equal(isRemiSessionSnapshot(result.snapshot), true);
  const replay = resolveRemiBotTurn(result.snapshot);
  assert.equal(replay.applied, false);
  assert.deepEqual(replay.snapshot.matchScore, result.snapshot.matchScore);
});

test("non-bot and ended snapshots are left untouched", () => {
  const current = snapshot();
  current.turn = "player";
  const result = resolveRemiBotTurn(current);
  assert.equal(result.applied, false);
  assert.equal(result.snapshot, current);
});
