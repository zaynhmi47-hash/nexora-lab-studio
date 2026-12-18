import type { ExamCategory, PracticeQuestion } from "@/data/questions";
export interface ExamScoreBreakdown {
 totalQuestions:number;
 answeredQuestions:number;
 unansweredQuestions:number;
 points:number;
 maxPoints:number;
 topScoreAnswers:number;
 percentage:number;
 byCategory:Array<{category:ExamCategory;total:number;answered:number;points:number;maxPoints:number;percentage:number}>;
}
export interface ExamAuditIssue {questionId:string;message:string;}
export function auditExamSet(questions:PracticeQuestion[]):ExamAuditIssue[]{
 const issues:ExamAuditIssue[]=[];const ids=new Set<string>();
 const add=(questionId:string,message:string)=>issues.push({questionId,message});
 if(!questions.length)add("exam","Sesi tidak memiliki soal.");
 for(const q of questions){
  if(!q.id?.trim())add(q.id??"unknown","ID soal kosong.");
  if(ids.has(q.id))add(q.id,"ID soal duplikat.");
  ids.add(q.id);
  if(!["TWK","TIU","TKP"].includes(q.category))add(q.id,"Kategori soal tidak valid.");
  if(!Array.isArray(q.options)||q.options.length!==5){add(q.id,"Setiap soal wajib memiliki tepat lima opsi.");continue;}
  const optionIds=q.options.map(o=>o.id);
  if(optionIds.some(id=>!id?.trim())||new Set(optionIds).size!==optionIds.length)add(q.id,"ID opsi kosong atau duplikat.");
  if(q.options.some(o=>!o.text?.trim()||!Number.isInteger(o.score)||o.score<0||o.score>5))add(q.id,"Teks atau skor opsi tidak valid (skor harus bilangan bulat 0–5).");
  if(q.category==="TKP"){
   if(q.options.some(o=>!Number.isInteger(o.score)||o.score<1||o.score>5))add(q.id,"Skor TKP harus bilangan bulat 1–5.");
   if(!q.options.some(o=>o.score===5))add(q.id,"TKP harus memiliki setidaknya satu opsi bernilai 5.");
  }else if(q.category==="TWK"||q.category==="TIU"){
   if(q.options.filter(o=>o.score===5).length!==1||q.options.some(o=>o.score!==0&&o.score!==5))add(q.id,"TWK/TIU wajib memiliki satu jawaban bernilai 5 dan opsi lain bernilai 0.");
  }
 }
 return issues;
}
export function calculateExamScore(questions:PracticeQuestion[],answers:Record<string,string>):ExamScoreBreakdown{
 const byCategory=(["TWK","TIU","TKP"] as ExamCategory[]).map(category=>{
  const subset=questions.filter(q=>q.category===category);
  const points=subset.reduce((sum,q)=>sum+(q.options.find(o=>o.id===answers[q.id])?.score??0),0);
  const maxPoints=subset.reduce((sum,q)=>sum+Math.max(...q.options.map(o=>o.score)),0);
  const answered=subset.filter(q=>q.options.some(o=>o.id===answers[q.id])).length;
  return{category,total:subset.length,answered,points,maxPoints,percentage:maxPoints?Math.round(points/maxPoints*100):0};
 });
 const points=byCategory.reduce((sum,item)=>sum+item.points,0);
 const maxPoints=byCategory.reduce((sum,item)=>sum+item.maxPoints,0);
 const answeredQuestions=questions.filter(q=>q.options.some(o=>o.id===answers[q.id])).length;
 const topScoreAnswers=questions.filter(q=>{const selected=q.options.find(o=>o.id===answers[q.id]);return Boolean(selected)&&selected!.score===Math.max(...q.options.map(o=>o.score));}).length;
 return{totalQuestions:questions.length,answeredQuestions,unansweredQuestions:questions.length-answeredQuestions,points,maxPoints,topScoreAnswers,percentage:maxPoints?Math.round(points/maxPoints*100):0,byCategory};
}
export function validateAttemptConsistency(input:{totalQuestions:number;points:number;maxPoints:number;topScoreAnswers:number;reviewSnapshot?:Array<{selectedScore:number;maxScore:number;selectedOptionId:string|null;bestOptionIds:string[]}>}):string[]{
 const issues:string[]=[];
 if(!Number.isInteger(input.totalQuestions)||input.totalQuestions<1)issues.push("Jumlah soal tidak valid.");
 if(!Number.isFinite(input.points)||input.points<0)issues.push("Total poin tidak valid.");
 if(!Number.isFinite(input.maxPoints)||input.maxPoints<=0||input.points>input.maxPoints)issues.push("Batas maksimum atau total poin tidak konsisten.");
 if(!Number.isInteger(input.topScoreAnswers)||input.topScoreAnswers<0||input.topScoreAnswers>input.totalQuestions)issues.push("Jumlah jawaban skor maksimum tidak valid.");
 if(input.reviewSnapshot){
  if(input.reviewSnapshot.length!==input.totalQuestions)issues.push("Jumlah snapshot tidak sama dengan jumlah soal.");
  const sum=input.reviewSnapshot.reduce((n,q)=>n+q.selectedScore,0);
  const max=input.reviewSnapshot.reduce((n,q)=>n+q.maxScore,0);
  const top=input.reviewSnapshot.filter(q=>q.selectedOptionId!==null&&q.bestOptionIds.includes(q.selectedOptionId)).length;
  if(sum!==input.points||max!==input.maxPoints||top!==input.topScoreAnswers)issues.push("Ringkasan skor tidak cocok dengan detail jawaban.");
  if(input.reviewSnapshot.some(q=>!Number.isFinite(q.selectedScore)||!Number.isFinite(q.maxScore)||q.maxScore<=0||q.selectedScore<0||q.selectedScore>q.maxScore||!Array.isArray(q.bestOptionIds)))issues.push("Snapshot jawaban berisi nilai di luar batas.");
 }
 return issues;
}
