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
  if (cards.length < 3 || cards.length > 4) {
    return { valid: false, reason: "Meld harus terdiri dari 3 atau 4 kartu." };
  }

  if (new Set(cards.map((card) => card.id)).size !== cards.length) {
    return { valid: false, reason: "Kartu yang sama tidak boleh digunakan dua kali." };
  }

  const sameRank = cards.every((card) => card.rank === cards[0].rank);
  if (sameRank && new Set(cards.map((card) => card.suit)).size === cards.length) {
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
