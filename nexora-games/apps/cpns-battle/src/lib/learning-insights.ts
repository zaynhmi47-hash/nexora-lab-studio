import type { ExamCategory } from "@/data/questions";
import { mapQuestionToIndicator } from "@/lib/curriculum-blueprint";
import { getStudyMetrics, type StudyPlan } from "@/lib/study-plan";
import type { PracticeAttempt, QuestionPerformance } from "@/lib/progress-store";

export type InsightWindow = 7 | 14 | 30;
export type CategoryInsight = { category: ExamCategory; questions: number; score: number | null; recommendedShare: number };
export type StagnantCompetency = { id: string; label: string; responses: number; sessions: number; score: number; change: number };
export type LearningInsights = {
  window: InsightWindow; attempts: number; questions: number; activeDays: number;
  score: number | null; previousScore: number | null; scoreChange: number | null;
  forecast: { status: "available" | "insufficient"; projectedScore: number | null; dailySlope: number | null; confidence: string; basis: string };
  stagnant: StagnantCompetency[]; categories: CategoryInsight[];
  goals: { dailyTarget: number; weeklyTarget: number; questionsToday: number; sessionsThisWeek: number; scheduledDays: number; completedScheduledDays: number; dailyProgress: number; weeklyProgress: number; scheduleAdherence: number };
  insights: string[];
};

type ScoreBucket = { points: number; maxPoints: number; responses: number; sessions: Set<string> };
const CATEGORIES: ExamCategory[] = ["TWK", "TIU", "TKP"];
const clamp = (n: number, min: number, max: number) => Math.min(max, Math.max(min, n));
const scoreOf = (items: QuestionPerformance[]) => {
  const points = items.reduce((sum, item) => sum + item.points, 0);
  const max = items.reduce((sum, item) => sum + item.maxPoints, 0);
  return max > 0 ? Math.round((points / max) * 100) : null;
};
const dayKey = (date: Date) => `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,"0")}-${String(date.getDate()).padStart(2,"0")}`;
const startOfDay = (date: Date) => new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();

function calculateForecast(attempts: PracticeAttempt[], now: Date) {
  const cutoff = startOfDay(now) - 13 * 86400000;
  const daily = new Map<number, { points: number; maxPoints: number; sessions: number }>();
  for (const attempt of attempts) {
    if (attempt.completedAt < cutoff || attempt.completedAt > now.getTime()) continue;
    const day = startOfDay(new Date(attempt.completedAt));
    const bucket = daily.get(day) ?? { points: 0, maxPoints: 0, sessions: 0 };
    bucket.points += attempt.points; bucket.maxPoints += attempt.maxPoints; bucket.sessions += 1;
    daily.set(day, bucket);
  }
  const samples = [...daily.entries()].map(([day, value]) => ({ x: (day-cutoff)/86400000, y: value.maxPoints ? value.points/value.maxPoints*100 : 0 })).filter(x => Number.isFinite(x.y)).sort((a,b)=>a.x-b.x);
  if (samples.length < 4 || attempts.filter(a=>a.completedAt>=cutoff).length < 5) {
    return { status: "insufficient" as const, projectedScore: null, dailySlope: null, confidence: "Belum cukup data", basis: "Diperlukan minimal 5 sesi pada sedikitnya 4 hari berbeda dalam 14 hari terakhir." };
  }
  const meanX = samples.reduce((s,p)=>s+p.x,0)/samples.length;
  const meanY = samples.reduce((s,p)=>s+p.y,0)/samples.length;
  const denominator = samples.reduce((s,p)=>s+(p.x-meanX)**2,0);
  if (!denominator) return { status: "insufficient" as const, projectedScore: null, dailySlope: null, confidence: "Belum cukup variasi", basis: "Sebaran tanggal latihan belum cukup untuk menghitung tren." };
  const slope = samples.reduce((s,p)=>s+(p.x-meanX)*(p.y-meanY),0)/denominator;
  const current = samples[samples.length-1].y;
  return { status: "available" as const, projectedScore: Math.round(clamp(current+slope*14,0,100)), dailySlope: Math.round(slope*10)/10,
    confidence: samples.length >= 8 ? "Sedang" : "Rendah",
    basis: "Ekstrapolasi linear 14 hari dari skor poin per hari pada 14 hari terakhir; bukan prediksi kelulusan." };
}

function findStagnant(attempts: PracticeAttempt[], now: Date): StagnantCompetency[] {
  const cutoff = startOfDay(now)-20*86400000;
  const groups = new Map<string, { label: string; sessions: Map<string, QuestionPerformance[]> }>();
  for (const attempt of attempts) {
    if (attempt.completedAt < cutoff || attempt.completedAt > now.getTime()) continue;
    for (const result of attempt.questionResults ?? []) {
      const indicator = mapQuestionToIndicator(result);
      if (!indicator) continue;
      const group = groups.get(indicator.id) ?? { label: indicator.title, sessions: new Map<string, QuestionPerformance[]>() };
      const list = group.sessions.get(attempt.id) ?? [];
      list.push(result); group.sessions.set(attempt.id, list); groups.set(indicator.id, group);
    }
  }
  const output: StagnantCompetency[] = [];
  for (const [id, group] of groups) {
    const sessions = [...group.sessions.values()];
    const all = sessions.flat();
    if (all.length < 6 || sessions.length < 3) continue;
    const ordered = [...group.sessions.entries()].sort((a,b) => {
      const ta = attempts.find(x=>x.id===a[0])?.completedAt ?? 0;
      const tb = attempts.find(x=>x.id===b[0])?.completedAt ?? 0;
      return ta-tb;
    });
    const split = Math.floor(ordered.length/2);
    if (split < 1 || ordered.length-split < 1) continue;
    const first = scoreOf(ordered.slice(0,split).flatMap(x=>x[1]));
    const last = scoreOf(ordered.slice(split).flatMap(x=>x[1]));
    if (first === null || last === null) continue;
    const change = last-first;
    if (change <= 2 && change >= -2) output.push({ id, label: group.label, responses: all.length, sessions: sessions.length, score: scoreOf(all) ?? last, change });
  }
  return output.sort((a,b)=>a.score-b.score).slice(0,5);
}

export function buildLearningInsights(attempts: PracticeAttempt[], plan: StudyPlan, window: InsightWindow = 14, now = new Date()): LearningInsights {
  const cutoff = startOfDay(now)-(window-1)*86400000;
  const current = attempts.filter(a=>a.completedAt>=cutoff&&a.completedAt<=now.getTime());
  const previous = attempts.filter(a=>a.completedAt>=cutoff-window*86400000&&a.completedAt<cutoff);
  const currentResults = current.flatMap(a=>a.questionResults??[]);
  const previousResults = previous.flatMap(a=>a.questionResults??[]);
  const score = scoreOf(currentResults), previousScore = scoreOf(previousResults);
  const categoryRaw = CATEGORIES.map(category => {
    const results = currentResults.filter(x=>x.category===category);
    return { category, questions: results.length, score: scoreOf(results) };
  });
  const deficit = categoryRaw.map(item=>({ ...item, weight: item.score===null ? 1.25 : clamp((75-item.score)/50,0.15,1.5) }));
  const weightTotal = deficit.reduce((sum,item)=>sum+item.weight,0);
  const categories: CategoryInsight[] = deficit.map(item=>({...item,recommendedShare:Math.round(item.weight/weightTotal*100)}));
  const goalsMetrics = getStudyMetrics(attempts, now);
  const scheduled = Array.from({length:window},(_,i)=>new Date(startOfDay(now)-(window-1-i)*86400000)).filter(d=>plan.studyDays.includes(d.getDay()));
  const activeKeys = new Set(current.map(a=>dayKey(new Date(a.completedAt))));
  const completedScheduledDays = scheduled.filter(d=>activeKeys.has(dayKey(d))).length;
  const forecast = calculateForecast(attempts,now);
  const stagnant = findStagnant(attempts,now);
  const activeDays = new Set(current.map(a=>dayKey(new Date(a.completedAt)))).size;
  const questions = current.reduce((sum,a)=>sum+a.totalQuestions,0);
  const insights: string[] = [];
  if (score !== null && previousScore !== null) insights.push(score-previousScore >= 3 ? `Skor periode ini naik ${score-previousScore} poin dibanding periode sebelumnya.` : score-previousScore <= -3 ? `Skor turun ${Math.abs(score-previousScore)} poin; tinjau kembali pembahasan dan tingkat kesulitan.` : "Skor relatif stabil dibanding periode sebelumnya.");
  if (stagnant.length) insights.push(`${stagnant.length} kompetensi menunjukkan perkembangan yang stagnan dan perlu variasi strategi latihan.`);
  if (categories.some(x=>x.questions===0)) insights.push("Sebagian kategori belum memiliki data pada periode ini; distribusi latihan perlu dibuat lebih merata.");
  if (questions < plan.dailyQuestionTarget) insights.push("Jumlah soal pada periode ini masih perlu ditingkatkan agar tren lebih representatif.");
  if (!insights.length) insights.push("Lanjutkan latihan teratur untuk membangun data tren yang lebih kuat.");
  return { window, attempts:current.length, questions, activeDays, score, previousScore, scoreChange:score!==null&&previousScore!==null?score-previousScore:null,
    forecast, stagnant, categories,
    goals:{dailyTarget:plan.dailyQuestionTarget,weeklyTarget:plan.weeklySessionTarget,questionsToday:goalsMetrics.todayQuestions,sessionsThisWeek:goalsMetrics.weeklySessions,
      scheduledDays:scheduled.length,completedScheduledDays,dailyProgress:clamp(Math.round(goalsMetrics.todayQuestions/plan.dailyQuestionTarget*100),0,100),
      weeklyProgress:clamp(Math.round(goalsMetrics.weeklySessions/plan.weeklySessionTarget*100),0,100),
      scheduleAdherence:scheduled.length?Math.round(completedScheduledDays/scheduled.length*100):0},
    insights };
}
