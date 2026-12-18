import { CATEGORY_LABELS, QUESTION_BANK, type ExamCategory, type PracticeQuestion } from "@/data/questions";
import { EXPANDED_QUESTIONS } from "@/data/question-expansion";
import { inspectQuestionBank } from "@/lib/question-quality";
const BUILT_IN_QUESTIONS: PracticeQuestion[] = [...QUESTION_BANK, ...EXPANDED_QUESTIONS];
let ALL_QUESTIONS: PracticeQuestion[] = [...BUILT_IN_QUESTIONS];
export function setManagedApprovedQuestions(questions: PracticeQuestion[]): void { ALL_QUESTIONS = [...BUILT_IN_QUESTIONS, ...questions]; }
export type QuestionDifficulty = PracticeQuestion["difficulty"];
export interface QuestionBankFilter { category?: ExamCategory | "CAMPURAN"; difficulty?: QuestionDifficulty | "SEMUA"; topic?: string; subtopic?: string; search?: string; limit?: number; shuffle?: boolean; }
export interface QuestionBankStats { total: number; byCategory: Record<ExamCategory, number>; byDifficulty: Record<QuestionDifficulty, number>; topics: string[]; subtopics: string[]; }
function normalize(value: string): string { return value.trim().toLocaleLowerCase("id-ID"); }
export function getQuestions(filter: QuestionBankFilter = {}): PracticeQuestion[] {
 const topic=filter.topic?normalize(filter.topic):"",subtopic=filter.subtopic?normalize(filter.subtopic):"",search=filter.search?normalize(filter.search):"";
 let result=ALL_QUESTIONS.filter(question=>{
  if(filter.category&&filter.category!=="CAMPURAN"&&question.category!==filter.category)return false;
  if(filter.difficulty&&filter.difficulty!=="SEMUA"&&question.difficulty!==filter.difficulty)return false;
  if(topic&&!normalize(question.topic).includes(topic))return false;
  if(subtopic&&!normalize(question.subtopic??"").includes(subtopic))return false;
  if(search){const searchable=[question.prompt,question.topic,question.subtopic??"",...(question.skills??[]),question.explanation,CATEGORY_LABELS[question.category],...question.options.map(option=>option.text)].join(" ");if(!normalize(searchable).includes(search))return false;}
  return true;
 });
 if(filter.shuffle)result=shuffleQuestions(result);
 if(typeof filter.limit==="number"&&Number.isFinite(filter.limit))result=result.slice(0,Math.max(0,Math.floor(filter.limit)));
 return result;
}
export function shuffleQuestions<T>(items:readonly T[]):T[]{const result=[...items];for(let index=result.length-1;index>0;index--){const swapIndex=Math.floor(Math.random()*(index+1));[result[index],result[swapIndex]]=[result[swapIndex],result[index]];}return result;}
export function getQuestionBankQualityReport(){return inspectQuestionBank(ALL_QUESTIONS);}
export function getQuestionBankStats():QuestionBankStats{
 const byCategory:Record<ExamCategory,number>={TWK:0,TIU:0,TKP:0},byDifficulty:Record<QuestionDifficulty,number>={Mudah:0,Menengah:0,Sulit:0},topics=new Set<string>(),subtopics=new Set<string>();
 for(const question of ALL_QUESTIONS){byCategory[question.category]+=1;byDifficulty[question.difficulty]+=1;topics.add(question.topic);if(question.subtopic)subtopics.add(question.subtopic);}
 return{total:ALL_QUESTIONS.length,byCategory,byDifficulty,topics:[...topics].sort((a,b)=>a.localeCompare(b,"id")),subtopics:[...subtopics].sort((a,b)=>a.localeCompare(b,"id"))};
}
export function getQuestionById(id:string):PracticeQuestion|undefined{return ALL_QUESTIONS.find(question=>question.id===id);}
