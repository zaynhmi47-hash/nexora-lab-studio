import {
  ScrollView,
  StyleSheet,
  Text,
  View,
  Pressable,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

interface FeatureScreenProps {
  eyebrow: string;
  title: string;
  description: string;
  icon: string;
  status?: string;
  actionLabel?: string;
  onAction?: () => void;
}

export function FeatureScreen({
  eyebrow,
  title,
  description,
  icon,
  status = "Dalam pengembangan",
  actionLabel,
  onAction,
}: FeatureScreenProps) {
  return (
    <SafeAreaView style={styles.safeArea} edges={["top"]}>
      <ScrollView contentContainerStyle={styles.container}>
        <Text style={styles.brand}>NEXORA GAMES</Text>
        <Text style={styles.eyebrow}>{eyebrow}</Text>
        <Text style={styles.title}>{title}</Text>
        <Text style={styles.description}>{description}</Text>

        <View style={styles.card}>
          <View style={styles.iconBox}>
            <Text style={styles.icon}>{icon}</Text>
          </View>

          <Text style={styles.cardTitle}>{status}</Text>
          <Text style={styles.cardDescription}>
            Halaman ini sedang disiapkan sebagai bagian dari CPNS Battle.
            Konten dan data akan dihubungkan pada tahap implementasi berikutnya.
          </Text>

          {actionLabel && onAction ? (
            <Pressable style={styles.button} onPress={onAction}>
              <Text style={styles.buttonText}>{actionLabel} →</Text>
            </Pressable>
          ) : null}
        </View>

        <View style={styles.infoCard}>
          <Text style={styles.infoTitle}>Yang akan tersedia</Text>
          <Text style={styles.infoText}>
            • Antarmuka yang terintegrasi dengan akun pengguna.
          </Text>
          <Text style={styles.infoText}>
            • Data tersimpan dan tersinkronisasi.
          </Text>
          <Text style={styles.infoText}>
            • Riwayat aktivitas dan hasil yang dapat ditinjau.
          </Text>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: "#0B1220",
  },
  container: {
    padding: 22,
    paddingTop: 25,
    paddingBottom: 35,
  },
  brand: {
    color: "#38BDF8",
    fontSize: 10,
    fontWeight: "900",
    letterSpacing: 2,
  },
  eyebrow: {
    color: "#94A3B8",
    fontSize: 11,
    fontWeight: "700",
    marginTop: 35,
    textTransform: "uppercase",
    letterSpacing: 1,
  },
  title: {
    color: "#F8FAFC",
    fontSize: 29,
    fontWeight: "900",
    marginTop: 9,
  },
  description: {
    color: "#94A3B8",
    fontSize: 13,
    lineHeight: 22,
    marginTop: 10,
  },
  card: {
    backgroundColor: "#111C2E",
    borderColor: "#24344B",
    borderWidth: 1,
    borderRadius: 22,
    padding: 22,
    marginTop: 28,
  },
  iconBox: {
    width: 58,
    height: 58,
    borderRadius: 17,
    backgroundColor: "#193B59",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 19,
  },
  icon: {
    color: "#7DD3FC",
    fontSize: 27,
    fontWeight: "800",
  },
  cardTitle: {
    color: "#F8FAFC",
    fontSize: 18,
    fontWeight: "800",
  },
  cardDescription: {
    color: "#94A3B8",
    fontSize: 12,
    lineHeight: 20,
    marginTop: 9,
  },
  button: {
    alignSelf: "flex-start",
    backgroundColor: "#38BDF8",
    borderRadius: 11,
    paddingHorizontal: 16,
    paddingVertical: 12,
    marginTop: 20,
  },
  buttonText: {
    color: "#082032",
    fontSize: 12,
    fontWeight: "800",
  },
  infoCard: {
    backgroundColor: "#111C2E",
    borderRadius: 17,
    borderWidth: 1,
    borderColor: "#24344B",
    padding: 18,
    marginTop: 15,
  },
  infoTitle: {
    color: "#F8FAFC",
    fontSize: 14,
    fontWeight: "800",
    marginBottom: 12,
  },
  infoText: {
    color: "#94A3B8",
    fontSize: 12,
    lineHeight: 23,
  },
});