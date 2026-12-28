
import type {
  GameConfig,
  GameSession,
  GameStatus,
} from "./types.ts";

export function createGameSession(
  config: GameConfig,
  userId: string,
): GameSession {
  return {
    sessionId: createSessionId(),
    gameId: config.id,
    userId,
    status: "ready",
    score: 0,
    currentLevel: 1,
    correctAnswers: 0,
    wrongAnswers: 0,
    startedAt: null,
    completedAt: null,
  };
}

export function updateGameStatus(
  session: GameSession,
  status: GameStatus,
): GameSession {
  if (session.status === "completed" ||
      session.status === "failed") {
    throw new Error("Game session already finished.");
  }

  if (status === "playing" && session.startedAt === null) {
    return {
      ...session,
      status,
      startedAt: Date.now(),
    };
  }

  return {
    ...session,
    status,
  };
}

export function finishGameSession(
  session: GameSession,
): GameSession {
  return {
    ...session,
    status: "completed",
    completedAt: Date.now(),
  };
}

function createSessionId(): string {
  return `game_${Date.now()}_${Math.random()
    .toString(36)
    .slice(2, 10)}`;
}