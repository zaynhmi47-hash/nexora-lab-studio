import AsyncStorage from "@react-native-async-storage/async-storage";
import type { PracticeQuestion } from "@/data/questions";
import { inspectQuestionBank } from "@/lib/question-quality";
import { setManagedApprovedQuestions } from "@/lib/question-bank";

const STORAGE_KEY = "@cpns-battle/question-content/v1";
export type QuestionStatus = "draft" | "review" | "approved" | "archived";
export interface ManagedQuestion { question: PracticeQuestion; status: QuestionStatus; version: number; createdAt: string; updatedAt: string; reviewedAt?: string; }
export interface ImportReport { accepted: number; rejected: number; duplicates: string[]; issues: Array<{ questionId: string; severity: "error" | "warning"; message: string }>; }
const isRecord = (value: unknown): value is Record<string, unknown> => Boolean(value && typeof value === "object" && !Array.isArray(value));
const validQuestion = (value: unknown): value is PracticeQuestion => {
  if (!isRecord(value)) return false;
  if (typeof value.id !== "string" || !value.id.trim() || !["TWK","TIU","TKP"].includes(String(value.category))) return false;
  if (typeof value.topic !== "string" || typeof value.prompt !== "string" || typeof value.explanation !== "string") return false;
  if (!["Mudah","Menengah","Sulit"].includes(String(value.difficulty)) || !Array.isArray(value.options)) return false;
  return value.options.every(option => isRecord(option) && typeof option.id === "string" && typeof option.text === "string" && typeof option.score === "number");
};
export async function getManagedQuestions(): Promise<ManagedQuestion[]> {
  const raw = await AsyncStorage.getItem(STORAGE_KEY);
  if (!raw) return [];
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item): item is ManagedQuestion => isRecord(item) && validQuestion(item.question) && ["draft","review","approved","archived"].includes(String(item.status)) && Number.isInteger(item.version) && typeof item.createdAt === "string" && typeof item.updatedAt === "string");
  } catch { return []; }
}
export async function hydrateApprovedQuestions(): Promise<void> {
  const records = await getManagedQuestions();
  setManagedApprovedQuestions(records.filter(item => item.status === "approved").map(item => item.question));
}
async function persist(items: ManagedQuestion[]): Promise<void> { await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(items)); }
export async function importQuestionPayload(payload: string, existingIds: string[]): Promise<ImportReport> {
  let parsed: unknown;
  try { parsed = JSON.parse(payload); } catch { throw new Error("JSON tidak valid. Periksa tanda kutip, koma, dan kurung."); }
  const rawItems = Array.isArray(parsed) ? parsed : isRecord(parsed) && Array.isArray(parsed.questions) ? parsed.questions : null;
  if (!rawItems) throw new Error("Format harus berupa array soal atau objek { questions: [...] }.");
  const current = await getManagedQuestions();
  const known = new Set([...existingIds, ...current.map(item => item.question.id)]);
  const candidates: PracticeQuestion[] = [], duplicates: string[] = [], issues: ImportReport["issues"] = [];
  let rejected = 0;
  rawItems.forEach((item, index) => {
    if (!validQuestion(item)) { rejected += 1; issues.push({ questionId: String(index + 1), severity: "error", message: "Struktur soal tidak lengkap atau tipe data tidak sesuai." }); return; }
    if (known.has(item.id)) { rejected += 1; duplicates.push(item.id); issues.push({ questionId: item.id, severity: "error", message: "ID sudah digunakan oleh bank soal atau konten lokal." }); return; }
    known.add(item.id); candidates.push(item);
  });
  const quality = inspectQuestionBank(candidates);
  issues.push(...quality.issues);
  const invalidIds = new Set(quality.issues.filter(issue => issue.severity === "error").map(issue => issue.questionId));
  const accepted = candidates.filter(question => !invalidIds.has(question.id));
  rejected += candidates.length - accepted.length;
  const now = new Date().toISOString();
  await persist([...current, ...accepted.map(question => ({ question, status: "draft" as const, version: 1, createdAt: now, updatedAt: now }))]);
  return { accepted: accepted.length, rejected, duplicates, issues };
}
export async function setQuestionStatus(id: string, status: QuestionStatus): Promise<void> {
  const items = await getManagedQuestions(), now = new Date().toISOString();
  const next = items.map(item => item.question.id === id ? { ...item, status, version: item.version + 1, updatedAt: now, ...(status === "approved" || status === "review" ? { reviewedAt: now } : {}) } : item);
  if (!next.some(item => item.question.id === id)) throw new Error("Soal tidak ditemukan.");
  await persist(next);
  await hydrateApprovedQuestions();
}
export async function removeManagedQuestion(id: string): Promise<void> {
  const items = await getManagedQuestions();
  await persist(items.filter(item => item.question.id !== id));
  await hydrateApprovedQuestions();
}
export async function exportManagedQuestions(): Promise<string> {
  const items = await getManagedQuestions();
  return JSON.stringify({ schemaVersion: 1, exportedAt: new Date().toISOString(), questions: items.map(item => ({ ...item.question, contentStatus: item.status, version: item.version })) }, null, 2);
}
