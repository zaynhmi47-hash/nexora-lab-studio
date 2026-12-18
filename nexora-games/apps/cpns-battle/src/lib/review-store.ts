import AsyncStorage from "@react-native-async-storage/async-storage";
import type { QuestionPerformance } from "@/lib/progress-store";
import { mapQuestionToIndicator } from "@/lib/curriculum-blueprint";

const STORAGE_KEY = "@cpns-battle/review-cards/v1";
export interface ReviewCard {
  questionId: string;
  category: "TWK" | "TIU" | "TKP";
  topic: string;
  subtopic?: string;
  indicatorId?: string;
  indicatorTitle?: string;
  lastScore: number;
  lastReviewedAt: number;
  dueAt: number;
  intervalDays: number;
  repetitions: number;
  reviewCount: number;
  updatedAt: number;
}
export interface ReviewQueueSummary {
  due: number;
  overdue: number;
  upcoming: number;
  total: number;
  weak: number;
}
const DAY = 86400000;
function validCard(value: unknown): value is ReviewCard {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return typeof v.questionId === "string" &&
    (v.category === "TWK" || v.category === "TIU" || v.category === "TKP") &&
    typeof v.topic === "string" && typeof v.lastScore === "number" &&
    typeof v.lastReviewedAt === "number" && typeof v.dueAt === "number" &&
    typeof v.intervalDays === "number" && typeof v.repetitions === "number" &&
    typeof v.reviewCount === "number" && typeof v.updatedAt === "number";
}
export async function getReviewCards(): Promise<ReviewCard[]> {
  try {
    const raw = await AsyncStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter(validCard) : [];
  } catch {
    return [];
  }
}
function nextInterval(score: number, previous: ReviewCard | undefined): { interval: number; repetitions: number } {
  if (score < 40) return { interval: 1, repetitions: 0 };
  if (score < 60) return { interval: 2, repetitions: 0 };
  if (score < 80) return { interval: 3, repetitions: 0 };
  const repetitions = (previous?.repetitions ?? 0) + 1;
  const interval = repetitions <= 1 ? 4 : repetitions === 2 ? 7 : repetitions === 3 ? 14 : 30;
  return { interval, repetitions };
}
export async function recordReviewResults(results: QuestionPerformance[], reviewedAt = Date.now()): Promise<void> {
  if (!results.length) return;
  const cards = await getReviewCards();
  const byId = new Map(cards.map(card => [card.questionId, card]));
  for (const result of results) {
    if (!result.questionId || !Number.isFinite(result.points) || !Number.isFinite(result.maxPoints) || result.maxPoints <= 0) continue;
    const score = Math.max(0, Math.min(100, Math.round(result.points / result.maxPoints * 100)));
    const previous = byId.get(result.questionId);
    const schedule = nextInterval(score, previous);
    const indicator = mapQuestionToIndicator(result);
    byId.set(result.questionId, {
      questionId: result.questionId, category: result.category, topic: result.topic,
      ...(result.subtopic ? { subtopic: result.subtopic } : {}),
      ...(indicator ? { indicatorId: indicator.id, indicatorTitle: indicator.title } : {}),
      lastScore: score, lastReviewedAt: reviewedAt, intervalDays: schedule.interval,
      repetitions: schedule.repetitions, reviewCount: (previous?.reviewCount ?? 0) + 1,
      dueAt: reviewedAt + schedule.interval * DAY, updatedAt: reviewedAt
    });
  }
  await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify([...byId.values()].sort((a,b)=>a.dueAt-b.dueAt)));
}
export async function getReviewQueueSummary(now = Date.now()): Promise<ReviewQueueSummary> {
  const cards = await getReviewCards();
  const dueCards = cards.filter(card => card.dueAt <= now);
  return {
    due: dueCards.length,
    overdue: dueCards.filter(card => card.dueAt < new Date(new Date(now).setHours(0,0,0,0)).getTime()).length,
    upcoming: cards.filter(card => card.dueAt > now).length,
    total: cards.length,
    weak: cards.filter(card => card.lastScore < 60).length
  };
}
