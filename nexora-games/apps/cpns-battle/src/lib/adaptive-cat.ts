import type { PracticeQuestion } from "@/data/questions";
import type { PerformanceMetric } from "@/lib/progress-store";
import { shuffleQuestions } from "@/lib/question-bank";

export interface AdaptivePerformance {
  categoryPerformance: PerformanceMetric[];
  topicPerformance: PerformanceMetric[];
  subtopicPerformance: PerformanceMetric[];
}

function allocateCategoryQuotas(pool: PracticeQuestion[], limit: number): Record<PracticeQuestion["category"], number> {
  const categories = ["TWK", "TIU", "TKP"] as const;
  const counts = Object.fromEntries(categories.map((category) => [category, pool.filter((q) => q.category === category).length])) as Record<PracticeQuestion["category"], number>;
  const total = categories.reduce((sum, category) => sum + counts[category], 0);
  const quotas = { TWK: 0, TIU: 0, TKP: 0 };
  if (!total || !limit) return quotas;
  const target = Object.fromEntries(categories.map((category) => [category, (limit * counts[category]) / total])) as Record<PracticeQuestion["category"], number>;
  if (limit >= 3 && categories.every((category) => counts[category] > 0)) for (const category of categories) quotas[category] = 1;
  let remaining = limit - categories.reduce((sum, category) => sum + quotas[category], 0);
  while (remaining > 0) {
    const eligible = categories.filter((category) => quotas[category] < counts[category]);
    if (!eligible.length) break;
    eligible.sort((a, b) => (target[b] - quotas[b]) - (target[a] - quotas[a]));
    quotas[eligible[0]] += 1;
    remaining -= 1;
  }
  return quotas;
}

function metricFor(question: PracticeQuestion, performance: AdaptivePerformance): PerformanceMetric | undefined {
  return performance.subtopicPerformance.find((metric) => metric.key === question.subtopic)
    ?? performance.topicPerformance.find((metric) => metric.key === question.topic)
    ?? performance.categoryPerformance.find((metric) => metric.key === question.category);
}

function pickWeighted(pool: PracticeQuestion[], performance: AdaptivePerformance, selectedSubtopics: Map<string, number>): PracticeQuestion | undefined {
  if (!pool.length) return undefined;
  const weights = pool.map((question) => {
    const metric = metricFor(question, performance);
    const confidence = metric ? Math.min(1, metric.questions / 3) : 0;
    const weakness = metric ? (100 - metric.score) / 50 : 0;
    const repetitionPenalty = 1 / (1 + (selectedSubtopics.get(question.subtopic ?? question.topic) ?? 0) * 0.8);
    const difficultyFactor = metric && confidence > 0
      ? metric.score < 55 && question.difficulty === "Sulit" ? 1.2
        : metric.score > 80 && question.difficulty === "Mudah" ? 0.9 : 1
      : 1;
    return (1 + weakness * confidence) * repetitionPenalty * difficultyFactor;
  });
  const total = weights.reduce((sum, weight) => sum + weight, 0);
  let cursor = Math.random() * total;
  for (let index = 0; index < pool.length; index += 1) {
    cursor -= weights[index];
    if (cursor <= 0) return pool[index];
  }
  return pool[pool.length - 1];
}

/** Balances categories, weights observed weak areas, and avoids recent questions when possible. */
export function buildAdaptiveQuestionSet(
  questions: PracticeQuestion[],
  limit: number,
  performance: AdaptivePerformance,
  recentQuestionIds: string[] = [],
): PracticeQuestion[] {
  const size = Math.max(0, Math.min(Math.floor(limit), questions.length));
  if (!size) return [];
  const recent = new Set(recentQuestionIds);
  const fresh = questions.filter((question) => !recent.has(question.id));
  const pool = fresh.length >= size ? fresh : questions;
  const quotas = allocateCategoryQuotas(pool, size);
  const selected: PracticeQuestion[] = [];
  const selectedIds = new Set<string>();
  const selectedSubtopics = new Map<string, number>();
  for (const category of ["TWK", "TIU", "TKP"] as const) {
    const candidates = shuffleQuestions(pool.filter((question) => question.category === category));
    for (let count = 0; count < quotas[category]; count += 1) {
      const available = candidates.filter((question) => !selectedIds.has(question.id));
      const picked = pickWeighted(available, performance, selectedSubtopics);
      if (!picked) break;
      selected.push(picked);
      selectedIds.add(picked.id);
      const key = picked.subtopic ?? picked.topic;
      selectedSubtopics.set(key, (selectedSubtopics.get(key) ?? 0) + 1);
    }
  }
  if (selected.length < size) {
    const remainder = shuffleQuestions(pool.filter((question) => !selectedIds.has(question.id)));
    selected.push(...remainder.slice(0, size - selected.length));
  }
  return shuffleQuestions(selected);
}
