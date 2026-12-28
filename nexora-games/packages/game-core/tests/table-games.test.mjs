import test from "node:test";
import assert from "node:assert/strict";
import {
  canGaplePass,
  chooseGapleBotMove,
  countGaplePips,
  addRemiRoundScore,
  chooseRemiBotDiscard,
  chooseRemiBotDraw,
  createGapleSet,
  createRemiDeck,
  drawGapleUntilPlayable,
  findGapleMoves,
  findRemiMelds,
  placeRemiMeld,
  getRemiCardPoints,
  getRemiDeadwood,
  resolveGaplePlacement,
  scoreGapleRound,
  scoreRemiRound,
  selectGapleOpening,
  validateRemiMeld,
} from "../src/table-games.ts";

const tile = (a, b) => ({ a, b, id: `${Math.min(a, b)}-${Math.max(a, b)}` });
const card = (rank, suit) => ({
  rank, suit, color: suit === "♥" || suit === "♦" ? "#D94A62" : "#172333",
  id: rank + suit,
});

test("Remi deck contains 52 unique cards", () => {
  const deck = createRemiDeck(() => 0.5);
  assert.equal(deck.length, 52);
  assert.equal(new Set(deck.map((item) => item.id)).size, 52);
});

test("Remi validates sets and same-suit consecutive runs", () => {
  assert.deepEqual(validateRemiMeld([card("8", "♠"), card("8", "♥"), card("8", "♦")]), {
    valid: true, kind: "set",
  });
  assert.deepEqual(validateRemiMeld([card("4", "♣"), card("5", "♣"), card("6", "♣")]), {
    valid: true, kind: "run",
  });
  assert.equal(validateRemiMeld([card("8", "♠"), card("8", "♠"), card("8", "♦")]).valid, false);
  assert.equal(validateRemiMeld([card("Q", "♥"), card("K", "♥"), card("A", "♥")]).valid, false);
  assert.equal(validateRemiMeld([card("A", "♥"), card("2", "♥"), card("3", "♥")]).valid, true);
});

test("Remi scoring values Ace, number cards, and face cards", () => {
  assert.equal(getRemiCardPoints(card("A", "♠")), 1);
  assert.equal(getRemiCardPoints(card("9", "♠")), 9);
  assert.equal(getRemiCardPoints(card("K", "♠")), 10);
});

test("Remi meld planning never reuses a card and deadwood excludes meld cards", () => {
  const hand = [
    card("3", "♠"), card("3", "♥"), card("3", "♦"),
    card("7", "♣"), card("8", "♣"), card("9", "♣"),
    card("K", "♠"),
  ];
  const melds = findRemiMelds(hand);
  const ids = melds.flatMap((meld) => meld.cards.map((item) => item.id));
  assert.equal(new Set(ids).size, ids.length);
  assert.equal(ids.length, 6);
  assert.equal(getRemiDeadwood(hand, melds), 10);
});

test("Remi round scoring awards the Gin-style zero-deadwood bonus", () => {
  const player = [card("4", "♠"), card("4", "♥"), card("4", "♦")];
  const bot = [card("5", "♠"), card("8", "♥")];
  const result = scoreRemiRound(player, bot);
  assert.equal(result.winner, "player");
  assert.equal(result.playerDeadwood, 0);
  assert.equal(result.playerScore, 38);
  assert.equal(scoreRemiRound(bot, bot).winner, "draw");
});


test("Remi bot discards isolated deadwood and takes a discard that completes a run", () => {
  const suited = [card("4", "♠"), card("5", "♠"), card("6", "♠"), card("K", "♦")];
  assert.equal(chooseRemiBotDiscard(suited)?.id, "K♦");
  assert.equal(chooseRemiBotDraw(suited.slice(0, 2), card("6", "♠")), "discard");
  assert.equal(chooseRemiBotDraw(suited.slice(0, 2), card("K", "♦")), "stock");
});

test("Gaple set contains all 28 unique double-six tiles", () => {
  const set = createGapleSet(() => 0.5);
  assert.equal(set.length, 28);
  assert.equal(new Set(set.map((item) => item.id)).size, 28);
  assert.equal(countGaplePips(set), 168);
});

test("Gaple opening selects the highest double and removes it from its owner", () => {
  const player = [tile(6, 6), tile(5, 5), tile(1, 4)];
  const bot = [tile(0, 6), tile(3, 3), tile(2, 5)];
  const opening = selectGapleOpening(player, bot);
  assert.equal(opening.tile.id, "6-6");
  assert.equal(opening.firstTurn, "player");
  assert.equal(opening.playerHand.some((item) => item.id === "6-6"), false);
  assert.equal(opening.botHand.length, bot.length);
});

test("Gaple opening falls back to the highest pip tile when no double exists", () => {
  const opening = selectGapleOpening([tile(1, 6), tile(0, 4)], [tile(3, 5), tile(2, 4)]);
  assert.equal(opening.tile.id, "3-5");
  assert.equal(opening.firstTurn, "bot");
});

test("Gaple placement orients tiles correctly on both ends and rejects illegal moves", () => {
  const left = resolveGaplePlacement(tile(2, 4), "left", 4, 6);
  const right = resolveGaplePlacement(tile(6, 1), "right", 4, 6);
  assert.equal(left.valid, true);
  if (left.valid) assert.deepEqual([left.tile.a, left.tile.b], [4, 2]);
  assert.equal(right.valid, true);
  if (right.valid) assert.deepEqual([right.tile.a, right.tile.b], [6, 1]);
  assert.equal(resolveGaplePlacement(tile(1, 2), "left", 4, 6).valid, false);
});

test("Gaple draw continues until the first playable tile or stock exhaustion", () => {
  const hand = [tile(1, 2)];
  const stock = [tile(0, 0), tile(3, 4), tile(5, 6)];
  const result = drawGapleUntilPlayable(hand, stock, 4, 5);
  assert.equal(result.drawn.length, 2);
  assert.equal(result.move?.tile.id, "3-4");
  assert.equal(result.stock.length, 1);
  const exhausted = drawGapleUntilPlayable(hand, [tile(0, 0)], 4, 5);
  assert.equal(exhausted.move, null);
  assert.equal(exhausted.stock.length, 0);
});

test("Gaple pass is legal only with no playable tile and an empty stock", () => {
  assert.equal(canGaplePass([tile(1, 2)], [], 4, 5), true);
  assert.equal(canGaplePass([tile(4, 2)], [], 4, 5), false);
  assert.equal(canGaplePass([tile(1, 2)], [tile(0, 0)], 4, 5), false);
});

test("Gaple bot always selects a legal move", () => {
  const hand = [tile(1, 2), tile(4, 6), tile(5, 5)];
  const move = chooseGapleBotMove(hand, 4, 6);
  assert.ok(move);
  assert.ok(findGapleMoves(hand, 4, 6).some((candidate) =>
    candidate.tile.id === move.tile.id && candidate.side === move.side));
});


test("Gaple completes deterministic full rounds without losing or duplicating tiles", () => {
  for (let seed = 1; seed <= 25; seed += 1) {
    let state = seed;
    const random = () => {
      state = (state * 48271) % 2147483647;
      return (state - 1) / 2147483646;
    };
    const shuffled = createGapleSet(random);
    const opening = selectGapleOpening(shuffled.slice(0, 7), shuffled.slice(7, 14));
    let player = opening.playerHand;
    let bot = opening.botHand;
    let stock = shuffled.slice(14);
    let chain = [opening.tile];
    let turn = opening.firstTurn;
    let passes = 0;
    let ended = false;

    for (let step = 0; step < 250 && !ended; step += 1) {
      const left = chain[0].a;
      const right = chain[chain.length - 1].b;
      const active = turn === "player" ? player : bot;
      const drawn = drawGapleUntilPlayable(active, stock, left, right);
      stock = drawn.stock;
      if (turn === "player") player = drawn.hand;
      else bot = drawn.hand;

      const move = turn === "bot"
        ? chooseGapleBotMove(drawn.hand, left, right)
        : drawn.move;
      if (move) {
        const nextHand = drawn.hand.filter((item) => item.id !== move.tile.id);
        if (turn === "player") player = nextHand;
        else bot = nextHand;
        chain = move.side === "left"
          ? [move.oriented, ...chain]
          : [...chain, move.oriented];
        passes = 0;
        if (nextHand.length === 0) ended = true;
      } else {
        passes += 1;
        if (passes >= 2) ended = true;
      }

      const allIds = [...player, ...bot, ...stock, ...chain].map((item) => item.id);
      assert.equal(allIds.length, 28, `seed ${seed}, step ${step}: tile count`);
      assert.equal(new Set(allIds).size, 28, `seed ${seed}, step ${step}: unique tile identity`);
      turn = turn === "player" ? "bot" : "player";
    }

    assert.equal(ended, true, `seed ${seed}: round should finish`);
  }
});

test("Gaple round scoring handles blocked wins, ties, and empty-hand wins", () => {
  const blockedPlayer = scoreGapleRound([tile(0, 1)], [tile(3, 3)], "blocked");
  assert.equal(blockedPlayer.winner, "player");
  assert.equal(blockedPlayer.pointsAwarded, 5);
  const tie = scoreGapleRound([tile(1, 2)], [tile(0, 3)], "blocked");
  assert.equal(tie.winner, "draw");
  assert.equal(tie.pointsAwarded, 0);
  const emptyHand = scoreGapleRound([], [tile(6, 6)], "empty-hand", "player");
  assert.equal(emptyHand.winner, "player");
  assert.equal(emptyHand.pointsAwarded, 12);
});



test("Remi meld placement atomically removes only selected cards and preserves inventory", async () => {
  const { isRemiSessionSnapshot } = await import("../src/game-session-validation.ts");
  const fullDeck = createRemiDeck(() => 0.41);
  const hand = [card("3", "♠"), card("3", "♥"), card("3", "♦"), card("K", "♣")];
  const handIds = new Set(hand.map((item) => item.id));
  const unassigned = fullDeck.filter((item) => !handIds.has(item.id));
  const botHand = unassigned.slice(0, 7);
  const remainingDeck = unassigned.slice(7);
  const placement = placeRemiMeld(hand, ["3♠", "3♥", "3♦"]);
  assert.equal(placement.valid, true);
  if (!placement.valid) return;
  assert.deepEqual(placement.remainingHand.map((item) => item.id), ["K♣"]);
  assert.equal(placement.meld.kind, "set");
  const snapshot = {
    deck: remainingDeck,
    hand: placement.remainingHand,
    botHand,
    selected: [],
    discard: [],
    tableMelds: [placement.meld],
    roundResult: null,
    matchScore: { player: 0, bot: 0 },
    roundNumber: 1,
    turn: "player",
    phase: "discard",
    status: "playing",
    message: "Meld diletakkan",
    animationKey: 1,
    motionAction: "draw",
  };
  assert.equal(isRemiSessionSnapshot(snapshot), true);
  const inventory = [...snapshot.deck, ...snapshot.hand, ...snapshot.botHand, ...snapshot.discard,
    ...snapshot.tableMelds.flatMap((meld) => meld.cards)];
  assert.equal(inventory.length, 52);
  assert.equal(new Set(inventory.map((item) => item.id)).size, 52);
});

test("Remi meld placement rejects duplicate, missing, invalid, and already-tabled cards", () => {
  const hand = [card("3", "♠"), card("3", "♥"), card("3", "♦"), card("K", "♣")];
  assert.equal(placeRemiMeld(hand, ["3♠", "3♠", "3♦"]).valid, false);
  assert.equal(placeRemiMeld(hand, ["3♠", "3♥", "missing"]).valid, false);
  assert.equal(placeRemiMeld(hand, ["3♠", "3♥", "K♣"]).valid, false);
  const existing = [{ id: "3♠|3♥|3♦", kind: "set", cards: hand.slice(0, 3) }];
  assert.equal(placeRemiMeld(hand, ["3♠", "3♥", "3♦"], existing).valid, false);
  assert.equal(placeRemiMeld(hand, ["3♠", "3♥", "3♦"], [
    { ...existing[0], cards: [...existing[0].cards, existing[0].cards[0]] },
  ]).valid, false);
});

test("Remi cumulative match score is immutable and consistent across rounds", () => {
  const first = scoreRemiRound(
    [card("4", "♠"), card("4", "♥"), card("4", "♦")],
    [card("5", "♠"), card("8", "♥")],
  );
  const second = scoreRemiRound(
    [card("K", "♠"), card("K", "♥"), card("K", "♦")],
    [card("2", "♠"), card("9", "♥")],
  );
  const initial = { player: 0, bot: 0 };
  const afterFirst = addRemiRoundScore(initial, first);
  const afterSecond = addRemiRoundScore(afterFirst, second);
  assert.deepEqual(initial, { player: 0, bot: 0 });
  assert.deepEqual(afterFirst, { player: 38, bot: 0 });
  assert.deepEqual(afterSecond, { player: 74, bot: 0 });
  assert.deepEqual(addRemiRoundScore(afterSecond, scoreRemiRound([], [])), afterSecond);
});

test("Remi completes deterministic full rounds with an intact 52-card inventory", async () => {
  const { isRemiSessionSnapshot } = await import("../src/game-session-validation.ts");

  for (let seed = 1; seed <= 12; seed += 1) {
    let randomState = seed;
    const random = () => {
      randomState = (randomState * 48271) % 2147483647;
      return (randomState - 1) / 2147483646;
    };
    const shuffled = createRemiDeck(random);
    let deck = shuffled.slice(14);
    let hand = shuffled.slice(0, 7);
    let botHand = shuffled.slice(7, 14);
    let discard = [];
    let turn = "player";
    let roundResult = null;
    let status = "playing";
    let matchScore = { player: 0, bot: 0 };
    let animationKey = 0;
    let steps = 0;

    const assertSnapshot = () => {
      const snapshot = {
        deck, hand, botHand, selected: [], discard, tableMelds: [], roundResult,
        matchScore, roundNumber: 1, turn, phase: "draw", status,
        message: "Simulation QA", animationKey, motionAction: "draw",
      };
      assert.equal(isRemiSessionSnapshot(snapshot), true, `seed ${seed}, step ${steps}: valid session snapshot`);
      const ids = [...deck, ...hand, ...botHand, ...discard].map((item) => item.id);
      assert.equal(ids.length, 52, `seed ${seed}, step ${steps}: card inventory size`);
      assert.equal(new Set(ids).size, 52, `seed ${seed}, step ${steps}: unique card identity`);
    };

    assertSnapshot();
    while (status === "playing" && steps < 100) {
      if (deck.length === 0) {
        roundResult = scoreRemiRound(hand, botHand);
        matchScore = {
          player: matchScore.player + roundResult.playerScore,
          bot: matchScore.bot + roundResult.botScore,
        };
        status = "round-ended";
        assertSnapshot();
        break;
      }

      if (turn === "player") {
        hand = [...hand, deck[0]];
        deck = deck.slice(1);
        const discarded = chooseRemiBotDiscard(hand);
        assert.ok(discarded, `seed ${seed}: player must have a discard`);
        hand = hand.filter((item) => item.id !== discarded.id);
        discard = [discarded, ...discard];
        turn = "bot";
      } else {
        const top = discard[0] ?? null;
        const takeDiscard = Boolean(top) && chooseRemiBotDraw(botHand, top) === "discard";
        const drawn = takeDiscard ? top : deck[0];
        botHand = [...botHand, drawn];
        if (takeDiscard) discard = discard.slice(1);
        else deck = deck.slice(1);
        const discarded = chooseRemiBotDiscard(botHand);
        assert.ok(discarded, `seed ${seed}: bot must have a discard`);
        botHand = botHand.filter((item) => item.id !== discarded.id);
        discard = [discarded, ...discard];
        if (getRemiDeadwood(botHand) === 0) {
          roundResult = scoreRemiRound(hand, botHand);
          matchScore = {
            player: matchScore.player + roundResult.playerScore,
            bot: matchScore.bot + roundResult.botScore,
          };
          status = "round-ended";
        } else {
          turn = "player";
        }
      }

      steps += 1;
      animationKey += 1;
      assertSnapshot();
    }

    assert.equal(status, "round-ended", `seed ${seed}: round must terminate`);
    assert.ok(roundResult);
    assert.equal(roundResult.playerScore > 0 && roundResult.botScore > 0, false);
    assert.equal(steps <= 100, true);

    const nextRoundDeck = createRemiDeck(random);
    const nextRound = {
      deck: nextRoundDeck.slice(14),
      hand: nextRoundDeck.slice(0, 7),
      botHand: nextRoundDeck.slice(7, 14),
      selected: [], discard: [], tableMelds: [], roundResult: null,
      matchScore, roundNumber: 2, turn: "player", phase: "draw",
      status: "playing", message: "Ronde berikutnya", animationKey: animationKey + 1,
      motionAction: "deal",
    };
    assert.equal(isRemiSessionSnapshot(nextRound), true, `seed ${seed}: next round snapshot`);
    assert.equal(isRemiSessionSnapshot({
      ...nextRound, matchScore: { player: 0, bot: 0 }, roundNumber: 1,
    }), true, `seed ${seed}: reset match snapshot`);
  }
});
