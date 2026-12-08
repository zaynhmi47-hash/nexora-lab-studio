import { useEffect, useState } from "react";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";
import { getOfficeOverview, type OfficeApplication } from "@/lib/api";
import { theme } from "@/constants/theme";

export default function ApplicationsScreen() {
  const [apps, setApps] = useState<OfficeApplication[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    getOfficeOverview().then((result) => setApps(result.applications)).catch((e) => setError(e instanceof Error ? e.message : "Gagal memuat aplikasi.")).finally(() => setLoading(false));
  }, []);
  return <ScrollView contentContainerStyle={styles.page}>
    <Text style={styles.title}>Application registry</Text><Text style={styles.subtitle}>Aplikasi yang terdaftar pada backend Nexora.</Text>
    {loading ? <ActivityIndicator color={theme.colors.primary} /> : error ? <Text style={styles.error}>{error}</Text> : apps.map((app) => <View key={app.id} style={styles.card}><Text style={styles.name}>{app.name}</Text><Text style={styles.description}>{app.description}</Text><Text style={styles.meta}>{app.kind} · {app.route_count} routes · {app.status}</Text></View>)}
  </ScrollView>;
}
const styles = StyleSheet.create({ page: { padding: 20 }, title: { color: theme.colors.text, fontSize: 24, fontWeight: "800" }, subtitle: { color: theme.colors.muted, marginTop: 5, marginBottom: 20 }, card: { backgroundColor: theme.colors.surface, borderColor: theme.colors.border, borderWidth: 1, borderRadius: 15, padding: 16, marginBottom: 10 }, name: { color: theme.colors.text, fontSize: 16, fontWeight: "700" }, description: { color: theme.colors.muted, marginTop: 7, lineHeight: 19 }, meta: { color: theme.colors.primary, fontSize: 12, marginTop: 10, fontWeight: "600" }, error: { color: theme.colors.danger } });
