import { getQuestions } from "@/lib/question-bank";
import { COMPETENCY_BLUEPRINT, analyzeCurriculumMapping, mapQuestionToIndicator, type CompetencyIndicator } from "@/lib/curriculum-blueprint";
import type { PracticeAttempt } from "@/lib/progress-store";

export type MasteryLevel = "Belum dipelajari" | "Dasar" | "Berkembang" | "Kompeten" | "Mahir";
export type MasteryConfidence = "Belum ada data" | "Rendah" | "Sedang" | "Tinggi";
export type CompetencyMastery = CompetencyIndicator & {
  score: number | null; responses: number; sessions: number; points: number; maxPoints: number;
  mastery: MasteryLevel; confidence: MasteryConfidence; availableQuestions: number;
  targetQuestions: number; coveragePercent: number; nextAction: string; priority: number;
};
function classify(score: number | null, responses: number): MasteryLevel {
  if (!responses || score === null) return "Belum dipelajari";
  if (responses >= 10 && score >= 90) return "Mahir";
  if (responses >= 5 && score >= 80) return "Kompeten";
  if (responses >= 3 && score >= 60) return "Berkembang";
  return "Dasar";
}
function confidence(responses: number): MasteryConfidence {
  if (!responses) return "Belum ada data";
  if (responses < 3) return "Rendah";
  if (responses < 5) return "Sedang";
  return "Tinggi";
}
export function buildCompetencyMastery(attempts: PracticeAttempt[]): CompetencyMastery[] {
  const mapping = analyzeCurriculumMapping(getQuestions());
  const coverage = new Map(mapping.indicators.map(item => [item.id, item]));
  const totals = new Map<string, { points: number; maxPoints: number; responses: number; sessions: Set<string> }>();
  for (const attempt of attempts) for (const result of attempt.questionResults ?? []) {
    const indicator = mapQuestionToIndicator(result);
    if (!indicator) continue;
    const current = totals.get(indicator.id) ?? { points: 0, maxPoints: 0, responses: 0, sessions: new Set<string>() };
    current.points += result.points; current.maxPoints += result.maxPoints; current.responses += 1; current.sessions.add(attempt.id);
    totals.set(indicator.id, current);
  }
  return COMPETENCY_BLUEPRINT.map(indicator => {
    const total = totals.get(indicator.id), responses = total?.responses ?? 0;
    const points = total?.points ?? 0, maxPoints = total?.maxPoints ?? 0;
    const score = maxPoints > 0 ? Math.round(points / maxPoints * 100) : null;
    const mastery = classify(score, responses), availableQuestions = coverage.get(indicator.id)?.questionCount ?? 0;
    const coveragePercent = Math.min(100, Math.round(availableQuestions / Math.max(1, indicator.targetQuestions) * 100));
    let nextAction = "Mulai dari latihan dasar untuk mengumpulkan data.";
    if (availableQuestions === 0) nextAction = "Bank soal belum memiliki materi yang terpetakan; perluas konten kompetensi ini.";
    else if (mastery === "Dasar") nextAction = "Kerjakan minimal 3 jawaban dan pelajari pembahasan setiap soal.";
    else if (mastery === "Berkembang") nextAction = "Tambah latihan hingga minimal 5 jawaban dan pertahankan skor setidaknya 80%.";
    else if (mastery === "Kompeten") nextAction = "Lakukan latihan penguatan hingga minimal 10 jawaban dengan skor setidaknya 90%.";
    else if (mastery === "Mahir") nextAction = "Pertahankan kemampuan melalui latihan berkala dan variasi soal.";
    const priority = availableQuestions === 0 ? -10 : responses === 0 ? 100 : mastery === "Dasar" ? 85 - (score ?? 0) / 5 : mastery === "Berkembang" ? 65 - (score ?? 0) / 5 : mastery === "Kompeten" ? 30 - (score ?? 0) / 10 : mastery === "Mahir" ? 10 : 0;
    return { ...indicator, score, responses, sessions: total?.sessions.size ?? 0, points, maxPoints, mastery,
      confidence: confidence(responses), availableQuestions, targetQuestions: indicator.targetQuestions, coveragePercent, nextAction, priority };
  }).sort((a,b)=>b.priority-a.priority || (a.score ?? -1)-(b.score ?? -1));
}
export function summarizeMastery(items: CompetencyMastery[]) {
  return { total:items.length, unstarted:items.filter(x=>x.mastery==="Belum dipelajari"&&x.availableQuestions>0).length,
    developing:items.filter(x=>x.mastery==="Dasar"||x.mastery==="Berkembang").length,
    competent:items.filter(x=>x.mastery==="Kompeten"||x.mastery==="Mahir").length,
    unavailable:items.filter(x=>x.availableQuestions===0).length };
}
