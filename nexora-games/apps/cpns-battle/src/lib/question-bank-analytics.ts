import type { ExamCategory, PracticeQuestion } from "@/data/questions";
import { getQuestions, getQuestionBankQualityReport } from "@/lib/question-bank";
export type CoverageLevel = "Kuat" | "Cukup" | "Perlu diperluas";
export interface CoverageRow { name:string; count:number; share:number; level:CoverageLevel; }
export interface DifficultyCoverage { category:ExamCategory; total:number; counts:Record<PracticeQuestion["difficulty"],number>; actual:Record<PracticeQuestion["difficulty"],number>; target:Record<PracticeQuestion["difficulty"],number>; }
export interface BankRecommendation { priority:"Tinggi"|"Sedang"|"Rendah"; title:string; detail:string; action:string; }
export interface QuestionBankAnalytics { total:number; categoryCoverage:CoverageRow[]; difficultyCoverage:DifficultyCoverage[]; topicCoverage:CoverageRow[]; subtopicCoverage:CoverageRow[]; skillCoverage:CoverageRow[]; metadataCoverage:number; quality:ReturnType<typeof getQuestionBankQualityReport>; recommendations:BankRecommendation[]; categoryBalance:number; difficultyBalance:number; }
const CATEGORIES:ExamCategory[]=["TWK","TIU","TKP"];
const DIFFICULTIES:PracticeQuestion["difficulty"][]=["Mudah","Menengah","Sulit"];
const TARGET:Record<PracticeQuestion["difficulty"],number>={Mudah:30,Menengah:50,Sulit:20};
function rows(map:Map<string,number>,total:number):CoverageRow[]{return [...map.entries()].map(([name,count])=>({name,count,share:total?Math.round(count/total*100):0,level:(total&&count/total>=.2?"Kuat":total&&count/total>=.1?"Cukup":"Perlu diperluas") as CoverageLevel})).sort((a,b)=>a.count-b.count||a.name.localeCompare(b.name,"id"));}
function balance(values:number[]):number{const total=values.reduce((a,b)=>a+b,0);if(!total||values.length<2)return 0;const expected=total/values.length;const deviation=values.reduce((sum,value)=>sum+Math.abs(value-expected),0);return Math.max(0,Math.round(100*(1-deviation/(2*total))));}
export function analyzeQuestionBank(questions:PracticeQuestion[]=getQuestions()):QuestionBankAnalytics{
 const categories=new Map<string,number>(),topics=new Map<string,number>(),subtopics=new Map<string,number>(),skills=new Map<string,number>();
 const byCategory=new Map<ExamCategory,Record<PracticeQuestion["difficulty"],number>>();
 for(const category of CATEGORIES)byCategory.set(category,{Mudah:0,Menengah:0,Sulit:0});
 for(const q of questions){categories.set(q.category,(categories.get(q.category)??0)+1);topics.set(q.topic,(topics.get(q.topic)??0)+1);if(q.subtopic?.trim())subtopics.set(q.subtopic,(subtopics.get(q.subtopic)??0)+1);for(const skill of new Set(q.skills??[]))skills.set(skill,(skills.get(skill)??0)+1);const d=byCategory.get(q.category);if(d)d[q.difficulty]+=1;}
 const difficultyCoverage=CATEGORIES.map(category=>{const counts=byCategory.get(category)??{Mudah:0,Menengah:0,Sulit:0};const total=DIFFICULTIES.reduce((sum,key)=>sum+counts[key],0);const actual=Object.fromEntries(DIFFICULTIES.map(key=>[key,total?Math.round(counts[key]/total*100):0])) as DifficultyCoverage["actual"];return{category,total,counts,actual,target:{...TARGET}};});
 const categoryCoverage=CATEGORIES.map(category=>{const count=categories.get(category)??0;return{name:category,count,share:questions.length?Math.round(count/questions.length*100):0,level:count>=8?"Kuat" as const:count>=4?"Cukup" as const:"Perlu diperluas" as const};});
 const topicCoverage=rows(topics,questions.length),subtopicCoverage=rows(subtopics,questions.length),skillCoverage=rows(skills,questions.length);
 const metadataCoverage=questions.length?Math.round(questions.filter(q=>Boolean(q.subtopic?.trim()&&q.skills?.length)).length/questions.length*100):0;
 const quality=getQuestionBankQualityReport();const recommendations:BankRecommendation[]=[];
 for(const category of CATEGORIES){const count=categories.get(category)??0;if(count<8)recommendations.push({priority:count<4?"Tinggi":"Sedang",title:"Perluas bank "+category,detail:"Saat ini tersedia "+count+" soal "+category+"; target minimum operasional adalah 8 soal per kategori.",action:"Tambahkan "+Math.max(0,8-count)+" soal "+category+" dengan topik dan tingkat kesulitan yang belum terwakili."});}
 for(const row of topicCoverage.filter(item=>item.count<3))recommendations.push({priority:"Sedang",title:"Perkuat topik "+row.name,detail:"Topik ini baru memiliki "+row.count+" soal sehingga variasi latihan masih terbatas.",action:"Tambahkan variasi soal dengan konteks dan pola penalaran berbeda pada topik "+row.name+"."});
 for(const item of difficultyCoverage){if(item.total<3)continue;for(const difficulty of DIFFICULTIES){if(item.actual[difficulty]<item.target[difficulty]-15)recommendations.push({priority:difficulty==="Sulit"?"Tinggi":"Sedang",title:"Tambah soal "+difficulty.toLowerCase()+" "+item.category,detail:"Porsi "+difficulty.toLowerCase()+" saat ini "+item.actual[difficulty]+"%, sedangkan target bank adalah "+item.target[difficulty]+"%.",action:"Susun soal "+difficulty.toLowerCase()+" "+item.category+" untuk mendekatkan distribusi ke target."});}}
 if(metadataCoverage<90)recommendations.push({priority:"Sedang",title:"Lengkapi metadata kompetensi",detail:metadataCoverage+"% soal memiliki subtopik dan kompetensi.",action:"Lengkapi subtopik dan skills pada soal yang belum memiliki metadata."});
 if(quality.errors>0)recommendations.push({priority:"Tinggi",title:"Selesaikan temuan kualitas",detail:"Audit bank menemukan "+quality.errors+" kesalahan struktural.",action:"Perbaiki seluruh error sebelum soal dipublikasikan."});
 if(!recommendations.length)recommendations.push({priority:"Rendah",title:"Pertahankan mutu dan variasi",detail:"Tidak ditemukan kekurangan utama berdasarkan ambang analitik saat ini.",action:"Lakukan review berkala dan tambahkan konteks soal baru tanpa mengulang pola yang sama."});
 const order={Tinggi:0,Sedang:1,Rendah:2};recommendations.sort((a,b)=>order[a.priority]-order[b.priority]);
 const difficultyBalance=Math.round(difficultyCoverage.reduce((sum,item)=>sum+DIFFICULTIES.reduce((score,key)=>score+Math.max(0,100-Math.abs(item.actual[key]-item.target[key])*2),0)/3,0)/3);
 return{total:questions.length,categoryCoverage,difficultyCoverage,topicCoverage,subtopicCoverage,skillCoverage,metadataCoverage,quality,recommendations,categoryBalance:balance(CATEGORIES.map(c=>categories.get(c)??0)),difficultyBalance};
}
