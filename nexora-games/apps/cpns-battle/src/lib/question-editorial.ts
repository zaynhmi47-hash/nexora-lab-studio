import type { PracticeQuestion } from "@/data/questions";
import type { QuestionSource } from "@/lib/question-content-store";

export interface EditorialFinding { code: string; severity: "error" | "warning" | "info"; message: string; }
export interface EditorialReport { questionId: string; findings: EditorialFinding[]; score: number; publishable: boolean; }
const normalize = (value: string) => value.toLocaleLowerCase("id-ID").normalize("NFKD").replace(/[\\u0300-\\u036f]/g,"").replace(/[^a-z0-9 ]/g," ").replace(/\\s+/g," ").trim();
const tokens = (value: string) => new Set(normalize(value).split(" ").filter(word=>word.length>2));
function similarity(a: string,b: string): number {
 const left=tokens(a),right=tokens(b);if(!left.size||!right.size)return 0;
 let intersection=0;for(const token of left)if(right.has(token))intersection++;
 return intersection/(left.size+right.size-intersection);
}
export function inspectEditorial(question: PracticeQuestion, source: QuestionSource | undefined, bank: PracticeQuestion[] = []): EditorialReport {
 const findings:EditorialFinding[]=[];
 const add=(code:string,severity:EditorialFinding["severity"],message:string)=>findings.push({code,severity,message});
 const prompt=question.prompt.trim();
 if(prompt.length<35)add("PROMPT_TOO_SHORT","warning","Pernyataan soal sangat singkat; periksa apakah konteks sudah cukup.");
 if(prompt.length>700)add("PROMPT_TOO_LONG","warning","Pernyataan soal panjang; pertimbangkan pemecahan atau penyederhanaan.");
 if(/\\b(paling tepat|yang benar|berikut)\\b/i.test(prompt) && !/[?…]$|\\.\\.\\.$/.test(prompt))add("UNCLEAR_STEM","warning","Periksa apakah instruksi pertanyaan dan tanda akhirnya jelas.");
 if(/\\b(dan lain lain|dll|dsb|sebagainya)\\b/i.test(prompt))add("VAGUE_REFERENCE","warning","Hindari rujukan umum seperti 'dll.' atau 'sebagainya' dalam pokok soal.");
 if(/\\b(selalu|tidak pernah|semua|pasti)\\b/i.test(prompt))add("ABSOLUTE_WORDING","warning","Kata absolut terdeteksi; pastikan tidak membuat soal menjadi ambigu.");
 if(!source?.title.trim()||!source.publisher.trim())add("SOURCE_MISSING","error","Judul sumber dan penerbit wajib dilengkapi.");
 if(source?.url && !/^https?:\\/\\//i.test(source.url))add("SOURCE_URL_INVALID","warning","URL sumber harus menggunakan http:// atau https://.");
 if(!source?.reference?.trim())add("SOURCE_REFERENCE_MISSING","warning","Tambahkan halaman, bab, pasal, atau bagian sumber.");
 for(const option of question.options){if(normalize(option.text)===normalize(prompt))add("OPTION_REPEATS_STEM","warning","Salah satu opsi mengulang pokok soal.");}
 const matches=bank.filter(item=>item.id!==question.id).map(item=>({item,score:similarity(prompt,item.prompt)})).filter(match=>match.score>=0.72).sort((a,b)=>b.score-a.score).slice(0,3);
 for(const match of matches)add("SIMILAR_PROMPT","warning",`Kemiripan tinggi dengan ${match.item.id} (${Math.round(match.score*100)}%). Periksa apakah menguji kompetensi yang sama.`);
 const errors=findings.filter(item=>item.severity==="error").length,warnings=findings.filter(item=>item.severity==="warning").length;
 return{questionId:question.id,findings,score:Math.max(0,100-errors*35-warnings*8),publishable:errors===0};
}
