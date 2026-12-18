import AsyncStorage from "@react-native-async-storage/async-storage";
import type { PracticeQuestion } from "@/data/questions";
import { inspectQuestionBank } from "@/lib/question-quality";
import { setManagedApprovedQuestions, getQuestions } from "@/lib/question-bank";
import { inspectEditorial } from "@/lib/question-editorial";

const STORAGE_KEY = "@cpns-battle/question-content/v1";
export type QuestionStatus = "draft" | "review" | "approved" | "archived";
export interface QuestionSource { title: string; publisher: string; url?: string; reference?: string; accessedAt: string; }
export interface QuestionRevision { version: number; changedAt: string; changeNote: string; question: PracticeQuestion; source?: QuestionSource; }

export interface EditorialReview { reviewer: string; decision: "submitted" | "approved" | "rejected" | "changes_requested"; note: string; reviewedAt: string; version: number; }
export interface ManagedQuestion { question: PracticeQuestion; status: QuestionStatus; version: number; createdAt: string; updatedAt: string; reviewedAt?: string; source?: QuestionSource; revisions?: QuestionRevision[]; editorialReviews?: EditorialReview[]; }
export interface ImportReport { accepted: number; rejected: number; duplicates: string[]; issues: Array<{ questionId: string; severity: "error" | "warning"; message: string }>; }
const isRecord = (value: unknown): value is Record<string, unknown> => Boolean(value && typeof value === "object" && !Array.isArray(value));
export const validQuestion = (value: unknown): value is PracticeQuestion => {
 if (!isRecord(value) || typeof value.id !== "string" || !value.id.trim() || !["TWK","TIU","TKP"].includes(String(value.category))) return false;
 if (typeof value.topic !== "string" || typeof value.prompt !== "string" || typeof value.explanation !== "string" || !["Mudah","Menengah","Sulit"].includes(String(value.difficulty)) || !Array.isArray(value.options)) return false;
 return value.options.every(option => isRecord(option) && typeof option.id === "string" && typeof option.text === "string" && typeof option.score === "number");
};
function validManaged(value: unknown): value is ManagedQuestion {
 return isRecord(value) && validQuestion(value.question) && ["draft","review","approved","archived"].includes(String(value.status)) && Number.isInteger(value.version) && typeof value.createdAt === "string" && typeof value.updatedAt === "string";
}
export async function getManagedQuestions(): Promise<ManagedQuestion[]> {
 const raw=await AsyncStorage.getItem(STORAGE_KEY); if(!raw)return [];
 try { const parsed:unknown=JSON.parse(raw); return Array.isArray(parsed)?parsed.filter(validManaged):[]; } catch { return []; }
}
export async function hydrateApprovedQuestions(): Promise<void> {
 const records=await getManagedQuestions(); setManagedApprovedQuestions(records.filter(item=>item.status==="approved").map(item=>item.question));
}
async function persist(items:ManagedQuestion[]):Promise<void>{await AsyncStorage.setItem(STORAGE_KEY,JSON.stringify(items));}
export async function importQuestionPayload(payload:string,existingIds:string[]):Promise<ImportReport>{
 let parsed:unknown;try{parsed=JSON.parse(payload);}catch{throw new Error("JSON tidak valid. Periksa tanda kutip, koma, dan kurung.");}
 const rawItems=Array.isArray(parsed)?parsed:isRecord(parsed)&&Array.isArray(parsed.questions)?parsed.questions:null;
 if(!rawItems)throw new Error("Format harus berupa array soal atau objek { questions: [...] }.");
 const current=await getManagedQuestions(),known=new Set([...existingIds,...current.map(item=>item.question.id)]);
 const candidates:PracticeQuestion[]=[],duplicates:string[]=[],issues:ImportReport["issues"]=[];let rejected=0;
 rawItems.forEach((item,index)=>{if(!validQuestion(item)){rejected++;issues.push({questionId:String(index+1),severity:"error",message:"Struktur soal tidak lengkap atau tipe data tidak sesuai."});return;}if(known.has(item.id)){rejected++;duplicates.push(item.id);issues.push({questionId:item.id,severity:"error",message:"ID sudah digunakan."});return;}known.add(item.id);candidates.push(item);});
 const quality=inspectQuestionBank(candidates);issues.push(...quality.issues);
 const invalidIds=new Set(quality.issues.filter(issue=>issue.severity==="error").map(issue=>issue.questionId));
 const accepted=candidates.filter(question=>!invalidIds.has(question.id)),now=new Date().toISOString();
 rejected+=candidates.length-accepted.length;
 await persist([...current,...accepted.map(question=>({question,status:"draft" as const,version:1,createdAt:now,updatedAt:now,revisions:[]}))]);
 return{accepted:accepted.length,rejected,duplicates,issues};
}
export async function saveAuthoredQuestion(question:PracticeQuestion,source:QuestionSource,changeNote:string,existingId?:string):Promise<ManagedQuestion>{
 if(!validQuestion(question))throw new Error("Struktur soal tidak valid.");
 if(!source.title.trim()||!source.publisher.trim()||!source.accessedAt.trim())throw new Error("Judul sumber, penerbit, dan tanggal akses wajib diisi.");
 const current=await getManagedQuestions(),existing=existingId?current.find(item=>item.question.id===existingId):undefined;
 if(existingId&&!existing)throw new Error("Soal yang akan diedit tidak ditemukan.");
 if(!existingId&&current.some(item=>item.question.id===question.id))throw new Error("ID soal sudah digunakan.");
 if(existingId&&question.id!==existingId)throw new Error("ID soal tidak dapat diubah saat revisi.");
 const now=new Date().toISOString(),quality=inspectQuestionBank([question]);
 const errors=quality.issues.filter(issue=>issue.severity==="error");
 const revision:QuestionRevision={version:existing?existing.version:1,changedAt:now,changeNote:changeNote.trim()|| (existing?"Pembaruan konten":"Pembuatan soal"),question:existing?existing.question:question,source:existing?.source};
 const next:ManagedQuestion=existing?{...existing,question,source,status:"draft",version:existing.version+1,updatedAt:now,revisions:[...(existing.revisions??[]),revision]}:{question,source,status:"draft",version:1,createdAt:now,updatedAt:now,revisions:[]};
 if(errors.length)throw new Error("Soal belum lolos validasi: "+errors.slice(0,3).map(item=>item.message).join(" "));
 await persist(existing?current.map(item=>item.question.id===existingId?next:item):[...current,next]);
 await hydrateApprovedQuestions(); return next;
}
export async function setQuestionStatus(id:string,status:QuestionStatus,reviewerName="",reviewNote=""):Promise<void>{
 const items=await getManagedQuestions(),target=items.find(item=>item.question.id===id);
 if(!target)throw new Error("Soal tidak ditemukan.");
 if(status==="review" && target.status!=="draft")throw new Error("Hanya soal Draft yang dapat diajukan ke Review.");
 if(status==="approved" && target.status!=="review")throw new Error("Persetujuan hanya dapat diberikan pada soal berstatus Review.");
 if(status==="archived" && target.status!=="approved")throw new Error("Hanya soal Approved yang dapat diarsipkan.");
 if(status==="draft" && target.status!=="review" && target.status!=="archived")throw new Error("Perubahan ke Draft tidak diizinkan dari status ini.");
 const reviewer=reviewerName.trim();
 if((status==="review"||status==="approved"||status==="draft")&&!reviewer)throw new Error("Nama pengaju atau reviewer wajib dicatat.");
 if(status==="approved"&&!reviewNote.trim())throw new Error("Catatan keputusan reviewer wajib diisi.");
 if(status==="approved"){
  const quality=inspectQuestionBank([target.question]);
  if(quality.errors)throw new Error("Soal belum lolos validasi struktur.");
  const editorial=inspectEditorial(target.question,target.source,getQuestions());
  if(!editorial.publishable)throw new Error("Temuan editorial wajib diperbaiki sebelum publikasi.");
 }
 const now=new Date().toISOString(),decision=status==="approved"?"approved":status==="review"?"submitted":status==="draft"?"changes_requested":undefined;
 const next=items.map(item=>item.question.id===id?{...item,status,version:item.version+1,updatedAt:now,...(status==="approved"||status==="review"?{reviewedAt:now}:{}),...(decision?{editorialReviews:[...(item.editorialReviews??[]),{reviewer,decision,note:reviewNote.trim(),reviewedAt:now,version:item.version}]}:{})}:item);
 await persist(next);await hydrateApprovedQuestions();
}
export async function removeManagedQuestion(id:string):Promise<void>{const items=await getManagedQuestions();await persist(items.filter(item=>item.question.id!==id));await hydrateApprovedQuestions();}
export async function exportManagedQuestions():Promise<string>{const items=await getManagedQuestions();return JSON.stringify({schemaVersion:2,exportedAt:new Date().toISOString(),questions:items},null,2);}
