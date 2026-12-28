
import type {
  AnswerResult,
  GameQuestion,
} from "./types.ts";

export function evaluateAnswer(
  question: GameQuestion,
  selectedOptionId: string,
): AnswerResult {
  const isCorrect =
    question.correctOptionId === selectedOptionId;

  return {
    questionId: question.id,
    selectedOptionId,
    isCorrect,
    earnedPoints: isCorrect ? question.points : 0,
    answeredAt: Date.now(),
  };
}

export function calculateAccuracy(
  correct: number,
  wrong: number,
): number {
  const total = correct + wrong;

  if (total === 0) return 0;

  return Math.round((correct / total) * 100);
}

export function addScore(
  currentScore: number,
  earnedPoints: number,
): number {
  return Math.max(0, currentScore + earnedPoints);
}