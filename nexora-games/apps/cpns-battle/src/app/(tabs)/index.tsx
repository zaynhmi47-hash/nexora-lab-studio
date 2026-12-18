import { useRouter } from "expo-router";
import {
  ScrollView,
  StyleSheet,
  Text,
  View,
  Pressable,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

const COLORS = {
  background: "#0B1220",
  surface: "#111C2E",
  surfaceLight: "#17263B",
  primary: "#38BDF8",
  white: "#F8FAFC",
  muted: "#94A3B8",
  border: "#24344B",
  green: "#34D399",
  orange: "#FBBF24",
};

function SectionTitle({
  title,
  action,
}: {
  title: string;
  action?: string;
}) {
  return (
    <View style={styles.sectionHeader}>
      <Text style={styles.sectionTitle}>{title}</Text>
      {action ? <Text style={styles.sectionAction}>{action}</Text> : null}
    </View>
  );
}

function StatCard({
  label,
  value,
  description,
}: {
  label: string;
  value: string;
  description: string;
}) {
  return (
    <View style={styles.statCard}>
      <Text style={styles.statLabel}>{label}</Text>
      <Text style={styles.statValue}>{value}</Text>
      <Text style={styles.statDescription}>{description}</Text>
    </View>
  );
}

export default function HomeScreen() {
  const router = useRouter();

  return (
    <SafeAreaView style={styles.safeArea} edges={["top"]}>
      <ScrollView
        contentContainerStyle={styles.container}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.topBar}>
          <View>
            <Text style={styles.brand}>NEXORA GAMES</Text>
            <Text style={styles.greeting}>CPNS Battle</Text>
          </View>

          <Pressable
            style={styles.avatar}
            onPress={() => router.push("/(tabs)/profile")}
          >
            <Text style={styles.avatarText}>U</Text>
          </Pressable>
        </View>

        <View style={styles.heroCard}>
          <View style={styles.heroBadge}>
            <Text style={styles.heroBadgeText}>CPNS PREPARATION</Text>
          </View>

          <Text style={styles.heroTitle}>
            Persiapkan dirimu{"\n"}untuk masa depan.
          </Text>

          <Text style={styles.heroDescription}>
            Bangun kemampuan, ukur perkembangan, dan persiapkan diri
            menghadapi seleksi CPNS.
          </Text>

          <Pressable
            style={styles.primaryButton}
            onPress={() => router.push("/(tabs)/practice")}
          >
            <Text style={styles.primaryButtonText}>Mulai Belajar  →</Text>
          </Pressable>

          <View style={styles.heroDecoration}>
            <Text style={styles.heroDecorationText}>01</Text>
          </View>
        </View>

        <SectionTitle title="Ringkasan Belajar" />

        <View style={styles.statsGrid}>
          <StatCard
            label="Soal dikerjakan"
            value="0"
            description="Belum ada aktivitas"
          />
          <StatCard
            label="Akurasi"
            value="—"
            description="Menunggu hasil latihan"
          />
          <StatCard
            label="Total XP"
            value="0"
            description="Mulai kumpulkan XP"
          />
          <StatCard
            label="Streak"
            value="0 hari"
            description="Bangun konsistensi"
          />
        </View>

        <SectionTitle title="Kategori Seleksi" />

        <View style={styles.categoryList}>
          <Pressable
            style={styles.categoryCard}
            onPress={() => router.push("/(tabs)/practice")}
          >
            <View style={[styles.categoryIcon, { backgroundColor: "#193B59" }]}>
              <Text style={styles.categoryIconText}>TWK</Text>
            </View>
            <View style={styles.categoryInfo}>
              <Text style={styles.categoryTitle}>Tes Wawasan Kebangsaan</Text>
              <Text style={styles.categoryDescription}>
                Nasionalisme, integritas, dan pilar negara.
              </Text>
            </View>
            <Text style={styles.arrow}>›</Text>
          </Pressable>

          <Pressable
            style={styles.categoryCard}
            onPress={() => router.push("/(tabs)/practice")}
          >
            <View style={[styles.categoryIcon, { backgroundColor: "#253B35" }]}>
              <Text style={styles.categoryIconText}>TIU</Text>
            </View>
            <View style={styles.categoryInfo}>
              <Text style={styles.categoryTitle}>Tes Intelegensia Umum</Text>
              <Text style={styles.categoryDescription}>
                Verbal, numerik, dan penalaran.
              </Text>
            </View>
            <Text style={styles.arrow}>›</Text>
          </Pressable>

          <Pressable
            style={styles.categoryCard}
            onPress={() => router.push("/(tabs)/practice")}
          >
            <View style={[styles.categoryIcon, { backgroundColor: "#493821" }]}>
              <Text style={styles.categoryIconText}>TKP</Text>
            </View>
            <View style={styles.categoryInfo}>
              <Text style={styles.categoryTitle}>Tes Karakteristik Pribadi</Text>
              <Text style={styles.categoryDescription}>
                Pelayanan publik dan karakter kerja.
              </Text>
            </View>
            <Text style={styles.arrow}>›</Text>
          </Pressable>
        </View>

        <SectionTitle title="Simulasi CAT" />

        <View style={styles.examCard}>
          <View style={styles.examTop}>
            <Text style={styles.examLabel}>UJIAN SIMULASI</Text>
            <Text style={styles.examIcon}>◷</Text>
          </View>

          <Text style={styles.examTitle}>Uji kesiapanmu.</Text>
          <Text style={styles.examDescription}>
            Simulasi CAT dengan batas waktu, navigasi soal, dan evaluasi hasil.
          </Text>

          <Pressable
            style={styles.secondaryButton}
            onPress={() => router.push("/(tabs)/exam")}
          >
            <Text style={styles.secondaryButtonText}>Lihat Simulasi →</Text>
          </Pressable>
        </View>

        <View style={styles.footer}>
          <Text style={styles.footerText}>CPNS BATTLE · NEXORA GAMES</Text>
          <Text style={styles.footerVersion}>Versi pengembangan 0.1.0</Text>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: COLORS.background,
  },
  container: {
    paddingHorizontal: 20,
    paddingTop: 14,
    paddingBottom: 30,
  },
  topBar: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: 24,
  },
  brand: {
    color: COLORS.primary,
    fontSize: 10,
    fontWeight: "800",
    letterSpacing: 2,
  },
  greeting: {
    color: COLORS.white,
    fontSize: 25,
    fontWeight: "800",
    marginTop: 5,
  },
  avatar: {
    width: 43,
    height: 43,
    borderRadius: 15,
    backgroundColor: COLORS.surfaceLight,
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: "center",
    justifyContent: "center",
  },
  avatarText: {
    color: COLORS.primary,
    fontSize: 17,
    fontWeight: "800",
  },
  heroCard: {
    backgroundColor: "#142B43",
    borderRadius: 24,
    padding: 22,
    marginBottom: 28,
    overflow: "hidden",
    borderWidth: 1,
    borderColor: "#244966",
  },
  heroBadge: {
    alignSelf: "flex-start",
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 7,
    backgroundColor: "#204765",
    marginBottom: 17,
  },
  heroBadgeText: {
    color: "#7DD3FC",
    fontSize: 9,
    fontWeight: "800",
    letterSpacing: 1,
  },
  heroTitle: {
    color: COLORS.white,
    fontSize: 28,
    fontWeight: "800",
    lineHeight: 35,
  },
  heroDescription: {
    color: "#B5C8D9",
    fontSize: 13,
    lineHeight: 21,
    marginTop: 12,
    maxWidth: "95%",
  },
  primaryButton: {
    backgroundColor: COLORS.primary,
    borderRadius: 12,
    paddingHorizontal: 17,
    paddingVertical: 13,
    alignSelf: "flex-start",
    marginTop: 20,
  },
  primaryButtonText: {
    color: "#082032",
    fontSize: 13,
    fontWeight: "800",
  },
  heroDecoration: {
    position: "absolute",
    right: 12,
    bottom: -28,
    opacity: 0.07,
  },
  heroDecorationText: {
    color: COLORS.white,
    fontSize: 110,
    fontWeight: "900",
  },
  sectionHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: 14,
  },
  sectionTitle: {
    color: COLORS.white,
    fontSize: 17,
    fontWeight: "800",
  },
  sectionAction: {
    color: COLORS.primary,
    fontSize: 12,
    fontWeight: "600",
  },
  statsGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 11,
    marginBottom: 28,
  },
  statCard: {
    width: "48%",
    flexGrow: 1,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 17,
    padding: 15,
  },
  statLabel: {
    color: COLORS.muted,
    fontSize: 11,
    fontWeight: "600",
  },
  statValue: {
    color: COLORS.white,
    fontSize: 25,
    fontWeight: "800",
    marginTop: 9,
  },
  statDescription: {
    color: COLORS.muted,
    fontSize: 10,
    marginTop: 5,
  },
  categoryList: {
    gap: 10,
    marginBottom: 28,
  },
  categoryCard: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 16,
    padding: 13,
  },
  categoryIcon: {
    width: 47,
    height: 47,
    borderRadius: 13,
    alignItems: "center",
    justifyContent: "center",
  },
  categoryIconText: {
    color: COLORS.white,
    fontSize: 12,
    fontWeight: "900",
  },
  categoryInfo: {
    flex: 1,
    marginLeft: 12,
  },
  categoryTitle: {
    color: COLORS.white,
    fontSize: 12,
    fontWeight: "700",
  },
  categoryDescription: {
    color: COLORS.muted,
    fontSize: 10,
    marginTop: 5,
  },
  arrow: {
    color: COLORS.muted,
    fontSize: 25,
    marginLeft: 8,
  },
  examCard: {
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 19,
    padding: 18,
  },
  examTop: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  examLabel: {
    color: COLORS.primary,
    fontSize: 10,
    fontWeight: "800",
    letterSpacing: 1,
  },
  examIcon: {
    color: COLORS.primary,
    fontSize: 25,
  },
  examTitle: {
    color: COLORS.white,
    fontSize: 21,
    fontWeight: "800",
    marginTop: 15,
  },
  examDescription: {
    color: COLORS.muted,
    fontSize: 12,
    lineHeight: 19,
    marginTop: 7,
  },
  secondaryButton: {
    borderWidth: 1,
    borderColor: COLORS.primary,
    borderRadius: 11,
    paddingVertical: 12,
    paddingHorizontal: 15,
    alignSelf: "flex-start",
    marginTop: 17,
  },
  secondaryButtonText: {
    color: COLORS.primary,
    fontSize: 12,
    fontWeight: "800",
  },
  footer: {
    alignItems: "center",
    marginTop: 30,
    gap: 5,
  },
  footerText: {
    color: "#64748B",
    fontSize: 9,
    fontWeight: "800",
    letterSpacing: 1.5,
  },
  footerVersion: {
    color: "#475569",
    fontSize: 10,
  },
});