import type { PracticeQuestion, ExamCategory } from "@/data/questions";
import type { PerformanceMetric } from "@/lib/progress-store";
import { shuffleQuestions } from "@/lib/question-bank";

export type ExamSelectionMode = "balanced" | "adaptive";
export interface ExamBlueprint {
  total: number;
  categoryQuotas: Record<ExamCategory, number>;
  difficultyQuotas: Record<PracticeQuestion["difficulty"], number>;
  categoryDistribution: Record<ExamCategory, number>;
  difficultyDistribution: Record<PracticeQuestion["difficulty"], number>;
}

const CATEGORIES: ExamCategory[] = ["TWK", "TIU", "TKP"];
const DIFFICULTIES: PracticeQuestion["difficulty"][] = ["Mudah", "Menengah", "Sulit"];

function allocate<T extends string>(limit: number, keys: T[], available: Record<T, number>): Record<T, number> {
  const result = Object.fromEntries(keys.map((key) => [key, 0])) as Record<T, number>;
  const total = keys.reduce((sum, key) => sum + available[key], 0);
  if (!total || limit <= 0) return result;
  const exact = Object.fromEntries(keys.map((key) => [key, (limit * available[key]) / total])) as Record<T, number>;
  let remaining = Math.min(limit, total);
  while (remaining > 0) {
    const eligible = keys.filter((key) => result[key] < available[key]);
    if (!eligible.length) break;
    eligible.sort((a, b) => (exact[b] - result[b]) - (exact[a] - result[a]));
    result[eligible[0]] += 1;
    remaining -= 1;
  }
  return result;
}

export function createExamBlueprint(questions: PracticeQuestion[], requestedCount: number): ExamBlueprint {
  const total = Math.max(0, Math.min(Math.floor(requestedCount), questions.length));
  const categoryCounts = Object.fromEntries(CATEGORIES.map((key) => [key, questions.filter((q) => q.category === key).length])) as Record<ExamCategory, number>;
  const categoryQuotas = allocate(total, CATEGORIES, categoryCounts);
  const difficultyCounts = Object.fromEntries(DIFFICULTIES.map((key) => [key, questions.filter((q) => q.difficulty === key).length])) as Record<PracticeQuestion["difficulty"], number>;
  const difficultyQuotas = allocate(total, DIFFICULTIES, difficultyCounts);
  return { total, categoryQuotas, difficultyQuotas, categoryDistribution: categoryCounts, difficultyDistribution: difficultyCounts };
}

function metricFor(question: PracticeQuestion, metrics: { subtopicPerformance: PerformanceMetric[]; topicPerformance: PerformanceMetric[]; categoryPerformance: PerformanceMetric[] }): PerformanceMetric | undefined {
  return metrics.subtopicPerformance.find((item) => item.key === question.subtopic)
    ?? metrics.topicPerformance.find((item) => item.key === question.topic)
    ?? metrics.categoryPerformance.find((item) => item.key === question.category);
}

function weightedPick(
  pool: PracticeQuestion[],
  mode: ExamSelectionMode,
  metrics?: { subtopicPerformance: PerformanceMetric[]; topicPerformance: PerformanceMetric[]; categoryPerformance: PerformanceMetric[] },
  selectedAreas: Map<string, number> = new Map(),
): PracticeQuestion | undefined {
  if (!pool.length) return undefined;
  const weights = pool.map((question) => {
    if (mode !== "adaptive" || !metrics) return 1;
    const metric = metricFor(question, metrics);
    const confidence = metric ? Math.min(1, metric.questions / 3) : 0;
    const weakness = metric ? Math.max(0, 100 - metric.score) / 50 : 0;
    const area = question.subtopic ?? question.topic;
    const repetitionPenalty = 1 / (1 + (selectedAreas.get(area) ?? 0) * 0.8);
    return (1 + weakness * confidence) * repetitionPenalty;
  });
  const sum = weights.reduce((a, b) => a + b, 0);
  let cursor = Math.random() * sum;
  for (let index = 0; index < pool.length; index += 1) {
    cursor -= weights[index];
    if (cursor <= 0) return pool[index];
  }
  return pool[pool.length - 1];
}

export function buildBlueprintQuestionSet(
  questions: PracticeQuestion[],
  requestedCount: number,
  mode: ExamSelectionMode = "balanced",
  metrics?: { subtopicPerformance: PerformanceMetric[]; topicPerformance: PerformanceMetric[]; categoryPerformance: PerformanceMetric[] },
  recentQuestionIds: string[] = [],
): PracticeQuestion[] {
  const count = Math.max(0, Math.min(Math.floor(requestedCount), questions.length));
  if (!count) return [];
  const recent = new Set(recentQuestionIds);
  const fresh = questions.filter((question) => !recent.has(question.id));
  const pool = mode === "adaptive" && fresh.length >= count ? fresh : questions;
  const categoryCounts = Object.fromEntries(CATEGORIES.map((key) => [key, pool.filter((q) => q.category === key).length])) as Record<ExamCategory, number>;
  const categoryQuotas = allocate(count, CATEGORIES, categoryCounts);
  const selected: PracticeQuestion[] = [];
  const selectedIds = new Set<string>();
  const selectedAreas = new Map<string, number>();

  for (const category of CATEGORIES) {
    const categoryPool = pool.filter((question) => question.category === category);
    const difficultyCounts = Object.fromEntries(DIFFICULTIES.map((key) => [key, categoryPool.filter((q) => q.difficulty === key).length])) as Record<PracticeQuestion["difficulty"], number>;
    const difficultyQuotas = allocate(categoryQuotas[category], DIFFICULTIES, difficultyCounts);
    for (const difficulty of DIFFICULTIES) {
      const bucket = shuffleQuestions(categoryPool.filter((question) => question.difficulty === difficulty));
      for (let index = 0; index < difficultyQuotas[difficulty]; index += 1) {
        const available = bucket.filter((question) => !selectedIds.has(question.id));
        const picked = weightedPick(available, mode, metrics, selectedAreas);
        if (!picked) break;
        selected.push(picked);
        selectedIds.add(picked.id);
        const area = picked.subtopic ?? picked.topic;
        selectedAreas.set(area, (selectedAreas.get(area) ?? 0) + 1);
      }
    }
  }
  if (selected.length < count) {
    const remainder = shuffleQuestions(pool.filter((question) => !selectedIds.has(question.id)));
    selected.push(...remainder.slice(0, count - selected.length));
  }
  return shuffleQuestions(selected);
}

export function getExamBlueprintSummary(questions: PracticeQuestion[]): string {
  const categories = CATEGORIES.map((category) => `${category} ${questions.filter((q) => q.category === category).length}`);
  const difficulties = DIFFICULTIES.map((difficulty) => `${difficulty.toLowerCase()} ${questions.filter((q) => q.difficulty === difficulty).length}`);
  return categories.join(" · ") + " | " + difficulties.join(" · ");
}
