import AsyncStorage from "@react-native-async-storage/async-storage";
import type { ExamCategory } from "@/data/questions";
import { validateAttemptConsistency } from "@/lib/exam-scoring";
const STORAGE_KEY="@cpns-battle/progress/v1";
const EXAM_DRAFT_KEY="@cpns-battle/exam-draft/v1";

export interface ExamDraft {
  questionIds: string[];
  answers: Record<string, string>;
  marked: string[];
  index: number;
  durationSeconds: number;
  endsAt: number;
  adaptive?: boolean;
  sessionId?: string;
}

export async function saveExamDraft(draft: ExamDraft): Promise<void> {
  await AsyncStorage.setItem(EXAM_DRAFT_KEY, JSON.stringify(draft));
}

export async function getExamDraft(): Promise<ExamDraft | null> {
  try {
    const raw = await AsyncStorage.getItem(EXAM_DRAFT_KEY);
    if (!raw) return null;
    const value: unknown = JSON.parse(raw);
    if (!value || typeof value !== "object") return null;
    const draft = value as Record<string, unknown>;
    if (!Array.isArray(draft.questionIds) || !draft.questionIds.every((id) => typeof id === "string") ||
        !draft.answers || typeof draft.answers !== "object" || Array.isArray(draft.answers) ||
        !Array.isArray(draft.marked) || !draft.marked.every((id) => typeof id === "string") ||
        typeof draft.index !== "number" || !Number.isInteger(draft.index) || typeof draft.durationSeconds !== "number" || !Number.isFinite(draft.durationSeconds) || draft.durationSeconds <= 0 || typeof draft.endsAt !== "number" || !Number.isFinite(draft.endsAt) || draft.endsAt <= 0 || (draft.sessionId !== undefined && typeof draft.sessionId !== "string")) return null;
    return draft as unknown as ExamDraft;
  } catch {
    return null;
  }
}

export async function clearExamDraft(): Promise<void> {
  await AsyncStorage.removeItem(EXAM_DRAFT_KEY);
}
export interface QuestionPerformance { questionId:string; category:ExamCategory; topic:string; subtopic?:string; skills?:string[]; difficulty:"Mudah"|"Menengah"|"Sulit"; points:number; maxPoints:number; }
export interface QuestionReviewSnapshot {
 questionId:string;
 category:ExamCategory;
 topic:string;
 subtopic?:string;
 difficulty:"Mudah"|"Menengah"|"Sulit";
 prompt:string;
 selectedOptionId:string|null;
 selectedOptionText:string|null;
 selectedScore:number;
 maxScore:number;
 bestOptionIds:string[];
 bestOptionTexts:string[];
 explanation:string;
}
export interface PracticeAttempt{id:string;category:ExamCategory|"CAMPURAN";totalQuestions:number;topScoreAnswers:number;points:number;maxPoints:number;completedAt:number;questionResults?:QuestionPerformance[];reviewSnapshot?:QuestionReviewSnapshot[];}
export interface PerformanceMetric {key:string;label:string;questions:number;points:number;maxPoints:number;score:number;}
export interface PracticeSummary{attempts:number;questionsAnswered:number;topScoreAnswers:number;points:number;maxPoints:number;accuracy:number;recentAttempts:PracticeAttempt[];categoryPerformance:PerformanceMetric[];topicPerformance:PerformanceMetric[];subtopicPerformance:PerformanceMetric[];scoreTrend:Array<{id:string;label:string;score:number;completedAt:number}>;}
function isAttempt(value:unknown):value is PracticeAttempt{
 if(!value||typeof value!=="object")return false;
 const v=value as Record<string,unknown>;
 const validReview = v.reviewSnapshot === undefined || (Array.isArray(v.reviewSnapshot) && v.reviewSnapshot.every((item) => {
  if (!item || typeof item !== "object") return false;
  const q = item as Record<string, unknown>;
  return typeof q.questionId === "string" && (q.category === "TWK" || q.category === "TIU" || q.category === "TKP") &&
    typeof q.topic === "string" && typeof q.prompt === "string" &&
    (q.selectedOptionId === null || typeof q.selectedOptionId === "string") &&
    (q.selectedOptionText === null || typeof q.selectedOptionText === "string") &&
    typeof q.selectedScore === "number" && Number.isFinite(q.selectedScore) &&
    typeof q.maxScore === "number" && Number.isFinite(q.maxScore) && q.maxScore > 0 &&
    Array.isArray(q.bestOptionIds) && q.bestOptionIds.every((id) => typeof id === "string") &&
    Array.isArray(q.bestOptionTexts) && q.bestOptionTexts.every((text) => typeof text === "string") &&
    typeof q.explanation === "string";
 }));
 return validReview && typeof v.id==="string"&&(v.category==="TWK"||v.category==="TIU"||v.category==="TKP"||v.category==="CAMPURAN")&&typeof v.totalQuestions==="number"&&Number.isFinite(v.totalQuestions)&&typeof v.topScoreAnswers==="number"&&typeof v.points==="number"&&typeof v.maxPoints==="number"&&typeof v.completedAt==="number"&&Number.isFinite(v.completedAt);
}
async function readAttempts():Promise<PracticeAttempt[]>{
 try{const raw=await AsyncStorage.getItem(STORAGE_KEY);if(!raw)return[];const parsed:unknown=JSON.parse(raw);return Array.isArray(parsed)?parsed.filter(isAttempt).map((a)=>({...a,questionResults:Array.isArray((a as PracticeAttempt).questionResults)?(a as PracticeAttempt).questionResults!.filter((q)=>q&&typeof q.questionId==="string"&&(q.category==="TWK"||q.category==="TIU"||q.category==="TKP")&&typeof q.topic==="string"&&(q.subtopic===undefined||typeof q.subtopic==="string")&&(q.skills===undefined||(Array.isArray(q.skills)&&q.skills.every((skill)=>typeof skill==="string")))&&typeof q.points==="number"&&typeof q.maxPoints==="number"&&q.maxPoints>0&&q.points>=0&&q.points<=q.maxPoints):[]})).slice(0,100):[];}catch{return[];}
}
export async function savePracticeAttempt(attempt:Omit<PracticeAttempt,"id"|"completedAt">,idempotencyKey?:string):Promise<void>{
 if(attempt.reviewSnapshot){
  const issues=validateAttemptConsistency({totalQuestions:attempt.totalQuestions,points:attempt.points,maxPoints:attempt.maxPoints,topScoreAnswers:attempt.topScoreAnswers,reviewSnapshot:attempt.reviewSnapshot});
  if(issues.length)throw new Error("CAT result integrity check failed: "+issues.join(" "));
 }
 const attempts=await readAttempts();
 if(idempotencyKey&&attempts.some(item=>item.id===`session_${idempotencyKey}`))return;
 const next:PracticeAttempt={...attempt,id:idempotencyKey?`session_${idempotencyKey}`:`attempt_${Date.now()}_${Math.random().toString(36).slice(2,8)}`,completedAt:Date.now()};
 await AsyncStorage.setItem(STORAGE_KEY,JSON.stringify([next,...attempts].slice(0,100)));
}
export async function getPracticeAttempts():Promise<PracticeAttempt[]>{return readAttempts();}
export async function getPracticeSummary():Promise<PracticeSummary>{
 const attempts=await readAttempts();const questionsAnswered=attempts.reduce((n,a)=>n+a.totalQuestions,0),topScoreAnswers=attempts.reduce((n,a)=>n+a.topScoreAnswers,0),points=attempts.reduce((n,a)=>n+a.points,0),maxPoints=attempts.reduce((n,a)=>n+a.maxPoints,0);
 const results=attempts.flatMap(a=>a.questionResults??[]);
 const metric=(key:string,label:string,items:QuestionPerformance[]):PerformanceMetric=>{const p=items.reduce((n,q)=>n+q.points,0),m=items.reduce((n,q)=>n+q.maxPoints,0);return{key,label,questions:items.length,points:p,maxPoints:m,score:m?Math.round(p/m*100):0};};
 const categoryPerformance=(["TWK","TIU","TKP"] as ExamCategory[]).map(c=>metric(c,c,results.filter(q=>q.category===c)));
 const topicPerformance=[...new Set(results.map(q=>q.topic))].map(t=>metric(t,t,results.filter(q=>q.topic===t))).sort((a,b)=>a.score-b.score||b.questions-a.questions);
 const subtopicPerformance=[...new Set(results.map(q=>q.subtopic).filter((v):v is string=>Boolean(v)))].map(t=>metric(t,t,results.filter(q=>q.subtopic===t))).sort((a,b)=>a.score-b.score||b.questions-a.questions);
 const chronological=[...attempts].reverse(),trend=chronological.slice(-8);
 const scoreTrend=trend.map((a,i)=>({id:a.id,label:"S"+(chronological.length-trend.length+i+1),score:a.maxPoints?Math.round(a.points/a.maxPoints*100):0,completedAt:a.completedAt}));
 return{attempts:attempts.length,questionsAnswered,topScoreAnswers,points,maxPoints,accuracy:maxPoints?Math.round(points/maxPoints*100):0,recentAttempts:attempts.slice(0,8),categoryPerformance,topicPerformance,subtopicPerformance,scoreTrend};
}
export async function clearPracticeProgress():Promise<void>{await AsyncStorage.removeItem(STORAGE_KEY);}
