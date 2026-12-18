import type { PracticeQuestion, ExamCategory } from "@/data/questions";

export interface QuestionQualityIssue {
  questionId: string;
  severity: "error" | "warning";
  message: string;
}

export interface QuestionQualityReport {
  total: number;
  valid: number;
  errors: number;
  warnings: number;
  issues: QuestionQualityIssue[];
  byCategory: Record<ExamCategory, number>;
  byDifficulty: Record<PracticeQuestion["difficulty"], number>;
  metadataCoverage: number;
}

export function inspectQuestionBank(questions: PracticeQuestion[]): QuestionQualityReport {
  const issues: QuestionQualityIssue[] = [];
  const ids = new Set<string>();
  const byCategory: Record<ExamCategory, number> = { TWK: 0, TIU: 0, TKP: 0 };
  const byDifficulty: Record<PracticeQuestion["difficulty"], number> = { Mudah: 0, Menengah: 0, Sulit: 0 };
  let metadataComplete = 0;

  const add = (questionId: string, severity: "error" | "warning", message: string) => {
    issues.push({ questionId, severity, message });
  };

  for (const question of questions) {
    if (ids.has(question.id)) add(question.id, "error", "ID soal duplikat.");
    ids.add(question.id);
    byCategory[question.category] += 1;
    byDifficulty[question.difficulty] += 1;

    if (!question.prompt?.trim()) add(question.id, "error", "Pernyataan soal kosong.");
    if (!question.topic?.trim()) add(question.id, "error", "Topik belum diisi.");
    if (!question.explanation?.trim()) add(question.id, "error", "Pembahasan belum tersedia.");
    if (!question.subtopic?.trim()) add(question.id, "warning", "Subtopik belum diisi.");
    if (!question.skills?.length) add(question.id, "warning", "Metadata kompetensi belum diisi.");
    if (question.subtopic?.trim() && question.skills?.length) metadataComplete += 1;

    if (!Array.isArray(question.options) || question.options.length !== 5) {
      add(question.id, "error", "Soal harus memiliki tepat lima opsi jawaban.");
      continue;
    }
    const optionIds = question.options.map((option) => option.id);
    if (new Set(optionIds).size !== optionIds.length) add(question.id, "error", "ID opsi jawaban harus unik.");
    if (question.options.some((option) => !option.text?.trim() || !Number.isFinite(option.score) || option.score < 0 || option.score > 5)) {
      add(question.id, "error", "Teks atau bobot skor opsi tidak valid.");
    }
    if (question.category !== "TKP") {
      const correct = question.options.filter((option) => option.score === 5).length;
      if (correct !== 1 || question.options.some((option) => option.score !== 0 && option.score !== 5)) {
        add(question.id, "error", "TWK/TIU harus memiliki satu jawaban benar dengan skor 5.");
      }
    } else {
      if (question.options.some((option) => !Number.isInteger(option.score) || option.score < 1)) {
        add(question.id, "error", "Skor opsi TKP harus berupa bilangan bulat 1–5.");
      }
      if (!question.options.some((option) => option.score === 5)) {
        add(question.id, "error", "TKP harus memiliki setidaknya satu opsi bernilai 5.");
      }
    }
  }

  const errors = issues.filter((issue) => issue.severity === "error").length;
  return {
    total: questions.length,
    valid: questions.length - new Set(issues.filter((issue) => issue.severity === "error").map((issue) => issue.questionId)).size,
    errors,
    warnings: issues.filter((issue) => issue.severity === "warning").length,
    issues,
    byCategory,
    byDifficulty,
    metadataCoverage: questions.length ? Math.round((metadataComplete / questions.length) * 100) : 0,
  };
}
