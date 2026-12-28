export type RemiCard = {
  rank: string;
  suit: string;
  color: string;
  id: string;
};

const REMI_SUITS = [
  { suit: "♠", color: "#172333" },
  { suit: "♥", color: "#D94A62" },
  { suit: "♦", color: "#D94A62" },
  { suit: "♣", color: "#172333" },
] as const;

const REMI_RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"] as const;
const RANK_VALUE: Record<string, number> = Object.fromEntries(
  REMI_RANKS.map((rank, index) => [rank, index + 1]),
);

export function createRemiDeck(random: () => number = Math.random): RemiCard[] {
  const deck = REMI_SUITS.flatMap((item) =>
    REMI_RANKS.map((rank) => ({
      rank,
      suit: item.suit,
      color: item.color,
      id: rank + item.suit,
    })),
  );

  for (let index = deck.length - 1; index > 0; index -= 1) {
    const swapIndex = Math.floor(random() * (index + 1));
    [deck[index], deck[swapIndex]] = [deck[swapIndex], deck[index]];
  }

  return deck;
}

export type RemiMeldResult =
  | { valid: true; kind: "set" | "run" }
  | { valid: false; reason: string };

export function validateRemiMeld(cards: RemiCard[]): RemiMeldResult {
  if (cards.length < 3 || cards.length > 13) {
    return { valid: false, reason: "Meld harus terdiri dari minimal 3 kartu." };
  }

  if (new Set(cards.map((card) => card.id)).size !== cards.length) {
    return { valid: false, reason: "Kartu yang sama tidak boleh digunakan dua kali." };
  }

  const sameRank = cards.every((card) => card.rank === cards[0].rank);
  if (sameRank && cards.length <= 4 && new Set(cards.map((card) => card.suit)).size === cards.length) {
    return { valid: true, kind: "set" };
  }

  const sameSuit = cards.every((card) => card.suit === cards[0].suit);
  const values = cards.map((card) => RANK_VALUE[card.rank]).sort((a, b) => a - b);
  const isRun = sameSuit && values.every((value, index) =>
    index === 0 || value === values[index - 1] + 1,
  );

  if (isRun) return { valid: true, kind: "run" };
  return { valid: false, reason: "Kombinasi harus berupa set satu angka atau run berurutan dengan jenis sama." };
}

export type GapleTile = { a: number; b: number; id: string };

export function createGapleSet(random: () => number = Math.random): GapleTile[] {
  const tiles: GapleTile[] = [];
  for (let a = 0; a <= 6; a += 1) {
    for (let b = a; b <= 6; b += 1) {
      tiles.push({ a, b, id: a + "-" + b });
    }
  }

  for (let index = tiles.length - 1; index > 0; index -= 1) {
    const swapIndex = Math.floor(random() * (index + 1));
    [tiles[index], tiles[swapIndex]] = [tiles[swapIndex], tiles[index]];
  }
  return tiles;
}

export type GapleSide = "left" | "right";
export type GaplePlacement = { valid: true; tile: GapleTile } | { valid: false; reason: string };

export function resolveGaplePlacement(
  tile: GapleTile,
  side: GapleSide,
  leftEnd: number,
  rightEnd: number,
): GaplePlacement {
  if (side === "left") {
    if (tile.b === leftEnd) return { valid: true, tile };
    if (tile.a === leftEnd) return { valid: true, tile: { ...tile, a: tile.b, b: tile.a } };
  } else {
    if (tile.a === rightEnd) return { valid: true, tile };
    if (tile.b === rightEnd) return { valid: true, tile: { ...tile, a: tile.b, b: tile.a } };
  }

  return { valid: false, reason: "Angka domino tidak cocok dengan ujung yang dipilih." };
}

export function countGaplePips(tiles: GapleTile[]): number {
  return tiles.reduce((total, tile) => total + tile.a + tile.b, 0);
}

export function findGapleMove(
  hand: GapleTile[],
  leftEnd: number,
  rightEnd: number,
): { tile: GapleTile; side: GapleSide; oriented: GapleTile } | null {
  const playable = hand
    .flatMap((tile) => (["left", "right"] as const).map((side) => {
      const result = resolveGaplePlacement(tile, side, leftEnd, rightEnd);
      return result.valid ? { tile, side, oriented: result.tile } : null;
    }))
    .filter((move): move is { tile: GapleTile; side: GapleSide; oriented: GapleTile } => move !== null);

  playable.sort((a, b) => countGaplePips([b.tile]) - countGaplePips([a.tile]));
  return playable[0] ?? null;
}

export function resolveGapleBlockedWinner(
  playerHand: GapleTile[],
  botHand: GapleTile[],
): "player" | "bot" | "draw" {
  const playerPoints = countGaplePips(playerHand);
  const botPoints = countGaplePips(botHand);
  if (playerPoints < botPoints) return "player";
  if (botPoints < playerPoints) return "bot";
  return "draw";
}


/** Gin-style deadwood values: Ace=1, number cards=pip value, J/Q/K=10. */
export function getRemiCardPoints(card: RemiCard): number {
  if (card.rank === "A") return 1;
  if (["J", "Q", "K"].includes(card.rank)) return 10;
  return Number(card.rank);
}

export type RemiMeld = { id: string; kind: "set" | "run"; cards: RemiCard[] };

export type RemiMeldPlacement =
  | { valid: true; meld: RemiMeld; remainingHand: RemiCard[] }
  | { valid: false; reason: string };

/** Atomically validates and removes a selected meld from a hand. */
export function placeRemiMeld(
  hand: RemiCard[],
  selectedIds: string[],
  existingMelds: RemiMeld[] = [],
): RemiMeldPlacement {
  if (new Set(selectedIds).size !== selectedIds.length || selectedIds.length < 3) {
    return { valid: false, reason: "Pilih minimal tiga kartu yang berbeda." };
  }
  const handIds = hand.map((card) => card.id);
  if (new Set(handIds).size !== handIds.length) {
    return { valid: false, reason: "Tangan berisi identitas kartu duplikat." };
  }
  const tableIds = existingMelds.flatMap((meld) => meld.cards.map((card) => card.id));
  if (new Set(tableIds).size !== tableIds.length ||
      handIds.some((id) => tableIds.includes(id))) {
    return { valid: false, reason: "Inventaris kartu pada meja tidak konsisten." };
  }
  if (!selectedIds.every((id) => handIds.includes(id))) {
    return { valid: false, reason: "Kartu pilihan tidak tersedia di tangan." };
  }
  const cards = selectedIds.map((id) => hand.find((card) => card.id === id)!);
  const validation = validateRemiMeld(cards);
  if (!validation.valid) return validation;
  const meld: RemiMeld = {
    id: cards.map((card) => card.id).sort().join("|"),
    kind: validation.kind,
    cards,
  };
  return {
    valid: true,
    meld,
    remainingHand: hand.filter((card) => !selectedIds.includes(card.id)),
  };
}

/** Adds one completed round result without mutating the prior match score. */
export function addRemiRoundScore(
  current: { player: number; bot: number },
  result: RemiRoundResult,
): { player: number; bot: number } {
  return {
    player: current.player + result.playerScore,
    bot: current.bot + result.botScore,
  };
}
export type RemiBotDecision = {
  discard: RemiCard;
  takeDiscardPile: boolean;
  melds: RemiMeld[];
  deadwood: number;
};

function combinations<T>(items: T[], size: number): T[][] {
  const result: T[][] = [];
  const visit = (start: number, chosen: T[]) => {
    if (chosen.length === size) {
      result.push(chosen);
      return;
    }
    for (let index = start; index <= items.length - (size - chosen.length); index += 1) {
      visit(index + 1, [...chosen, items[index]]);
    }
  };
  visit(0, []);
  return result;
}

/** Finds a deterministic, non-overlapping meld plan that maximizes covered cards. */
export function findRemiMelds(hand: RemiCard[]): RemiMeld[] {
  const candidates: RemiMeld[] = [];
  for (let size = 3; size <= Math.min(13, hand.length); size += 1) {
    for (const cards of combinations(hand, size)) {
      const validation = validateRemiMeld(cards);
      if (validation.valid) {
        candidates.push({
          id: cards.map((card) => card.id).sort().join("|"),
          kind: validation.kind,
          cards,
        });
      }
    }
  }

  candidates.sort((a, b) =>
    b.cards.length - a.cards.length ||
    b.cards.reduce((sum, card) => sum + getRemiCardPoints(card), 0) -
      a.cards.reduce((sum, card) => sum + getRemiCardPoints(card), 0),
  );

  const used = new Set<string>();
  const selected: RemiMeld[] = [];
  for (const meld of candidates) {
    if (meld.cards.some((card) => used.has(card.id))) continue;
    selected.push(meld);
    meld.cards.forEach((card) => used.add(card.id));
  }
  return selected;
}

export function getRemiDeadwood(hand: RemiCard[], melds = findRemiMelds(hand)): number {
  const meldCardIds = new Set(melds.flatMap((meld) => meld.cards.map((card) => card.id)));
  return hand.reduce(
    (total, card) => total + (meldCardIds.has(card.id) ? 0 : getRemiCardPoints(card)),
    0,
  );
}

function remiPotential(hand: RemiCard[]): number {
  const melds = findRemiMelds(hand);
  const covered = melds.reduce((sum, meld) => sum + meld.cards.length, 0);
  const deadwood = getRemiDeadwood(hand, melds);
  const ranks = hand.map((card) => RANK_VALUE[card.rank]);
  let nearRunPairs = 0;
  for (let i = 0; i < hand.length; i += 1) {
    for (let j = i + 1; j < hand.length; j += 1) {
      if (hand[i].suit === hand[j].suit && Math.abs(ranks[i] - ranks[j]) <= 2) {
        nearRunPairs += 1;
      }
      if (hand[i].rank === hand[j].rank && hand[i].suit !== hand[j].suit) {
        nearRunPairs += 1;
      }
    }
  }
  return covered * 20 - deadwood + nearRunPairs * 2;
}

/** Chooses a discard by maximizing meld coverage and minimizing deadwood. */
export function chooseRemiBotDiscard(hand: RemiCard[]): RemiCard | null {
  if (!hand.length) return null;
  return hand
    .map((card) => ({
      card,
      score: remiPotential(hand.filter((item) => item.id !== card.id)),
    }))
    .sort((a, b) => b.score - a.score || getRemiCardPoints(b.card) - getRemiCardPoints(a.card))[0].card;
}

/** Take the visible discard only when it improves the bot's hand potential. */
export function chooseRemiBotDraw(
  hand: RemiCard[],
  discardTop: RemiCard | null,
): "discard" | "stock" {
  if (!discardTop) return "stock";
  return remiPotential([...hand, discardTop]) > remiPotential(hand) ? "discard" : "stock";
}

export type RemiRoundResult = {
  winner: "player" | "bot" | "draw";
  playerDeadwood: number;
  botDeadwood: number;
  playerScore: number;
  botScore: number;
};

/** Local 7-card practice scoring: lowest deadwood wins; a zero-deadwood hand gets a 25-point bonus. */
export function scoreRemiRound(
  playerHand: RemiCard[],
  botHand: RemiCard[],
): RemiRoundResult {
  const playerDeadwood = getRemiDeadwood(playerHand);
  const botDeadwood = getRemiDeadwood(botHand);
  if (playerDeadwood === botDeadwood) {
    return { winner: "draw", playerDeadwood, botDeadwood, playerScore: 0, botScore: 0 };
  }
  const playerWins = playerDeadwood < botDeadwood;
  const margin = Math.abs(playerDeadwood - botDeadwood);
  const bonus = playerWins ? (playerDeadwood === 0 ? 25 : 0) : (botDeadwood === 0 ? 25 : 0);
  return {
    winner: playerWins ? "player" : "bot",
    playerDeadwood,
    botDeadwood,
    playerScore: playerWins ? margin + bonus : 0,
    botScore: playerWins ? 0 : margin + bonus,
  };
}


export type GapleMove = {
  tile: GapleTile;
  side: GapleSide;
  oriented: GapleTile;
};

export function findGapleMoves(
  hand: GapleTile[],
  leftEnd: number,
  rightEnd: number,
): GapleMove[] {
  const moves: GapleMove[] = [];
  for (const tile of hand) {
    for (const side of ["left", "right"] as const) {
      const result = resolveGaplePlacement(tile, side, leftEnd, rightEnd);
      if (result.valid) moves.push({ tile, side, oriented: result.tile });
    }
  }
  return moves;
}

/** Selects the highest double as the opening tile; otherwise the highest pip total. */
export function selectGapleOpening(
  playerHand: GapleTile[],
  botHand: GapleTile[],
): {
  tile: GapleTile;
  firstTurn: "player" | "bot";
  playerHand: GapleTile[];
  botHand: GapleTile[];
} {
  const all = [
    ...playerHand.map((tile) => ({ tile, owner: "player" as const })),
    ...botHand.map((tile) => ({ tile, owner: "bot" as const })),
  ];
  all.sort((a, b) => {
    const aDouble = a.tile.a === a.tile.b ? 1 : 0;
    const bDouble = b.tile.a === b.tile.b ? 1 : 0;
    return bDouble - aDouble ||
      countGaplePips([b.tile]) - countGaplePips([a.tile]);
  });
  const opening = all[0];
  return {
    tile: opening.tile,
    firstTurn: opening.owner,
    playerHand: playerHand.filter((tile) => tile.id !== opening.tile.id),
    botHand: botHand.filter((tile) => tile.id !== opening.tile.id),
  };
}

/** Draws repeatedly until a legal placement exists or the stock is exhausted. */
export function drawGapleUntilPlayable(
  hand: GapleTile[],
  stock: GapleTile[],
  leftEnd: number,
  rightEnd: number,
): { hand: GapleTile[]; stock: GapleTile[]; drawn: GapleTile[]; move: GapleMove | null } {
  let nextHand = [...hand];
  let nextStock = [...stock];
  const drawn: GapleTile[] = [];
  let move = findGapleMoves(nextHand, leftEnd, rightEnd)[0] ?? null;

  while (!move && nextStock.length > 0) {
    const tile = nextStock[0];
    nextStock = nextStock.slice(1);
    nextHand = [...nextHand, tile];
    drawn.push(tile);
    move = findGapleMoves(nextHand, leftEnd, rightEnd)[0] ?? null;
  }

  return { hand: nextHand, stock: nextStock, drawn, move };
}

/** Prefer doubles and high-value tiles, while retaining control of likely future endpoints. */
export function chooseGapleBotMove(
  hand: GapleTile[],
  leftEnd: number,
  rightEnd: number,
): GapleMove | null {
  const moves = findGapleMoves(hand, leftEnd, rightEnd);
  if (!moves.length) return null;

  const endpointFrequency = new Map<number, number>();
  for (const tile of hand) {
    endpointFrequency.set(tile.a, (endpointFrequency.get(tile.a) ?? 0) + 1);
    endpointFrequency.set(tile.b, (endpointFrequency.get(tile.b) ?? 0) + 1);
  }

  return moves.sort((a, b) => {
    const score = (move: GapleMove) => {
      const remaining = hand.filter((tile) => tile.id !== move.tile.id);
      const control = (endpointFrequency.get(move.oriented.a) ?? 0) +
        (endpointFrequency.get(move.oriented.b) ?? 0);
      const remainingPips = countGaplePips(remaining);
      return (move.tile.a === move.tile.b ? 5 : 0) +
        countGaplePips([move.tile]) * 2 + control * 3 - remainingPips * 0.05;
    };
    return score(b) - score(a);
  })[0];
}

export type GapleRoundResult = {
  winner: "player" | "bot" | "draw";
  playerPips: number;
  botPips: number;
  pointsAwarded: number;
  reason: "empty-hand" | "blocked";
};

export function scoreGapleRound(
  playerHand: GapleTile[],
  botHand: GapleTile[],
  reason: GapleRoundResult["reason"],
  winner?: "player" | "bot" | "draw",
): GapleRoundResult {
  const playerPips = countGaplePips(playerHand);
  const botPips = countGaplePips(botHand);
  const resolvedWinner = winner ?? (
    playerPips < botPips ? "player" : botPips < playerPips ? "bot" : "draw"
  );
  const pointsAwarded = resolvedWinner === "player"
    ? Math.max(0, botPips - playerPips)
    : resolvedWinner === "bot"
      ? Math.max(0, playerPips - botPips)
      : 0;
  return { winner: resolvedWinner, playerPips, botPips, pointsAwarded, reason };
}

/** A player may pass only when no legal move exists and the stock is empty. */
export function canGaplePass(
  hand: GapleTile[],
  stock: GapleTile[],
  leftEnd: number,
  rightEnd: number,
): boolean {
  return stock.length === 0 && findGapleMoves(hand, leftEnd, rightEnd).length === 0;
}
