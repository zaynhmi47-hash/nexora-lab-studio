import AsyncStorage from "@react-native-async-storage/async-storage";
import type { PracticeAttempt } from "@/lib/progress-store";
const KEY="@cpns-battle/study-plan/v1";
export type StudyPlan={dailyQuestionTarget:number;weeklySessionTarget:number;studyDays:number[];studyTime:string;updatedAt:number};
export const DEFAULT_STUDY_PLAN:StudyPlan={dailyQuestionTarget:15,weeklySessionTarget:5,studyDays:[1,2,3,4,5,6],studyTime:"19:00",updatedAt:0};
const TIMES=["06:00","12:00","18:00","19:00","20:00","21:00"];
function validPlan(value:unknown):value is StudyPlan{
 if(!value||typeof value!=="object")return false;const v=value as Record<string,unknown>;
 return Number.isInteger(v.dailyQuestionTarget)&&Number(v.dailyQuestionTarget)>=5&&Number(v.dailyQuestionTarget)<=100&&Number.isInteger(v.weeklySessionTarget)&&Number(v.weeklySessionTarget)>=1&&Number(v.weeklySessionTarget)<=14&&Array.isArray(v.studyDays)&&v.studyDays.every(d=>Number.isInteger(d)&&Number(d)>=0&&Number(d)<=6)&&typeof v.studyTime==="string"&&TIMES.includes(v.studyTime);
}
export async function getStudyPlan():Promise<StudyPlan>{
 try{const raw=await AsyncStorage.getItem(KEY);if(!raw)return DEFAULT_STUDY_PLAN;const value:unknown=JSON.parse(raw);return validPlan(value)?{...value,studyDays:[...value.studyDays]}:DEFAULT_STUDY_PLAN;}catch{return DEFAULT_STUDY_PLAN;}
}
export async function saveStudyPlan(input:Omit<StudyPlan,"updatedAt">):Promise<StudyPlan>{
 const plan:StudyPlan={...input,studyDays:[...new Set(input.studyDays)].sort((a,b)=>a-b),updatedAt:Date.now()};
 if(!validPlan(plan))throw new Error("Invalid study plan");
 await AsyncStorage.setItem(KEY,JSON.stringify(plan));return plan;
}
function localDayKey(date:Date){return date.getFullYear()+"-"+String(date.getMonth()+1).padStart(2,"0")+"-"+String(date.getDate()).padStart(2,"0");}
function mondayStart(date:Date){const d=new Date(date.getFullYear(),date.getMonth(),date.getDate());d.setDate(d.getDate()-(d.getDay()+6)%7);return d;}
export function getStudyMetrics(attempts:PracticeAttempt[],now=new Date()){
 const today=localDayKey(now),weekStart=mondayStart(now).getTime(),todayAttempts=attempts.filter(a=>localDayKey(new Date(a.completedAt))===today);
 const todayQuestions=todayAttempts.reduce((sum,a)=>sum+a.totalQuestions,0);
 const weeklySessions=attempts.filter(a=>a.completedAt>=weekStart&&a.completedAt<=now.getTime()).length;
 const activeDays=new Set(attempts.map(a=>localDayKey(new Date(a.completedAt))));
 let streak=0;const cursor=new Date(now.getFullYear(),now.getMonth(),now.getDate());
 if(!activeDays.has(localDayKey(cursor)))cursor.setDate(cursor.getDate()-1);
 while(activeDays.has(localDayKey(cursor))&&streak<366){streak++;cursor.setDate(cursor.getDate()-1);}
 return{todayQuestions,todaySessions:todayAttempts.length,weeklySessions,streak,todayComplete:todayQuestions};
}
export function isScheduledToday(plan:StudyPlan,date=new Date()){return plan.studyDays.includes(date.getDay());}
