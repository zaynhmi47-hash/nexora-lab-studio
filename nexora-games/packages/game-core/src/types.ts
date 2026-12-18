
export type GameStatus =
  | "idle"
  | "loading"
  | "ready"
  | "playing"
  | "paused"
  | "completed"
  | "failed";

export type GameMode =
  | "practice"
  | "challenge"
  | "timed"
  | "multiplayer";

export interface GameConfig {
  id: string;
  name: string;
  version: string;
  mode: GameMode;
  durationSeconds?: number;
}

export interface GameSession {
  sessionId: string;
  gameId: string;
  userId: string;
  status: GameStatus;
  score: number;
  currentLevel: number;
  correctAnswers: number;
  wrongAnswers: number;
  startedAt: number | null;
  completedAt: number | null;
}

export interface QuestionOption {
  id: string;
  text: string;
}

export interface GameQuestion {
  id: string;
  category: string;
  difficulty: "easy" | "medium" | "hard";
  question: string;
  options: QuestionOption[];
  correctOptionId: string;
  explanation: string;
  points: number;
}

export interface AnswerResult {
  questionId: string;
  selectedOptionId: string;
  isCorrect: boolean;
  earnedPoints: number;
  answeredAt: number;
}