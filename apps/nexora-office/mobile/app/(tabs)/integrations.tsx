import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { theme } from "@/constants/theme";
import { getOfficeIntegrations, type OfficeIntegrationsSnapshot } from "@/lib/api";

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Waktu tidak tersedia" : date.toLocaleString();
}

function statusLabel(status: string) {
  const labels: Record<string, string> = {
    registered: "ROUTE TERDAFTAR",
    no_routes: "TANPA ROUTE",
    configured: "TERKONFIGURASI",
    not_configured: "BELUM DIKONFIGURASI",
    unavailable: "TIDAK TERSEDIA",
  };
  return labels[status] ?? status.toUpperCase();
}

function statusColor(status: string) {
  if (status === "registered" || status === "configured") return theme.colors.success;
  if (status === "unavailable" || status === "not_configured") return theme.colors.danger;
  return theme.colors.warning;
}

export default function IntegrationsScreen() {
  const [data, setData] = useState<OfficeIntegrationsSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setError("");
      setData(await getOfficeIntegrations());
    } catch (value) {
      setError(value instanceof Error ? value.message : "Gagal memuat status integrasi.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  if (loading && !data) {
    return <View style={styles.center}><ActivityIndicator size="large" color={theme.colors.primary} /><Text style={styles.muted}>Memeriksa integrasi...</Text></View>;
  }

  return (
    <ScrollView contentContainerStyle={styles.page} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load(); }} />}>
      <Text style={styles.eyebrow}>NEXORA CONTROL PLANE</Text>
      <Text accessibilityRole="header" style={styles.title}>Ecosystem integrations</Text>
      <Text style={styles.subtitle}>Inventaris koneksi berdasarkan registry aplikasi, route Django dan pemeriksaan konfigurasi provider.</Text>
      {error ? <View style={styles.errorBox}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void load()}><Text style={styles.retry}>Coba lagi</Text></Pressable></View> : null}
      {data ? <>
        <View style={styles.metricsRow}>
          <View style={styles.metricCard}><Text style={styles.metric}>{data.summary.applications_with_routes}/{data.summary.applications_total}</Text><Text style={styles.cardLabel}>Aplikasi dengan route</Text></View>
          <View style={styles.metricCard}><Text style={styles.metric}>{data.summary.applications_without_routes}</Text><Text style={styles.cardLabel}>Aplikasi tanpa route terdeteksi</Text></View>
        </View>
        <View style={styles.sectionHeader}>
          <Text accessibilityRole="header" style={styles.sectionTitle}>Integration registry</Text>
          <Text style={styles.muted}>Diperiksa {formatDate(data.checked_at)}</Text>
        </View>
        {data.integrations.map((item) => {
          const color = statusColor(item.status);
          return <View key={item.id} style={styles.card}>
            <View style={styles.cardTop}>
              <View style={{ flex: 1 }}>
                <Text style={styles.name}>{item.name}</Text>
                <Text style={styles.meta}>{item.kind.replaceAll("_", " ")}</Text>
              </View>
              <View style={[styles.pill, { backgroundColor: color + "18" }]}><Text style={[styles.pillText, { color }]}>{statusLabel(item.status)}</Text></View>
            </View>
            <Text style={styles.detail}>{item.route_count == null ? "Jumlah route tidak tersedia" : `${item.route_count} route terdaftar`}</Text>
            <Text style={styles.muted}>Dasar status: {item.status_basis.replaceAll("_", " ")}</Text>
            <Text style={styles.muted}>{item.health_check_performed ? "Pemeriksaan kesehatan dilakukan" : "Bukan pemeriksaan uptime atau transaksi live"}</Text>
          </View>;
        })}
        <View style={styles.warningBox}>
          <Text style={styles.warningTitle}>Belum ada pipeline sync lintas aplikasi terverifikasi</Text>
          <Text style={styles.body}>{data.sync_monitoring.message}</Text>
          <Text style={styles.body}>Status: {data.sync_monitoring.status.replaceAll("_", " ")} · metrik runtime tidak tersedia</Text>
        </View>
        <View style={styles.sectionHeader}>
          <Text accessibilityRole="header" style={styles.sectionTitle}>Workflow yang ditemukan</Text>
          <Text style={styles.muted}>{data.sync_monitoring.observed_workflows.length} alur diaudit</Text>
        </View>
        {data.sync_monitoring.observed_workflows.map((workflow) => (
          <View key={workflow.id} style={styles.card}>
            <Text accessibilityRole="header" style={styles.name}>{workflow.name}</Text>
            <Text style={styles.meta}>{workflow.classification.replaceAll("_", " ")}</Text>
            <Text style={styles.detail}>Sumber: {workflow.source}</Text>
            <Text style={styles.detail}>Tujuan: {workflow.target}</Text>
            <Text style={styles.body}>{workflow.evidence}</Text>
            <Text style={styles.muted}>{workflow.monitoring_note}</Text>
            <View style={[styles.pill, { backgroundColor: theme.colors.warning + "18", alignSelf: "flex-start" }]}>
              <Text style={[styles.pillText, { color: theme.colors.warning }]}>{workflow.tracking_status.replaceAll("_", " ").toUpperCase()}</Text>
            </View>
          </View>
        ))}
        <View style={styles.infoBox}>
          <Text style={styles.infoTitle}>Tahap instrumentasi berikutnya</Text>
          <Text style={styles.body}>{data.sync_monitoring.next_instrumentation_scope}</Text>
        </View>
        <View style={styles.infoBox}>
          <Text style={styles.infoTitle}>Batas data</Text>
          {data.limitations.map((item, index) => <Text key={index} style={styles.body}>• {item}</Text>)}
        </View>
      </> : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: { padding: 20, paddingBottom: 40 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 10 },
  eyebrow: { color: theme.colors.primary, fontSize: 11, fontWeight: "800", letterSpacing: 1.2 },
  title: { color: theme.colors.text, fontSize: 25, fontWeight: "800", marginTop: 5 },
  subtitle: { color: theme.colors.muted, lineHeight: 20, marginTop: 7, marginBottom: 18 },
  metricsRow: { flexDirection: "row", gap: 9, marginBottom: 20 },
  metricCard: { flex: 1, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 13, padding: 13, gap: 5 },
  metric: { color: theme.colors.text, fontSize: 22, fontWeight: "800" },
  cardLabel: { color: theme.colors.muted, fontSize: 11 },
  sectionHeader: { marginBottom: 10, gap: 4 },
  sectionTitle: { color: theme.colors.text, fontSize: 17, fontWeight: "800" },
  card: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 14, padding: 14, marginBottom: 10, gap: 7 },
  cardTop: { flexDirection: "row", alignItems: "center", gap: 8 },
  name: { color: theme.colors.text, fontSize: 14, fontWeight: "800" },
  meta: { color: theme.colors.muted, fontSize: 10, marginTop: 4, textTransform: "capitalize" },
  pill: { borderRadius: 16, paddingHorizontal: 8, paddingVertical: 6 },
  pillText: { fontSize: 8, fontWeight: "800" },
  detail: { color: theme.colors.text, fontSize: 12, fontWeight: "600" },
  muted: { color: theme.colors.muted, fontSize: 10, lineHeight: 15 },
  warningBox: { backgroundColor: "#FFF4E5", borderRadius: 13, padding: 14, marginTop: 8, gap: 7 },
  warningTitle: { color: "#8A4B08", fontSize: 13, fontWeight: "800" },
  body: { color: theme.colors.muted, fontSize: 10, lineHeight: 16 },
  infoBox: { backgroundColor: theme.colors.primarySoft, borderRadius: 13, padding: 13, marginTop: 12, gap: 7 },
  infoTitle: { color: theme.colors.text, fontSize: 12, fontWeight: "800" },
  errorBox: { backgroundColor: "#FCEDEE", borderRadius: 12, padding: 13, marginBottom: 14 },
  errorText: { color: theme.colors.danger, fontSize: 12 },
  retry: { color: theme.colors.primary, fontWeight: "700", marginTop: 7 },
});
