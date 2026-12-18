import type { PracticeQuestion } from "@/data/questions";
import type { PerformanceMetric } from "@/lib/progress-store";
import { buildBlueprintQuestionSet } from "@/lib/exam-blueprint";

export interface AdaptivePerformance {
  categoryPerformance: PerformanceMetric[];
  topicPerformance: PerformanceMetric[];
  subtopicPerformance: PerformanceMetric[];
}

/** Backward-compatible adapter; selection is governed by the exam blueprint. */
export function buildAdaptiveQuestionSet(questions: PracticeQuestion[], limit: number, performance: AdaptivePerformance, recentQuestionIds: string[] = []): PracticeQuestion[] {
  return buildBlueprintQuestionSet(questions, limit, "adaptive", performance, recentQuestionIds);
}
