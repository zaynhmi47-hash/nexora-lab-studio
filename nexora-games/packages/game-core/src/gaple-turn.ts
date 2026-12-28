import {
  chooseGapleBotMove,
  drawGapleUntilPlayable,
  findGapleMoves,
  scoreGapleRound,
  type GapleRoundResult,
  type GapleTile,
} from "./table-games.ts";
import type { GapleSessionSnapshot } from "./game-session-validation.ts";

export type GapleBotTurnResult = {
  applied: boolean;
  snapshot: GapleSessionSnapshot;
};

const resultStatus = (result: GapleRoundResult): GapleSessionSnapshot["status"] =>
  result.winner === "player" ? "player-won" :
    result.winner === "bot" ? "bot-won" : "draw";

/** Resolve the bot's entire Gaple turn as one immutable, replay-safe snapshot. */
export function resolveGapleBotTurn(
  current: GapleSessionSnapshot,
): GapleBotTurnResult {
  if (current.turn !== "bot" || current.status !== "playing") {
    return { applied: false, snapshot: current };
  }

  const leftEnd = current.chain[0]?.a ?? 0;
  const rightEnd = current.chain[current.chain.length - 1]?.b ?? 0;
  const base = {
    ...current,
    selected: null,
    animationKey: current.animationKey + 1,
  };

  const finish = (
    hand: GapleTile[],
    botHand: GapleTile[],
    chain: GapleTile[],
    stock: GapleTile[],
    result: GapleRoundResult,
    message: string,
    motionAction: GapleSessionSnapshot["motionAction"] = "opponent-play",
  ): GapleBotTurnResult => ({
    applied: true,
    snapshot: {
      ...base,
      hand,
      botHand,
      chain,
      stock,
      roundResult: result,
      status: resultStatus(result),
      message,
      motionAction,
    },
  });

  const placeMove = (
    botHand: GapleTile[],
    chain: GapleTile[],
    move: NonNullable<ReturnType<typeof chooseGapleBotMove>>,
  ) => move.side === "left"
    ? [move.oriented, ...chain]
    : [...chain, move.oriented];

  const immediateMove = chooseGapleBotMove(current.botHand, leftEnd, rightEnd);
  if (immediateMove) {
    const nextBotHand = current.botHand.filter((tile) => tile.id !== immediateMove.tile.id);
    const nextChain = placeMove(nextBotHand, current.chain, immediateMove);
    if (nextBotHand.length === 0) {
      return finish(
        current.hand, nextBotHand, nextChain, current.stock,
        scoreGapleRound(current.hand, [], "empty-hand", "bot"),
        "Bot menang. Semua domino bot terpasang.",
      );
    }
    return {
      applied: true,
      snapshot: {
        ...base,
        botHand: nextBotHand,
        chain: nextChain,
        turn: "player",
        message: "Bot memasang domino. Giliran Anda.",
        motionAction: "opponent-play",
      },
    };
  }

  const drawn = drawGapleUntilPlayable(current.botHand, current.stock, leftEnd, rightEnd);
  if (drawn.move) {
    const move = chooseGapleBotMove(drawn.hand, leftEnd, rightEnd);
    if (move) {
      const nextBotHand = drawn.hand.filter((tile) => tile.id !== move.tile.id);
      const nextChain = placeMove(nextBotHand, current.chain, move);
      if (nextBotHand.length === 0) {
        return finish(
          current.hand, nextBotHand, nextChain, drawn.stock,
          scoreGapleRound(current.hand, [], "empty-hand", "bot"),
          `Bot menang setelah mengambil ${drawn.drawn.length} domino dan memasang.`,
        );
      }
      return {
        applied: true,
        snapshot: {
          ...base,
          botHand: nextBotHand,
          stock: drawn.stock,
          chain: nextChain,
          turn: "player",
          message: `Bot mengambil ${drawn.drawn.length} domino hingga menemukan langkah legal, lalu memasangnya. Giliran Anda.`,
          animationKey: current.animationKey + 1,
          motionAction: "opponent-play",
        },
      };
    }
  }

  if (findGapleMoves(current.hand, leftEnd, rightEnd).length === 0) {
    const result = scoreGapleRound(current.hand, drawn.hand, "blocked");
    return finish(
      current.hand, drawn.hand, current.chain, drawn.stock, result,
      `Permainan terkunci. Poin sisa Anda ${result.playerPips}, bot ${result.botPips}. Pemenang: ${result.winner}.`,
      drawn.drawn.length > 0 ? "draw" : "turn",
    );
  }

  return {
    applied: true,
    snapshot: {
      ...base,
      botHand: drawn.hand,
      stock: drawn.stock,
      turn: "player",
      message: drawn.drawn.length > 0
        ? "Bot mengambil hingga stok habis tetapi tidak menemukan langkah. Bot pass; giliran Anda."
        : "Bot tidak memiliki langkah dan stok habis. Bot pass; giliran Anda.",
      motionAction: drawn.drawn.length > 0 ? "draw" : "turn",
    },
  };
}
