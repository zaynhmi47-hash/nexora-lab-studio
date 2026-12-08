import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useAuth } from "@/lib/auth/AuthProvider";
import { getOfficeOverview, type OfficeOverview, type ServiceDiagnostic } from "@/lib/api";
import { theme } from "@/constants/theme";

function Status({ value }: { value: string }) {
  const color = value === "healthy" || value === "active" ? theme.colors.success : value === "degraded" ? theme.colors.warning : theme.colors.danger;
  return <View style={[styles.pill, { backgroundColor: color + "18" }]}><View style={[styles.dot, { backgroundColor: color }]} /><Text style={{ color, fontSize: 12, fontWeight: "700" }}>{value}</Text></View>;
}

function DiagnosticCard({ title, data }: { title: string; data: ServiceDiagnostic }) {
  return <View style={styles.diagnostic}><Text style={styles.cardLabel}>{title}</Text><Status value={data.status} /><Text style={styles.meta}>{data.latency_ms == null ? "Latency —" : `${data.latency_ms.toFixed(0)} ms`}</Text></View>;
}

export default function OverviewScreen() {
  const { user } = useAuth();
  const [data, setData] = useState<OfficeOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try { setError(""); setData(await getOfficeOverview()); }
    catch (e) { setError(e instanceof Error ? e.message : "Gagal memuat dashboard."); }
    finally { setLoading(false); setRefreshing(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);
  const refresh = () => { setRefreshing(true); void load(); };

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={theme.colors.primary} /><Text style={styles.muted}>Memuat status ekosistem...</Text></View>;

  return <ScrollView contentContainerStyle={styles.page} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={refresh} />}>
    <View style={styles.greeting}><Text style={styles.eyebrow}>NEXORA ECOSYSTEM</Text><Text style={styles.title}>Control Center</Text><Text style={styles.muted}>{data?.operator.email ?? user?.email ?? "Operator"}</Text></View>
    {error ? <View style={styles.error}><Text style={styles.errorText}>{error}</Text><Pressable onPress={load}><Text style={styles.retry}>Coba lagi</Text></Pressable></View> : data && <>
      <View style={styles.hero}><View style={{ flex: 1 }}><Text style={styles.heroLabel}>Overall system status</Text><Text style={styles.heroTitle}>{data.status.toUpperCase()}</Text><Text style={styles.heroMeta}>Diperiksa {new Date(data.checked_at).toLocaleString()}</Text></View><Status value={data.status} /></View>
      <Text style={styles.section}>Infrastructure</Text>
      <View style={styles.grid}><DiagnosticCard title="Database" data={data.diagnostics.database} /><DiagnosticCard title="Firebase" data={data.diagnostics.firebase} /><DiagnosticCard title="Nexora API" data={data.diagnostics.api} /></View>
      <View style={styles.sectionRow}><Text style={styles.section}>Registered applications</Text><Text style={styles.count}>{data.applications.length} apps</Text></View>
      {data.applications.map((app) => <View key={app.id} style={styles.appRow}><View style={styles.appIcon}><Text style={styles.appInitial}>{app.name.slice(0,1)}</Text></View><View style={{ flex: 1 }}><Text style={styles.appName}>{app.name}</Text><Text style={styles.meta}>{app.route_count} API routes · {app.kind}</Text></View><Status value={app.status} /></View>)}
    </>}
  </ScrollView>;
}

const styles = StyleSheet.create({
  page: { padding: 20, paddingBottom: 32 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 12 },
  greeting: { marginBottom: 20 },
  eyebrow: { color: theme.colors.primary, fontSize: 11, fontWeight: "800", letterSpacing: 1.4 },
  title: { color: theme.colors.text, fontSize: 27, fontWeight: "800", marginTop: 5 },
  muted: { color: theme.colors.muted, marginTop: 5 },
  hero: { backgroundColor: theme.colors.primary, borderRadius: 18, padding: 18, flexDirection: "row", alignItems: "center", marginBottom: 24 },
  heroLabel: { color: "#DCE8F6", fontSize: 12 },
  heroTitle: { color: "#fff", fontSize: 23, fontWeight: "800", marginTop: 6 },
  heroMeta: { color: "#DCE8F6", fontSize: 11, marginTop: 6 },
  section: { color: theme.colors.text, fontSize: 17, fontWeight: "800", marginBottom: 12, marginTop: 4 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 10, marginBottom: 24 },
  diagnostic: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 14, padding: 12, minWidth: "30%", flexGrow: 1, gap: 8 },
  cardLabel: { color: theme.colors.muted, fontSize: 12, fontWeight: "600" },
  pill: { alignSelf: "flex-start", flexDirection: "row", alignItems: "center", gap: 5, paddingHorizontal: 8, paddingVertical: 5, borderRadius: 20 },
  dot: { width: 6, height: 6, borderRadius: 4 },
  meta: { color: theme.colors.muted, fontSize: 11 },
  sectionRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  count: { color: theme.colors.muted, fontSize: 12 },
  appRow: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 14, padding: 12, flexDirection: "row", alignItems: "center", gap: 12, marginBottom: 9 },
  appIcon: { width: 38, height: 38, borderRadius: 12, backgroundColor: theme.colors.primarySoft, alignItems: "center", justifyContent: "center" },
  appInitial: { color: theme.colors.primary, fontSize: 17, fontWeight: "800" },
  appName: { color: theme.colors.text, fontWeight: "700" },
  error: { backgroundColor: "#FCEDEE", borderRadius: 14, padding: 16 },
  errorText: { color: theme.colors.danger, lineHeight: 20 },
  retry: { color: theme.colors.primary, fontWeight: "700", marginTop: 10 },
});
