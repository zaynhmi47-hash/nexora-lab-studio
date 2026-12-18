import type { ExamCategory } from "@/data/questions";
import { buildCompetencyMastery, type CompetencyMastery } from "@/lib/competency-mastery";
import { buildLearningInsights } from "@/lib/learning-insights";
import type { PracticeAttempt } from "@/lib/progress-store";
import { DEFAULT_STUDY_PLAN, type StudyPlan } from "@/lib/study-plan";

export type RecommendationTask = {
  id: string;
  category: ExamCategory;
  indicatorId: string | null;
  title: string;
  questions: number;
  availableQuestions: number;
  score: number | null;
  reason: string;
  contentGap: boolean;
};
export type DailyRecommendation = { day: number; label: string; tasks: RecommendationTask[]; totalQuestions: number };
export type StudyRecommendationPlan = {
  dailyTarget: number;
  weeklyTarget: number;
  weeklySessions: number;
  categories: Array<{ category: ExamCategory; share: number; score: number | null }>;
  priorities: CompetencyMastery[];
  today: DailyRecommendation | null;
  schedule: DailyRecommendation[];
  summary: string[];
};

const CATEGORY_ORDER: ExamCategory[] = ["TWK", "TIU", "TKP"];
const DAY_NAMES = ["Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"];
const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));

function normalizeShares(weights: number[]) {
  const total = weights.reduce((sum, value) => sum + value, 0) || 1;
  const raw = weights.map(value => value / total * 100);
  const shares = raw.map(Math.floor);
  let remaining = 100 - shares.reduce((sum, value) => sum + value, 0);
  const order = raw.map((value, index) => ({ index, remainder: value - Math.floor(value) })).sort((a,b)=>b.remainder-a.remainder);
  for (let i = 0; i < remaining; i++) shares[order[i % order.length].index] += 1;
  return shares;
}

function competencyPriority(item: CompetencyMastery, stagnantIds: Set<string>) {
  if (item.availableQuestions <= 0) return -100;
  let score = item.score === null ? 1.2 : item.score < 60 ? 1.55 : item.score < 75 ? 1.25 : item.score < 85 ? 0.9 : 0.55;
  if (item.responses < 3) score += 0.2;
  if (stagnantIds.has(item.id)) score += 0.55;
  const coverage = item.coveragePercent / 100;
  return score + (1 - coverage) * 0.2;
}

function allocateCategoryTasks(
  category: ExamCategory,
  quota: number,
  items: CompetencyMastery[],
  stagnantIds: Set<string>,
  rotation: number,
): RecommendationTask[] {
  if (quota <= 0) return [];
  const candidates = items.filter(item => item.category === category && item.availableQuestions > 0)
    .sort((a,b)=>competencyPriority(b,stagnantIds)-competencyPriority(a,stagnantIds));
  if (!candidates.length) return [{
    id: category + "-content-gap", category, indicatorId: null, title: "Perluasan bank soal " + category,
    questions: 0, availableQuestions: 0, score: null, reason: "Belum ada soal yang dapat dipakai pada kategori ini.",
    contentGap: true,
  }];
  const rotated = candidates.length > 1 ? [...candidates.slice(rotation % candidates.length), ...candidates.slice(0, rotation % candidates.length)] : candidates;
  let remaining = quota;
  const tasks: RecommendationTask[] = [];
  for (const item of rotated) {
    if (remaining <= 0) break;
    const allocation = Math.min(remaining, Math.max(1, item.availableQuestions));
    let reason = item.score === null ? "Kompetensi belum memiliki riwayat; kumpulkan data dasar." :
      item.score < 60 ? "Capaian masih rendah; prioritaskan penguatan konsep dan pembahasan." :
      item.score < 75 ? "Capaian perlu ditingkatkan melalui latihan terarah." :
      item.score < 85 ? "Perkuat konsistensi dan variasi soal." : "Pertahankan kemampuan dengan latihan berkala.";
    if (stagnantIds.has(item.id)) reason += " Perkembangan terakhir terindikasi stagnan.";
    tasks.push({ id: item.id, category, indicatorId: item.id, title: item.title, questions: allocation,
      availableQuestions: item.availableQuestions, score: item.score, reason, contentGap: false });
    remaining -= allocation;
  }
  if (remaining > 0) {
    const first = rotated[0];
    tasks[0] = { ...tasks[0], questions: tasks[0].questions + remaining,
      reason: tasks[0].reason + " Soal dapat diulang untuk penguatan karena jumlah bank soal terbatas." };
  }
  return tasks;
}

export function buildStudyRecommendationPlan(
  attempts: PracticeAttempt[],
  plan: StudyPlan = DEFAULT_STUDY_PLAN,
  now = new Date(),
): StudyRecommendationPlan {
  const mastery = buildCompetencyMastery(attempts);
  const insights = buildLearningInsights(attempts, plan, 14, now);
  const stagnantIds = new Set(insights.stagnant.map(item => item.id));
  const categoryScore = new Map(insights.categories.map(item => [item.category, item.score]));
  const categoryWeights = CATEGORY_ORDER.map(category => {
    const score = categoryScore.get(category) ?? null;
    return score === null ? 1.2 : clamp(0.55 + (100 - score) / 75, 0.65, 1.9);
  });
  const shares = normalizeShares(categoryWeights);
  const categories = CATEGORY_ORDER.map((category,index)=>({category,share:shares[index],score:categoryScore.get(category)??null}));
  const priorities = mastery.filter(item=>item.availableQuestions>0)
    .sort((a,b)=>competencyPriority(b,stagnantIds)-competencyPriority(a,stagnantIds));
  const scheduledDays = [...new Set(plan.studyDays)].filter(day=>Number.isInteger(day)&&day>=0&&day<=6).sort((a,b)=>a-b);
  const schedule = scheduledDays.map((day,index)=>{
    const exact = categories.map(item=>plan.dailyQuestionTarget*item.share/100);
    const quotas = exact.map(Math.floor);
    let remainder = plan.dailyQuestionTarget-quotas.reduce((sum,value)=>sum+value,0);
    const order = exact.map((value,i)=>({i,r:value-Math.floor(value)})).sort((a,b)=>b.r-a.r);
    for(let i=0;i<remainder;i++)quotas[order[i%order.length].i]+=1;
    const tasks = CATEGORY_ORDER.flatMap((category,i)=>allocateCategoryTasks(category,quotas[i],priorities,stagnantIds,index+i));
    return {day,label:DAY_NAMES[day],tasks,totalQuestions:tasks.reduce((sum,task)=>sum+task.questions,0)};
  });
  const today = schedule.find(item=>item.day===now.getDay())??null;
  const summary:string[]=[];
  if(!attempts.length)summary.push("Belum ada riwayat latihan. Rencana awal mengutamakan pemerataan kategori dan kompetensi yang belum diuji.");
  if(stagnantIds.size)summary.push(stagnantIds.size+" kompetensi stagnan diberi bobot prioritas tambahan.");
  if(priorities.length)summary.push("Prioritas utama: "+priorities.slice(0,3).map(item=>item.title).join(", ")+".");
  if(!scheduledDays.length)summary.push("Belum ada hari belajar terjadwal. Atur hari belajar pada Target & Jadwal.");
  return {dailyTarget:plan.dailyQuestionTarget,weeklyTarget:plan.weeklySessionTarget,weeklySessions:scheduledDays.length,categories,priorities:priorities.slice(0,8),today,schedule,summary};
}
