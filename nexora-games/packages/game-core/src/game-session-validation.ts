import { validateRemiMeld, type RemiCard, type RemiMeld, type RemiRoundResult, type GapleTile, type GapleRoundResult } from "./table-games.ts";

export type RemiSessionSnapshot = {
  deck: RemiCard[];
  hand: RemiCard[];
  botHand: RemiCard[];
  selected: string[];
  discard: RemiCard[];
  tableMelds: RemiMeld[];
  roundResult: RemiRoundResult | null;
  matchScore: { player: number; bot: number };
  roundNumber: number;
  turn: "player" | "bot";
  phase: "draw" | "discard";
  status: "playing" | "round-ended";
  message: string;
  animationKey: number;
  motionAction: "deal" | "draw" | "discard" | "opponent-play";
};

export type GapleSessionSnapshot = {
  stock: GapleTile[];
  hand: GapleTile[];
  botHand: GapleTile[];
  chain: GapleTile[];
  selected: string | null;
  turn: "player" | "bot";
  roundResult: GapleRoundResult | null;
  status: "playing" | "player-won" | "bot-won" | "draw";
  message: string;
  animationKey: number;
  motionAction: "deal" | "draw" | "player-play" | "opponent-play" | "turn";
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const REMI_SUITS = ["♠", "♥", "♦", "♣"];
const REMI_RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"];

function isRemiCard(value: unknown): value is RemiCard {
  if (!isRecord(value) || typeof value.rank !== "string" || typeof value.suit !== "string" ||
      typeof value.color !== "string" || typeof value.id !== "string") return false;
  if (!REMI_RANKS.includes(value.rank) || !REMI_SUITS.includes(value.suit)) return false;
  const expectedColor = ["♥", "♦"].includes(value.suit) ? "#D94A62" : "#172333";
  return value.id === value.rank + value.suit && value.color === expectedColor;
}

export function isRemiSessionSnapshot(value: unknown): value is RemiSessionSnapshot {
  if (!isRecord(value) || !Array.isArray(value.deck) || !Array.isArray(value.hand) ||
      !Array.isArray(value.botHand) || !Array.isArray(value.selected) ||
      !Array.isArray(value.discard) || !Array.isArray(value.tableMelds)) return false;
  if (![...value.deck, ...value.hand, ...value.botHand, ...value.discard].every(isRemiCard)) return false;
  if (!value.tableMelds.every((meld: unknown) => {
    if (!isRecord(meld) || !Array.isArray(meld.cards) || !meld.cards.every(isRemiCard)) return false;
    const cards = meld.cards as RemiCard[];
    const ids = cards.map((card) => card.id);
    const validation = validateRemiMeld(cards);
    return (meld.kind === "set" || meld.kind === "run") && validation.valid &&
      validation.kind === meld.kind && typeof meld.id === "string" &&
      meld.id === [...ids].sort().join("|") && new Set(ids).size === ids.length;
  })) return false;
  const allCards = [
    ...value.deck, ...value.hand, ...value.botHand, ...value.discard,
    ...value.tableMelds.flatMap((meld: RemiMeld) => meld.cards),
  ] as RemiCard[];
  const allIds = allCards.map((card) => card.id);
  if (allIds.length !== 52 || new Set(allIds).size !== 52) return false;
  if (!value.selected.every((id: unknown) =>
    typeof id === "string" && value.hand.some((card: RemiCard) => card.id === id))) return false;
  if (!isRecord(value.matchScore) || !Number.isInteger(value.matchScore.player) ||
      !Number.isInteger(value.matchScore.bot) || (value.matchScore.player as number) < 0 ||
      (value.matchScore.bot as number) < 0) return false;
  if (!Number.isInteger(value.roundNumber) || (value.roundNumber as number) < 1 ||
      !Number.isInteger(value.animationKey) || (value.animationKey as number) < 0) return false;
  if (value.roundResult !== null) {
    if (!isRecord(value.roundResult) ||
        !["player", "bot", "draw"].includes(String(value.roundResult.winner)) ||
        ![value.roundResult.playerDeadwood, value.roundResult.botDeadwood,
          value.roundResult.playerScore, value.roundResult.botScore].every(Number.isFinite) ||
        [value.roundResult.playerDeadwood, value.roundResult.botDeadwood,
          value.roundResult.playerScore, value.roundResult.botScore].some((score) => (score as number) < 0)) return false;
  }
  return (value.turn === "player" || value.turn === "bot") &&
    (value.phase === "draw" || value.phase === "discard") &&
    (value.status === "playing" || value.status === "round-ended") &&
    (value.status === "round-ended") === (value.roundResult !== null) &&
    typeof value.message === "string" &&
    ["deal", "draw", "discard", "opponent-play"].includes(String(value.motionAction));
}

function isGapleTile(value: unknown): value is GapleTile {
  if (!isRecord(value) || !Number.isInteger(value.a) || !Number.isInteger(value.b) ||
      (value.a as number) < 0 || (value.a as number) > 6 ||
      (value.b as number) < 0 || (value.b as number) > 6 ||
      typeof value.id !== "string") return false;
  return value.id === `${Math.min(value.a as number, value.b as number)}-${Math.max(value.a as number, value.b as number)}`;
}

export function isGapleSessionSnapshot(value: unknown): value is GapleSessionSnapshot {
  if (!isRecord(value) || !Array.isArray(value.stock) || !Array.isArray(value.hand) ||
      !Array.isArray(value.botHand) || !Array.isArray(value.chain)) return false;
  const allTiles = [...value.stock, ...value.hand, ...value.botHand, ...value.chain];
  if (!allTiles.every(isGapleTile)) return false;
  const ids = (allTiles as GapleTile[]).map((tile) => tile.id);
  if (ids.length !== 28 || new Set(ids).size !== 28 || value.chain.length < 1) return false;
  const chain = value.chain as GapleTile[];
  if (chain.some((tile, index) => index > 0 && chain[index - 1].b !== tile.a)) return false;
  if (value.selected !== null &&
      (typeof value.selected !== "string" || !value.hand.some((tile: GapleTile) => tile.id === value.selected))) return false;
  if (!Number.isInteger(value.animationKey) || (value.animationKey as number) < 0) return false;
  if (value.roundResult !== null) {
    if (!isRecord(value.roundResult) ||
        !["player", "bot", "draw"].includes(String(value.roundResult.winner)) ||
        !["empty-hand", "blocked"].includes(String(value.roundResult.reason)) ||
        ![value.roundResult.playerPips, value.roundResult.botPips, value.roundResult.pointsAwarded].every(Number.isFinite) ||
        [value.roundResult.playerPips, value.roundResult.botPips, value.roundResult.pointsAwarded].some((score) => (score as number) < 0)) return false;
    const playerPips = (value.hand as GapleTile[]).reduce((sum, tile) => sum + tile.a + tile.b, 0);
    const botPips = (value.botHand as GapleTile[]).reduce((sum, tile) => sum + tile.a + tile.b, 0);
    if (value.roundResult.playerPips !== playerPips || value.roundResult.botPips !== botPips) return false;
  }
  const result = value.roundResult as Record<string, unknown> | null;
  if (result) {
    const playerPips = (value.hand as GapleTile[]).reduce((sum, tile) => sum + tile.a + tile.b, 0);
    const botPips = (value.botHand as GapleTile[]).reduce((sum, tile) => sum + tile.a + tile.b, 0);
    const expectedWinner = result.reason === "empty-hand"
      ? playerPips === 0 ? "player" : botPips === 0 ? "bot" : null
      : playerPips < botPips ? "player" : botPips < playerPips ? "bot" : "draw";
    const expectedPoints = result.winner === "player"
      ? Math.max(0, botPips - playerPips)
      : result.winner === "bot" ? Math.max(0, playerPips - botPips) : 0;
    if (result.winner !== expectedWinner || result.pointsAwarded !== expectedPoints) return false;
  }
  return (value.turn === "player" || value.turn === "bot") &&
    ["playing", "player-won", "bot-won", "draw"].includes(String(value.status)) &&
    (value.status === "playing") === (result === null) &&
    (value.status === "player-won" ? result?.winner === "player" :
      value.status === "bot-won" ? result?.winner === "bot" :
        value.status === "draw" ? result?.winner === "draw" : true) &&
    typeof value.message === "string" &&
    ["deal", "draw", "player-play", "opponent-play", "turn"].includes(String(value.motionAction));
}
