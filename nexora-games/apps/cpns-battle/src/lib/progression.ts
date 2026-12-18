import { getPracticeAttempts,type PracticeAttempt } from "@/lib/progress-store";
import { getStudyPlan } from "@/lib/study-plan";
import { getReviewCards } from "@/lib/review-store";
export interface Achievement{id:string;title:string;description:string;icon:string;unlocked:boolean;unlockedAt?:number;progress:number;target:number}
export interface DailyMission{id:string;title:string;description:string;progress:number;target:number;completed:boolean}
export interface ProgressionSnapshot{xp:number;level:number;levelTitle:string;levelProgress:number;xpToNextLevel:number;currentStreak:number;longestStreak:number;earnedAchievements:number;totalAchievements:number;achievements:Achievement[];missions:DailyMission[];completedMissions:number;totalMissions:number;reviewedCards:number;masteredCards:number}
const DAY=86400000;
function dayKey(t:number){const d=new Date(t);return d.getFullYear()+"-"+d.getMonth()+"-"+d.getDate()}
function streakStats(attempts:PracticeAttempt[],now:Date){const days=[...new Set(attempts.map(a=>dayKey(a.completedAt)))].sort((a,b)=>new Date(a).getTime()-new Date(b).getTime());let longest=0,run=0,prev:number|undefined;for(const key of days){const stamp=new Date(key).getTime();run=prev!==undefined&&stamp-prev===DAY?run+1:1;longest=Math.max(longest,run);prev=stamp}const active=new Set(days),cursor=new Date(now.getFullYear(),now.getMonth(),now.getDate());if(!active.has(dayKey(now.getTime())))cursor.setDate(cursor.getDate()-1);let current=0;while(active.has(dayKey(cursor.getTime()))&&current<366){current++;cursor.setDate(cursor.getDate()-1)}return{current,longest}}
function firstAt(attempts:PracticeAttempt[],count:number,mode:"sessions"|"questions"){let total=0;for(const a of [...attempts].sort((x,y)=>x.completedAt-y.completedAt)){total+=mode==="sessions"?1:a.totalQuestions;if(total>=count)return a.completedAt}return undefined}
function streakAt(attempts:PracticeAttempt[],target:number){const days=[...new Set(attempts.map(a=>dayKey(a.completedAt)))].sort((a,b)=>new Date(a).getTime()-new Date(b).getTime());let run=0,prev:number|undefined;for(const key of days){const stamp=new Date(key).getTime();run=prev!==undefined&&stamp-prev===DAY?run+1:1;if(run>=target)return stamp;prev=stamp}return undefined}
function categoryAt(attempts:PracticeAttempt[],category:"TWK"|"TIU"|"TKP",target:number){let total=0;for(const a of [...attempts].sort((x,y)=>x.completedAt-y.completedAt)){total+=(a.questionResults??[]).filter(q=>q.category===category).length;if(total>=target)return a.completedAt}return undefined}
export async function getProgressionSnapshot(now=new Date()):Promise<ProgressionSnapshot>{
 const [attempts,plan,cards]=await Promise.all([getPracticeAttempts(),getStudyPlan(),getReviewCards()]);
 const streak=streakStats(attempts,now),questions=attempts.reduce((n,a)=>n+a.totalQuestions,0),results=attempts.flatMap(a=>a.questionResults??[]);
 const high=attempts.filter(a=>a.maxPoints>0&&a.points/a.maxPoints>=.8).length,reviewed=cards.reduce((n,c)=>n+c.reviewCount,0),mastered=cards.filter(c=>c.lastScore>=80&&c.reviewCount>=3).length;
 const xp=questions*10+attempts.length*20+high*15+reviewed*5,level=Math.floor(xp/250)+1,start=(level-1)*250,end=level*250;
 const categoryCount=(c:"TWK"|"TIU"|"TKP")=>results.filter(q=>q.category===c).length;
 const achievements:Achievement[]=[
 {id:"first-session",title:"Langkah Pertama",description:"Selesaikan sesi latihan pertama.",icon:"✦",unlocked:attempts.length>=1,unlockedAt:firstAt(attempts,1,"sessions"),progress:Math.min(attempts.length,1),target:1},
 {id:"ten-sessions",title:"Konsisten Berlatih",description:"Selesaikan 10 sesi latihan.",icon:"▦",unlocked:attempts.length>=10,unlockedAt:firstAt(attempts,10,"sessions"),progress:Math.min(attempts.length,10),target:10},
 {id:"hundred-questions",title:"Seratus Langkah",description:"Jawab 100 soal latihan.",icon:"◎",unlocked:questions>=100,unlockedAt:firstAt(attempts,100,"questions"),progress:Math.min(questions,100),target:100},
 {id:"five-hundred",title:"Pembelajar Tangguh",description:"Jawab 500 soal latihan.",icon:"◆",unlocked:questions>=500,unlockedAt:firstAt(attempts,500,"questions"),progress:Math.min(questions,500),target:500},
 {id:"three-day-streak",title:"Mulai Terbentuk",description:"Belajar selama 3 hari berturut-turut.",icon:"↗",unlocked:streak.longest>=3,unlockedAt:streakAt(attempts,3),progress:Math.min(streak.longest,3),target:3},
 {id:"seven-day-streak",title:"Ritme Terjaga",description:"Belajar selama 7 hari berturut-turut.",icon:"⚡",unlocked:streak.longest>=7,unlockedAt:streakAt(attempts,7),progress:Math.min(streak.longest,7),target:7},
 {id:"twk-explorer",title:"Penjaga Wawasan",description:"Selesaikan 30 soal TWK.",icon:"◈",unlocked:categoryCount("TWK")>=30,unlockedAt:categoryAt(attempts,"TWK",30),progress:Math.min(categoryCount("TWK"),30),target:30},
 {id:"tiu-explorer",title:"Penalar Kritis",description:"Selesaikan 30 soal TIU.",icon:"⌁",unlocked:categoryCount("TIU")>=30,unlockedAt:categoryAt(attempts,"TIU",30),progress:Math.min(categoryCount("TIU"),30),target:30},
 {id:"tkp-explorer",title:"Karakter Unggul",description:"Selesaikan 30 soal TKP.",icon:"♡",unlocked:categoryCount("TKP")>=30,unlockedAt:categoryAt(attempts,"TKP",30),progress:Math.min(categoryCount("TKP"),30),target:30},
 {id:"retention-master",title:"Ingatan Terlatih",description:"Kuasai 5 soal melalui pengulangan konsisten.",icon:"↻",unlocked:mastered>=5,progress:Math.min(mastered,5),target:5}
 ];
 const todayKey=dayKey(now.getTime()),todayAttempts=attempts.filter(a=>dayKey(a.completedAt)===todayKey),todayQuestions=todayAttempts.reduce((n,a)=>n+a.totalQuestions,0);
 const due=cards.filter(c=>c.dueAt<=now.getTime()),todayStart=new Date(now.getFullYear(),now.getMonth(),now.getDate()).getTime();
 const reviewedToday=cards.filter(c=>c.lastReviewedAt>=todayStart).length;
 const missions:DailyMission[]=[
 {id:"questions",title:"Target soal harian",description:"Penuhi target soal harian dari rencana belajar.",progress:todayQuestions,target:plan.dailyQuestionTarget,completed:todayQuestions>=plan.dailyQuestionTarget},
 {id:"session",title:"Satu sesi fokus",description:"Selesaikan minimal satu sesi latihan hari ini.",progress:todayAttempts.length,target:1,completed:todayAttempts.length>=1},
 {id:"retention",title:"Jaga ingatan",description:"Tinjau soal yang sudah jatuh tempo.",progress:reviewedToday,target:Math.max(1,Math.min(3,due.length)),completed:due.length===0||reviewedToday>0}
 ];
 const completedMissions=missions.filter(m=>m.completed).length,titles=["Pemula","Perintis","Tekun","Terampil","Unggul","Ahli","Master"];
 return{xp,level,levelTitle:titles[Math.min(titles.length-1,Math.floor((level-1)/2))],levelProgress:Math.round((xp-start)/(end-start)*100),xpToNextLevel:end-xp,currentStreak:streak.current,longestStreak:streak.longest,earnedAchievements:achievements.filter(a=>a.unlocked).length,totalAchievements:achievements.length,achievements,missions,completedMissions,totalMissions:missions.length,reviewedCards:reviewed,masteredCards:mastered}
}