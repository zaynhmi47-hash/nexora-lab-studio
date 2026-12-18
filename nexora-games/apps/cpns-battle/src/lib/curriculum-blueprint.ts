import type { ExamCategory, PracticeQuestion } from "@/data/questions";
import { getQuestions } from "@/lib/question-bank";

export type CompetencyIndicator = {
  id: string;
  category: ExamCategory;
  domain: string;
  title: string;
  description: string;
  topics: string[];
  subtopics: string[];
  skills: string[];
  targetQuestions: number;
};

export type IndicatorCoverage = CompetencyIndicator & {
  questionCount: number;
  questionIds: string[];
  coverage: "Terpenuhi" | "Sebagian" | "Kosong";
};

export type CurriculumMapping = {
  totalQuestions: number;
  mappedQuestions: number;
  unmappedQuestions: PracticeQuestion[];
  mappingRate: number;
  indicators: IndicatorCoverage[];
  byCategory: Record<ExamCategory, { total: number; mapped: number; indicators: number; covered: number }>;
  recommendations: { priority: "Tinggi" | "Sedang" | "Rendah"; title: string; detail: string }[];
};

// Blueprint editorial internal untuk pengembangan konten; bukan kisi-kisi resmi pemerintah.
export const COMPETENCY_BLUEPRINT: CompetencyIndicator[] = [
  { id:"TWK-PAN-01",category:"TWK",domain:"Ideologi negara",title:"Nilai dan penerapan Pancasila",description:"Memahami nilai setiap sila dan penerapannya dalam kehidupan berbangsa.",topics:["Pancasila"],subtopics:["Sila ketiga dan persatuan","Penerapan sila keempat"],skills:["pancasila","persatuan","musyawarah","demokrasi","pengambilan-keputusan"],targetQuestions:3 },
  { id:"TWK-UUD-01",category:"TWK",domain:"Konstitusi",title:"UUD 1945 dan kedaulatan",description:"Memahami prinsip konstitusi, kedaulatan, dan tata negara.",topics:["UUD 1945"],subtopics:["Kedaulatan rakyat"],skills:["konstitusi","kedaulatan","lembaga-negara"],targetQuestions:3 },
  { id:"TWK-UUD-02",category:"TWK",domain:"Konstitusi",title:"Hak dan kewajiban warga negara",description:"Memahami keseimbangan hak, kewajiban, dan tanggung jawab warga.",topics:["UUD 1945"],subtopics:["Hak dan kewajiban warga negara"],skills:["hak-warga-negara","tanggung-jawab"],targetQuestions:2 },
  { id:"TWK-NKRI-01",category:"TWK",domain:"Bentuk negara",title:"NKRI dan otonomi daerah",description:"Memahami persatuan negara dan penyelenggaraan otonomi dalam kerangka hukum nasional.",topics:["NKRI"],subtopics:["Otonomi daerah"],skills:["otonomi-daerah","tata-kelola","nkri"],targetQuestions:2 },
  { id:"TWK-BTI-01",category:"TWK",domain:"Keberagaman",title:"Bhinneka Tunggal Ika dan toleransi",description:"Menerapkan persatuan, toleransi, dan penghormatan terhadap keberagaman.",topics:["Bhinneka Tunggal Ika"],subtopics:["Makna Bhinneka Tunggal Ika","Toleransi dan keberagaman"],skills:["keberagaman","toleransi","inklusivitas"],targetQuestions:3 },
  { id:"TWK-INT-01",category:"TWK",domain:"Integritas",title:"Integritas dan anti-korupsi",description:"Mengidentifikasi konflik kepentingan, gratifikasi, dan tindakan antikorupsi.",topics:["Integritas"],subtopics:["Pelaporan pelanggaran","Anti-gratifikasi"],skills:["integritas","anti-korupsi","nasionalisme","kepentingan-publik"],targetQuestions:3 },
  { id:"TWK-INT-02",category:"TWK",domain:"Integritas",title:"Akuntabilitas dan kejujuran aparatur",description:"Menjaga akurasi pelaporan dan tanggung jawab atas tindakan.",topics:["Integritas"],subtopics:["Akuntabilitas aparatur"],skills:["akuntabilitas","anti-manipulasi"],targetQuestions:2 },
  { id:"TWK-BN-01",category:"TWK",domain:"Bela negara",title:"Bela negara dan partisipasi warga",description:"Memahami kontribusi warga dalam menjaga negara dan persatuan.",topics:["Bela Negara"],subtopics:["Kontribusi warga negara"],skills:["bela-negara","partisipasi-warga"],targetQuestions:2 },
  { id:"TWK-HAM-01",category:"TWK",domain:"Hak asasi manusia",title:"Perlindungan HAM dan nondiskriminasi",description:"Memahami prinsip perlindungan HAM dan penanganan pengaduan.",topics:["HAM"],subtopics:["Prinsip perlindungan HAM"],skills:["hak-asasi-manusia","non-diskriminasi","pengaduan"],targetQuestions:2 },

  { id:"TIU-NUM-01",category:"TIU",domain:"Kemampuan numerik",title:"Aritmetika dan operasi hitung",description:"Menyelesaikan persoalan aritmetika dasar dan operasi bilangan.",topics:["Aritmetika","Numerik"],subtopics:["Perbandingan berbalik nilai","Persentase","Rata-rata"],skills:["aritmetika","aritmetika-dasar","penalaran-kuantitatif","analisis-data"],targetQuestions:3 },
  { id:"TIU-NUM-02",category:"TIU",domain:"Kemampuan numerik",title:"Deret dan pola bilangan",description:"Mengenali aturan perubahan dalam deret angka dan pola bilangan.",topics:["Deret Angka","Numerik"],subtopics:["Pola perkalian","Pola bilangan"],skills:["deret-angka","pola-bilangan"],targetQuestions:3 },
  { id:"TIU-VER-01",category:"TIU",domain:"Kemampuan verbal",title:"Analogi dan relasi kata",description:"Menentukan hubungan makna, fungsi, dan relasi antaristilah.",topics:["Analogi","Verbal"],subtopics:["Hubungan alat dan fungsi","Analogi fungsi"],skills:["analogi","relasi-kata","penalaran-verbal"],targetQuestions:3 },
  { id:"TIU-VER-02",category:"TIU",domain:"Kemampuan verbal",title:"Kosakata dan pemahaman bahasa",description:"Memahami makna kata dan penggunaan istilah dalam konteks.",topics:["Verbal"],subtopics:["Sinonim kontekstual"],skills:["kosakata","sinonim","pemahaman-bahasa"],targetQuestions:2 },
  { id:"TIU-LOG-01",category:"TIU",domain:"Kemampuan logika",title:"Silogisme dan deduksi",description:"Menarik kesimpulan yang valid dari premis dan kuantor.",topics:["Silogisme","Logika"],subtopics:["Kesimpulan deduktif","Silogisme"],skills:["silogisme","logika-deduktif","kuantor"],targetQuestions:3 },
  { id:"TIU-LOG-02",category:"TIU",domain:"Kemampuan logika",title:"Logika proposisi dan sebab-akibat",description:"Menguji implikasi, kontraposisi, dan hubungan sebab-akibat.",topics:["Logika"],subtopics:["Penalaran sebab-akibat"],skills:["logika-proposisi","implikasi","kontraposisi"],targetQuestions:2 },

  { id:"TKP-PEL-01",category:"TKP",domain:"Pelayanan publik",title:"Orientasi dan respons pelayanan",description:"Merespons kebutuhan dan keluhan pengguna layanan secara efektif.",topics:["Pelayanan Publik"],subtopics:["Pendampingan pengguna layanan","Penanganan keluhan"],skills:["empati","orientasi-pelayanan","komunikasi"],targetQuestions:3 },
  { id:"TKP-PEL-02",category:"TKP",domain:"Pelayanan publik",title:"Aksesibilitas dan layanan inklusif",description:"Memberikan akomodasi yang wajar dengan menjaga kemandirian dan privasi pengguna.",topics:["Pelayanan Publik"],subtopics:["Aksesibilitas layanan"],skills:["aksesibilitas","inklusivitas","privasi"],targetQuestions:2 },
  { id:"TKP-KOL-01",category:"TKP",domain:"Kerja sama",title:"Kolaborasi dan pembagian tugas",description:"Membangun kerja sama, komunikasi, dan pembagian tanggung jawab.",topics:["Kerja Sama"],subtopics:["Pembagian tugas tim"],skills:["kolaborasi","manajemen-tim"],targetQuestions:3 },
  { id:"TKP-KOL-02",category:"TKP",domain:"Kerja sama",title:"Resolusi konflik dan perbedaan pendapat",description:"Menyelesaikan perbedaan berdasarkan data dan tujuan bersama.",topics:["Kerja Sama"],subtopics:["Mengelola perbedaan pendapat"],skills:["resolusi-konflik"],targetQuestions:2 },
  { id:"TKP-INT-01",category:"TKP",domain:"Integritas",title:"Etika dan konflik kepentingan",description:"Mengungkap dan menangani konflik kepentingan secara transparan.",topics:["Integritas"],subtopics:["Konflik kepentingan"],skills:["konflik-kepentingan","transparansi","integritas"],targetQuestions:2 },
  { id:"TKP-PRO-01",category:"TKP",domain:"Profesionalisme",title:"Akurasi dan akuntabilitas kerja",description:"Menjaga mutu hasil kerja, akurasi, dan dokumentasi tindakan.",topics:["Profesionalisme"],subtopics:["Akurasi dan koreksi laporan"],skills:["profesionalisme","akurasi","akuntabilitas"],targetQuestions:2 },
  { id:"TKP-PRO-02",category:"TKP",domain:"Profesionalisme",title:"Manajemen waktu dan prioritas",description:"Menentukan prioritas berdasar urgensi, dampak, dan kapasitas.",topics:["Profesionalisme"],subtopics:["Prioritas pekerjaan"],skills:["manajemen-waktu","prioritas"],targetQuestions:2 },
  { id:"TKP-ADA-01",category:"TKP",domain:"Adaptasi",title:"Adaptasi dan literasi digital",description:"Mempelajari teknologi baru secara bertahap dan bertanggung jawab.",topics:["Adaptasi"],subtopics:["Adaptasi teknologi kerja","Pembelajaran teknologi"],skills:["adaptasi","literasi-digital","pembelajaran"],targetQuestions:3 },
  { id:"TKP-ORI-01",category:"TKP",domain:"Orientasi hasil",title:"Inisiatif dan perbaikan proses",description:"Mengidentifikasi hambatan dan menguji perbaikan berbasis data.",topics:["Orientasi Hasil"],subtopics:["Perbaikan proses"],skills:["inisiatif","perbaikan-proses","analisis"],targetQuestions:2 },
  { id:"TKP-JAR-01",category:"TKP",domain:"Jejaring kerja",title:"Berbagi pengetahuan dan jejaring",description:"Menyebarkan pengetahuan secara kolaboratif dengan memperhatikan hak akses.",topics:["Jejaring Kerja"],subtopics:["Berbagi pengetahuan"],skills:["berbagi-pengetahuan","kepatuhan"],targetQuestions:2 },
];

function normalize(value: string): string {
  return value.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase("id-ID").replace(/[^a-z0-9]+/g, " ").trim();
}

function matchScore(question: PracticeQuestion, indicator: CompetencyIndicator): number {
  if (question.category !== indicator.category) return 0;
  const topic = normalize(question.topic);
  const subtopic = normalize(question.subtopic ?? "");
  const skills = new Set((question.skills ?? []).map(normalize));
  let score = 0;
  if (indicator.topics.some((value) => normalize(value) === topic)) score += 5;
  if (question.subtopic && indicator.subtopics.some((value) => normalize(value) === subtopic)) score += 6;
  if (indicator.skills.some((value) => skills.has(normalize(value)))) score += 2;
  return score;
}

export function mapQuestionToIndicator(question: Pick<PracticeQuestion, "category" | "topic" | "subtopic" | "skills">): CompetencyIndicator | undefined {
  let best: CompetencyIndicator | undefined;
  let bestScore = 0;
  for (const indicator of COMPETENCY_BLUEPRINT) {
    const score = matchScore(question, indicator);
    if (score > bestScore) { best = indicator; bestScore = score; }
  }
  return best;
}

export function analyzeCurriculumMapping(questions: PracticeQuestion[] = getQuestions()): CurriculumMapping {
  const assigned = new Map<string, PracticeQuestion[]>();
  for (const indicator of COMPETENCY_BLUEPRINT) assigned.set(indicator.id, []);
  const unmappedQuestions: PracticeQuestion[] = [];
  for (const question of questions) {
    const indicator = mapQuestionToIndicator(question);
    if (!indicator) unmappedQuestions.push(question);
    else assigned.get(indicator.id)?.push(question);
  }
  const indicators: IndicatorCoverage[] = COMPETENCY_BLUEPRINT.map((indicator) => {
    const matched = assigned.get(indicator.id) ?? [];
    return { ...indicator, questionCount: matched.length, questionIds: matched.map((question) => question.id), coverage: matched.length >= indicator.targetQuestions ? "Terpenuhi" : matched.length > 0 ? "Sebagian" : "Kosong" };
  });
  const byCategory = Object.fromEntries((["TWK","TIU","TKP"] as ExamCategory[]).map((category) => {
    const categoryQuestions = questions.filter((question) => question.category === category);
    const categoryMapped = categoryQuestions.filter((question) => mapQuestionToIndicator(question));
    const categoryIndicators = indicators.filter((indicator) => indicator.category === category);
    return [category, { total: categoryQuestions.length, mapped: categoryMapped.length, indicators: categoryIndicators.length, covered: categoryIndicators.filter((indicator) => indicator.questionCount > 0).length }];
  })) as CurriculumMapping["byCategory"];
  const mappedQuestions = questions.length - unmappedQuestions.length;
  const recommendations = indicators.filter((indicator) => indicator.questionCount < indicator.targetQuestions).map((indicator) => ({
    priority: indicator.questionCount === 0 ? "Tinggi" as const : indicator.questionCount < Math.ceil(indicator.targetQuestions / 2) ? "Sedang" as const : "Rendah" as const,
    title: "Perluas " + indicator.category + " · " + indicator.title,
    detail: indicator.questionCount + "/" + indicator.targetQuestions + " soal terpetakan. " + indicator.description,
  }));
  if (unmappedQuestions.length) recommendations.unshift({ priority: "Tinggi", title: "Petakan soal tanpa indikator", detail: unmappedQuestions.length + " soal belum cocok dengan taksonomi. Periksa topic, subtopic, dan skills atau tambahkan indikator yang relevan." });
  const priorityOrder = { Tinggi: 0, Sedang: 1, Rendah: 2 };
  recommendations.sort((a, b) => priorityOrder[a.priority] - priorityOrder[b.priority]);
  return { totalQuestions: questions.length, mappedQuestions, unmappedQuestions, mappingRate: questions.length ? Math.round(mappedQuestions / questions.length * 100) : 0, indicators, byCategory, recommendations };
}
