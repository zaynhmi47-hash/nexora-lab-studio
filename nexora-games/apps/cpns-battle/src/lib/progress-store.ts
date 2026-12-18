import AsyncStorage from "@react-native-async-storage/async-storage";
import type { ExamCategory } from "@/data/questions";

const STORAGE_KEY = "@cpns-battle/progress/v1";

export interface PracticeAttempt {
  id: string;
  category: ExamCategory | "CAMPURAN";
  totalQuestions: number;
  topScoreAnswers: number;
  points: number;
  maxPoints: number;
  completedAt: number;
}

export interface PracticeSummary {
  attempts: number;
  questionsAnswered: number;
  topScoreAnswers: number;
  points: number;
  maxPoints: number;
  accuracy: number;
  recentAttempts: PracticeAttempt[];
}

async function readAttempts(): Promise<PracticeAttempt[]> {
  try {
    const raw = await AsyncStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed as PracticeAttempt[] : [];
  } catch {
    return [];
  }
}

export async function savePracticeAttempt(
  attempt: Omit<PracticeAttempt, "id" | "completedAt">
): Promise<void> {
  const attempts = await readAttempts();
  const next: PracticeAttempt = {
    ...attempt,
    id: `attempt_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
    completedAt: Date.now()
  };
  await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify([next, ...attempts].slice(0, 100)));
}

export async function getPracticeSummary(): Promise<PracticeSummary> {
  const attempts = await readAttempts();
  const questionsAnswered = attempts.reduce((sum, item) => sum + item.totalQuestions, 0);
  const topScoreAnswers = attempts.reduce((sum, item) => sum + item.topScoreAnswers, 0);
  const points = attempts.reduce((sum, item) => sum + item.points, 0);
  const maxPoints = attempts.reduce((sum, item) => sum + item.maxPoints, 0);

  return {
    attempts: attempts.length,
    questionsAnswered,
    topScoreAnswers,
    points,
    maxPoints,
    accuracy: questionsAnswered ? Math.round(topScoreAnswers / questionsAnswered * 100) : 0,
    recentAttempts: attempts.slice(0, 8)
  };
}
