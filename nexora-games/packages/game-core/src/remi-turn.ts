import {
  addRemiRoundScore,
  chooseRemiBotDiscard,
  chooseRemiBotDraw,
  getRemiDeadwood,
  scoreRemiRound,
  type RemiCard,
} from "./table-games.ts";
import type { RemiSessionSnapshot } from "./game-session-validation.ts";

export type RemiBotTurnResult = {
  applied: boolean;
  snapshot: RemiSessionSnapshot;
};

/**
 * Resolves one complete bot turn as a pure snapshot transition.
 * The returned snapshot is idempotent: resolving it again is a no-op because
 * the turn has already moved to the player or the round has ended.
 */
export function resolveRemiBotTurn(
  current: RemiSessionSnapshot,
): RemiBotTurnResult {
  if (current.turn !== "bot" || current.status !== "playing") {
    return { applied: false, snapshot: current };
  }

  const finish = (
    playerHand: RemiCard[],
    botHand: RemiCard[],
    message: string,
    motionAction: RemiSessionSnapshot["motionAction"] = "opponent-play",
  ): RemiBotTurnResult => {
    const roundResult = scoreRemiRound(playerHand, botHand);
    return {
      applied: true,
      snapshot: {
        ...current,
        botHand,
        roundResult,
        matchScore: addRemiRoundScore(current.matchScore, roundResult),
        selected: [],
        phase: "draw",
        status: "round-ended",
        message,
        animationKey: current.animationKey + 1,
        motionAction,
      },
    };
  };

  if (current.deck.length === 0) {
    return finish(
      current.hand,
      current.botHand,
      "Tumpukan habis. Skor deadwood menentukan hasil ronde.",
    );
  }

  const discardTop = current.discard[0] ?? null;
  const takeDiscard = Boolean(discardTop) &&
    chooseRemiBotDraw(current.botHand, discardTop!) === "discard";
  const drawnCard = takeDiscard ? discardTop! : current.deck[0];
  const nextBotHand = [...current.botHand, drawnCard];
  const nextDeck = takeDiscard ? current.deck : current.deck.slice(1);
  const nextDiscard = takeDiscard ? current.discard.slice(1) : current.discard;
  const discardedCard = chooseRemiBotDiscard(nextBotHand);

  if (!discardedCard) {
    return finish(
      current.hand,
      current.botHand,
      "Bot tidak memiliki kartu untuk melanjutkan. Ronde selesai.",
    );
  }

  const remainingBot = nextBotHand.filter((card) => card.id !== discardedCard.id);
  const roundResult = getRemiDeadwood(remainingBot) === 0
    ? scoreRemiRound(current.hand, remainingBot)
    : null;

  return {
    applied: true,
    snapshot: {
      ...current,
      botHand: remainingBot,
      deck: nextDeck,
      discard: [discardedCard, ...nextDiscard],
      selected: [],
      turn: roundResult ? current.turn : "player",
      phase: "draw",
      status: roundResult ? "round-ended" : "playing",
      roundResult,
      matchScore: roundResult
        ? addRemiRoundScore(current.matchScore, roundResult)
        : current.matchScore,
      message: roundResult
        ? "Bot menyelesaikan seluruh kartu dalam kombinasi."
        : takeDiscard
          ? "Bot mengambil kartu buangan dan membuang satu kartu. Giliran Anda."
          : "Bot mengambil dari tumpukan dan membuang satu kartu. Giliran Anda.",
      animationKey: current.animationKey + 1,
      motionAction: "opponent-play",
    },
  };
}
