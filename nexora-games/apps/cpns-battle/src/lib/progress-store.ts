import AsyncStorage from "@react-native-async-storage/async-storage";
import type { ExamCategory } from "@/data/questions";
const STORAGE_KEY="@cpns-battle/progress/v1";
export interface PracticeAttempt{id:string;category:ExamCategory|"CAMPURAN";totalQuestions:number;topScoreAnswers:number;points:number;maxPoints:number;completedAt:number;}
export interface PracticeSummary{attempts:number;questionsAnswered:number;topScoreAnswers:number;points:number;maxPoints:number;accuracy:number;recentAttempts:PracticeAttempt[];}
function isAttempt(value:unknown):value is PracticeAttempt{
 if(!value||typeof value!=="object")return false;
 const v=value as Record<string,unknown>;
 return typeof v.id==="string"&&typeof v.category==="string"&&typeof v.totalQuestions==="number"&&typeof v.topScoreAnswers==="number"&&typeof v.points==="number"&&typeof v.maxPoints==="number"&&typeof v.completedAt==="number";
}
async function readAttempts():Promise<PracticeAttempt[]>{
 try{const raw=await AsyncStorage.getItem(STORAGE_KEY);if(!raw)return[];const parsed:unknown=JSON.parse(raw);return Array.isArray(parsed)?parsed.filter(isAttempt).slice(0,100):[];}catch{return[];}
}
export async function savePracticeAttempt(attempt:Omit<PracticeAttempt,"id"|"completedAt">):Promise<void>{
 const attempts=await readAttempts();const next:PracticeAttempt={...attempt,id:`attempt_${Date.now()}_${Math.random().toString(36).slice(2,8)}`,completedAt:Date.now()};
 await AsyncStorage.setItem(STORAGE_KEY,JSON.stringify([next,...attempts].slice(0,100)));
}
export async function getPracticeSummary():Promise<PracticeSummary>{
 const attempts=await readAttempts();const questionsAnswered=attempts.reduce((n,a)=>n+a.totalQuestions,0),topScoreAnswers=attempts.reduce((n,a)=>n+a.topScoreAnswers,0),points=attempts.reduce((n,a)=>n+a.points,0),maxPoints=attempts.reduce((n,a)=>n+a.maxPoints,0);
 return{attempts:attempts.length,questionsAnswered,topScoreAnswers,points,maxPoints,accuracy:maxPoints?Math.round(points/maxPoints*100):0,recentAttempts:attempts.slice(0,8)};
}
export async function clearPracticeProgress():Promise<void>{await AsyncStorage.removeItem(STORAGE_KEY);}
