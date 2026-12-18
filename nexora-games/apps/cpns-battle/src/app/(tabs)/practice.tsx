import { useMemo, useState } from "react";
import {
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { CATEGORY_LABELS, QUESTION_BANK, type ExamCategory, type PracticeQuestion } from "@/data/questions";
import { savePracticeAttempt } from "@/lib/progress-store";

const CATEGORIES: Array<ExamCategory | "CAMPURAN"> = ["CAMPURAN", "TWK", "TIU", "TKP"];
const COLORS = {
  bg: "#0B1220", surface: "#111C2E", border: "#24344B",
  text: "#F8FAFC", muted: "#94A3B8", primary: "#38BDF8",
  green: "#34D399", amber: "#FBBF24", red: "#FB7185"
};

type AnswerMap = Record<string, string>;

export default function PracticeScreen() {
  const [category, setCategory] = useState<ExamCategory | "CAMPURAN">("CAMPURAN");
  const [questions, setQuestions] = useState<PracticeQuestion[]>([]);
  const [answers, setAnswers] = useState<AnswerMap>({});
  const [index, setIndex] = useState(0);
  const [showResult, setShowResult] = useState(false);
  const [finished, setFinished] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  const current = questions[index];
  const selectedId = current ? answers[current.id] : undefined;
  const selected = current?.options.find(option => option.id === selectedId);
  const earned = useMemo(() => questions.reduce((sum, question) => {
    const answerId = answers[question.id];
    return sum + (question.options.find(option => option.id === answerId)?.score ?? 0);
  }, 0), [answers, questions]);
  const maxPoints = questions.length * 5;
  const topScoreAnswers = questions.filter(question =>
    question.options.find(option => option.id === answers[question.id])?.score === 5
  ).length;

  function startSession(nextCategory: ExamCategory | "CAMPURAN") {
    const pool = nextCategory === "CAMPURAN"
      ? QUESTION_BANK
      : QUESTION_BANK.filter(question => question.category === nextCategory);
    setCategory(nextCategory);
    setQuestions(pool);
    setAnswers({});
    setIndex(0);
    setShowResult(false);
    setFinished(false);
    setSaved(false);
  }

  function chooseAnswer(optionId: string) {
    if (showResult || !current) return;
    setAnswers(previous => ({ ...previous, [current.id]: optionId }));
  }

  async function finishSession() {
    if (saving || saved) return;
    setSaving(true);
    try {
      await savePracticeAttempt({
        category,
        totalQuestions: questions.length,
        topScoreAnswers,
        points: earned,
        maxPoints
      });
      setSaved(true);
      setFinished(true);
    } finally {
      setSaving(false);
    }
  }

  if (finished) {
    return (
      <SafeAreaView style={styles.safe} edges={["top"]}>
        <ScrollView contentContainerStyle={styles.container}>
          <Text style={styles.eyebrow}>SESI SELESAI</Text>
          <Text style={styles.title}>Hasil latihan</Text>
          <View style={styles.resultCard}>
            <Text style={styles.resultScore}>{earned}<Text style={styles.resultMax}> / {maxPoints}</Text></Text>
            <Text style={styles.muted}>Total poin latihan</Text>
            <View style={styles.resultDivider} />
            <View style={styles.resultRow}><Text style={styles.muted}>Jawaban dengan skor tertinggi</Text><Text style={styles.resultValue}>{topScoreAnswers}/{questions.length}</Text></View>
            <View style={styles.resultRow}><Text style={styles.muted}>Kategori</Text><Text style={styles.resultValue}>{category}</Text></View>
            <Text style={styles.note}>Skor ini merupakan hasil latihan dari bank soal contoh, bukan prediksi atau nilai resmi seleksi CPNS.</Text>
          </View>
          <Pressable style={styles.primaryButton} onPress={() => startSession(category)}><Text style={styles.primaryText}>Ulangi latihan</Text></Pressable>
          <Pressable style={styles.secondaryButton} onPress={() => { setQuestions([]); setFinished(false); }}><Text style={styles.secondaryText}>Pilih kategori lain</Text></Pressable>
        </ScrollView>
      </SafeAreaView>
    );
  }

  if (questions.length === 0) {
    return (
      <SafeAreaView style={styles.safe} edges={["top"]}>
        <ScrollView contentContainerStyle={styles.container}>
          <Text style={styles.brand}>NEXORA GAMES</Text>
          <Text style={styles.eyebrow}>QUESTION BANK</Text>
          <Text style={styles.title}>Pusat Latihan</Text>
          <Text style={styles.subtitle}>Pilih kategori untuk memulai sesi latihan. Setiap sesi berisi seluruh soal contoh yang tersedia pada kategori tersebut.</Text>
          <View style={styles.categoryGrid}>
            {CATEGORIES.map(item => (
              <Pressable key={item} style={styles.categoryCard} onPress={() => startSession(item)}>
                <Text style={styles.categoryCode}>{item}</Text>
                <Text style={styles.categoryName}>{item === "CAMPURAN" ? "Semua kategori" : CATEGORY_LABELS[item]}</Text>
                <Text style={styles.categoryCount}>{item === "CAMPURAN" ? QUESTION_BANK.length : QUESTION_BANK.filter(q => q.category === item).length} soal tersedia</Text>
              </Pressable>
            ))}
          </View>
          <View style={styles.disclaimer}><Text style={styles.disclaimerText}>Materi awal ini adalah konten latihan edukatif. Bank soal akan diperluas dan ditinjau sebelum dipakai sebagai materi persiapan resmi.</Text></View>
        </ScrollView>
      </SafeAreaView>
    );
  }

  if (!current) return null;

  return (
    <SafeAreaView style={styles.safe} edges={["top"]}>
      <ScrollView contentContainerStyle={styles.container}>
        <View style={styles.sessionHeader}>
          <View><Text style={styles.eyebrow}>{current.category} · {current.topic}</Text><Text style={styles.title}>Latihan soal</Text></View>
          <Text style={styles.counter}>{index + 1}/{questions.length}</Text>
        </View>
        <View style={styles.progressTrack}><View style={[styles.progressFill, { width: `${((index + 1) / questions.length) * 100}%` }]} /></View>
        <View style={styles.metaRow}><Text style={styles.meta}>{current.difficulty}</Text><Text style={styles.meta}>{current.category}</Text></View>
        <View style={styles.questionCard}>
          <Text style={styles.question}>{current.prompt}</Text>
          <View style={styles.options}>
            {current.options.map(option => {
              const active = selectedId === option.id;
              const revealed = showResult;
              const best = revealed && option.score === 5;
              const wrong = revealed && active && option.score < 5;
              return (
                <Pressable key={option.id} disabled={revealed} onPress={() => chooseAnswer(option.id)}
                  style={[styles.option, active && styles.optionActive, best && styles.optionBest, wrong && styles.optionWrong]}>
                  <Text style={[styles.optionLetter, active && styles.optionLetterActive]}>{option.id}</Text>
                  <Text style={styles.optionText}>{option.text}</Text>
                  {revealed ? <Text style={styles.optionPoints}>{option.score} pt</Text> : null}
                </Pressable>
              );
            })}
          </View>
        </View>
        {showResult ? (
          <View style={styles.explanation}>
            <Text style={styles.explanationTitle}>Pembahasan</Text>
            <Text style={styles.explanationText}>{current.explanation}</Text>
            <Text style={styles.earnedText}>Poin diperoleh: {selected?.score ?? 0} dari 5</Text>
          </View>
        ) : null}
        {!showResult ? (
          <Pressable disabled={!selectedId} style={[styles.primaryButton, !selectedId && styles.disabled]} onPress={() => setShowResult(true)}>
            <Text style={styles.primaryText}>Periksa jawaban</Text>
          </Pressable>
        ) : (
          <Pressable style={styles.primaryButton} onPress={() => {
            if (index < questions.length - 1) { setIndex(value => value + 1); setShowResult(false); }
            else void finishSession();
          }}>
            <Text style={styles.primaryText}>{index < questions.length - 1 ? "Soal berikutnya" : saving ? "Menyimpan hasil..." : "Lihat hasil akhir"}</Text>
          </Pressable>
        )}
        <Pressable style={styles.textButton} onPress={() => { setQuestions([]); setAnswers({}); setShowResult(false); }}>
          <Text style={styles.muted}>Akhiri sesi dan kembali</Text>
        </Pressable>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.bg },
  container: { padding: 20, paddingTop: 22, paddingBottom: 36 },
  brand: { color: COLORS.primary, fontSize: 10, fontWeight: "900", letterSpacing: 2 },
  eyebrow: { color: COLORS.primary, fontSize: 10, fontWeight: "800", letterSpacing: 1.3, textTransform: "uppercase" },
  title: { color: COLORS.text, fontSize: 27, fontWeight: "900", marginTop: 8 },
  subtitle: { color: COLORS.muted, fontSize: 13, lineHeight: 21, marginTop: 10, marginBottom: 22 },
  categoryGrid: { gap: 11, marginTop: 24 },
  categoryCard: { backgroundColor: COLORS.surface, borderWidth: 1, borderColor: COLORS.border, borderRadius: 17, padding: 18 },
  categoryCode: { color: COLORS.primary, fontSize: 18, fontWeight: "900" },
  categoryName: { color: COLORS.text, fontSize: 13, fontWeight: "700", marginTop: 7 },
  categoryCount: { color: COLORS.muted, fontSize: 11, marginTop: 6 },
  disclaimer: { backgroundColor: "#17263B", borderRadius: 13, padding: 14, marginTop: 18 },
  disclaimerText: { color: "#CBD5E1", fontSize: 11, lineHeight: 18 },
  sessionHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  counter: { color: COLORS.text, fontSize: 15, fontWeight: "800" },
  progressTrack: { height: 5, backgroundColor: COLORS.border, borderRadius: 5, marginTop: 19, overflow: "hidden" },
  progressFill: { height: 5, backgroundColor: COLORS.primary, borderRadius: 5 },
  metaRow: { flexDirection: "row", gap: 8, marginTop: 18, marginBottom: 10 },
  meta: { color: COLORS.muted, fontSize: 10, fontWeight: "700", backgroundColor: COLORS.surface, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 7, overflow: "hidden" },
  questionCard: { backgroundColor: COLORS.surface, borderWidth: 1, borderColor: COLORS.border, borderRadius: 18, padding: 17 },
  question: { color: COLORS.text, fontSize: 16, fontWeight: "700", lineHeight: 25, marginBottom: 18 },
  options: { gap: 9 },
  option: { flexDirection: "row", alignItems: "flex-start", borderWidth: 1, borderColor: COLORS.border, borderRadius: 12, padding: 12, gap: 10 },
  optionActive: { borderColor: COLORS.primary, backgroundColor: "#142B43" },
  optionBest: { borderColor: COLORS.green, backgroundColor: "#12332E" },
  optionWrong: { borderColor: COLORS.red, backgroundColor: "#3A202A" },
  optionLetter: { color: COLORS.muted, fontSize: 12, fontWeight: "900", width: 20 },
  optionLetterActive: { color: COLORS.primary },
  optionText: { color: COLORS.text, fontSize: 12, lineHeight: 19, flex: 1 },
  optionPoints: { color: COLORS.green, fontSize: 10, fontWeight: "800" },
  explanation: { backgroundColor: "#142B43", borderWidth: 1, borderColor: "#244966", borderRadius: 15, padding: 16, marginTop: 13 },
  explanationTitle: { color: COLORS.primary, fontSize: 13, fontWeight: "900" },
  explanationText: { color: "#DCE8F2", fontSize: 12, lineHeight: 20, marginTop: 8 },
  earnedText: { color: COLORS.green, fontSize: 11, fontWeight: "800", marginTop: 10 },
  primaryButton: { backgroundColor: COLORS.primary, padding: 15, borderRadius: 12, alignItems: "center", marginTop: 17 },
  primaryText: { color: "#082032", fontSize: 13, fontWeight: "900" },
  disabled: { opacity: 0.35 },
  textButton: { alignItems: "center", padding: 15 },
  muted: { color: COLORS.muted, fontSize: 11 },
  resultCard: { backgroundColor: COLORS.surface, borderColor: COLORS.border, borderWidth: 1, borderRadius: 18, padding: 20, marginTop: 24 },
  resultScore: { color: COLORS.primary, fontSize: 42, fontWeight: "900" },
  resultMax: { color: COLORS.muted, fontSize: 18 },
  resultDivider: { height: 1, backgroundColor: COLORS.border, marginVertical: 18 },
  resultRow: { flexDirection: "row", justifyContent: "space-between", marginVertical: 7 },
  resultValue: { color: COLORS.text, fontSize: 12, fontWeight: "800" },
  note: { color: COLORS.muted, fontSize: 10, lineHeight: 16, marginTop: 16 },
  secondaryButton: { borderColor: COLORS.primary, borderWidth: 1, padding: 14, borderRadius: 12, alignItems: "center", marginTop: 10 },
  secondaryText: { color: COLORS.primary, fontWeight: "800", fontSize: 12 }
});
