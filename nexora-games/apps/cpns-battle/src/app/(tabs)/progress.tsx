import { useCallback, useState } from "react";
import { useFocusEffect } from "expo-router";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { getPracticeSummary, type PracticeSummary } from "@/lib/progress-store";

const EMPTY: PracticeSummary = {
  attempts: 0, questionsAnswered: 0, topScoreAnswers: 0,
  points: 0, maxPoints: 0, accuracy: 0, recentAttempts: []
};

export default function ProgressScreen() {
  const [summary, setSummary] = useState<PracticeSummary>(EMPTY);
  const [loading, setLoading] = useState(true);

  useFocusEffect(useCallback(() => {
    let active = true;
    setLoading(true);
    getPracticeSummary().then(value => {
      if (active) setSummary(value);
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, []));

  return (
    <SafeAreaView style={styles.safe} edges={["top"]}>
      <ScrollView contentContainerStyle={styles.container}>
        <Text style={styles.brand}>NEXORA GAMES</Text>
        <Text style={styles.eyebrow}>LEARNING ANALYTICS</Text>
        <Text style={styles.title}>Perkembangan Belajar</Text>
        <Text style={styles.subtitle}>Ringkasan aktivitas latihan yang tersimpan pada perangkat ini.</Text>
        <View style={styles.grid}>
          <Stat label="Sesi latihan" value={loading ? "…" : String(summary.attempts)} />
          <Stat label="Soal dijawab" value={loading ? "…" : String(summary.questionsAnswered)} />
          <Stat label="Skor tertinggi" value={loading ? "…" : `${summary.topScoreAnswers}`} />
          <Stat label="Akurasi skor tertinggi" value={loading ? "…" : `${summary.accuracy}%`} />
        </View>
        <View style={styles.scoreCard}>
          <Text style={styles.cardLabel}>TOTAL POIN</Text>
          <Text style={styles.score}>{summary.points}<Text style={styles.scoreMax}> / {summary.maxPoints}</Text></Text>
          <Text style={styles.cardHint}>Akumulasi poin dari sesi latihan yang tersimpan.</Text>
        </View>
        <Text style={styles.sectionTitle}>Riwayat terbaru</Text>
        {summary.recentAttempts.length === 0 ? (
          <View style={styles.empty}><Text style={styles.emptyTitle}>Belum ada riwayat</Text><Text style={styles.emptyText}>Selesaikan satu sesi latihan untuk melihat hasilnya di sini.</Text></View>
        ) : summary.recentAttempts.map(item => (
          <View key={item.id} style={styles.historyItem}>
            <View style={styles.historyTop}><Text style={styles.historyCategory}>{item.category}</Text><Text style={styles.historyDate}>{new Date(item.completedAt).toLocaleDateString("id-ID")}</Text></View>
            <Text style={styles.historyScore}>{item.points} / {item.maxPoints} poin</Text>
            <Text style={styles.historyMeta}>{item.totalQuestions} soal · {item.topScoreAnswers} jawaban skor tertinggi</Text>
          </View>
        ))}
        <Text style={styles.disclaimer}>Data saat ini tersimpan secara lokal di perangkat. Sinkronisasi akun dan cloud akan ditambahkan setelah alur autentikasi ditetapkan.</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return <View style={styles.stat}><Text style={styles.statLabel}>{label}</Text><Text style={styles.statValue}>{value}</Text></View>;
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: "#0B1220" },
  container: { padding: 20, paddingTop: 22, paddingBottom: 35 },
  brand: { color: "#38BDF8", fontSize: 10, fontWeight: "900", letterSpacing: 2 },
  eyebrow: { color: "#94A3B8", fontSize: 10, fontWeight: "800", letterSpacing: 1.2, marginTop: 30 },
  title: { color: "#F8FAFC", fontSize: 27, fontWeight: "900", marginTop: 8 },
  subtitle: { color: "#94A3B8", fontSize: 12, lineHeight: 19, marginTop: 8, marginBottom: 20 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  stat: { width: "48%", flexGrow: 1, backgroundColor: "#111C2E", borderWidth: 1, borderColor: "#24344B", borderRadius: 15, padding: 15 },
  statLabel: { color: "#94A3B8", fontSize: 10, fontWeight: "600" },
  statValue: { color: "#F8FAFC", fontSize: 23, fontWeight: "900", marginTop: 9 },
  scoreCard: { backgroundColor: "#142B43", borderColor: "#244966", borderWidth: 1, borderRadius: 17, padding: 18, marginTop: 14 },
  cardLabel: { color: "#7DD3FC", fontSize: 10, fontWeight: "900", letterSpacing: 1 },
  score: { color: "#F8FAFC", fontSize: 32, fontWeight: "900", marginTop: 7 },
  scoreMax: { color: "#94A3B8", fontSize: 15 },
  cardHint: { color: "#B5C8D9", fontSize: 10, marginTop: 5 },
  sectionTitle: { color: "#F8FAFC", fontSize: 16, fontWeight: "900", marginTop: 27, marginBottom: 12 },
  empty: { backgroundColor: "#111C2E", borderRadius: 15, padding: 18, borderWidth: 1, borderColor: "#24344B" },
  emptyTitle: { color: "#F8FAFC", fontSize: 13, fontWeight: "800" },
  emptyText: { color: "#94A3B8", fontSize: 11, lineHeight: 18, marginTop: 6 },
  historyItem: { backgroundColor: "#111C2E", borderWidth: 1, borderColor: "#24344B", borderRadius: 14, padding: 15, marginBottom: 9 },
  historyTop: { flexDirection: "row", justifyContent: "space-between" },
  historyCategory: { color: "#38BDF8", fontSize: 11, fontWeight: "900" },
  historyDate: { color: "#64748B", fontSize: 10 },
  historyScore: { color: "#F8FAFC", fontSize: 17, fontWeight: "900", marginTop: 8 },
  historyMeta: { color: "#94A3B8", fontSize: 10, marginTop: 4 },
  disclaimer: { color: "#64748B", fontSize: 10, lineHeight: 16, marginTop: 20 }
});
