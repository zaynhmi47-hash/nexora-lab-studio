import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { theme } from "@/constants/theme";
import { getOfficeOperations, type OfficeOperationsSnapshot, type ServiceDiagnostic } from "@/lib/api";

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Waktu tidak tersedia" : date.toLocaleString();
}

function statusColor(value: string) {
  if (value === "healthy") return theme.colors.success;
  if (value === "degraded") return theme.colors.warning;
  return theme.colors.danger;
}

function StatusPill({ value }: { value: string }) {
  const color = statusColor(value);
  return <View style={[styles.statusPill, { backgroundColor: color + "18" }]}><View style={[styles.dot, { backgroundColor: color }]} /><Text style={[styles.statusText, { color }]}>{value.toUpperCase()}</Text></View>;
}

function DiagnosticCard({ title, diagnostic }: { title: string; diagnostic: ServiceDiagnostic }) {
  return (
    <View style={styles.diagnosticCard}>
      <Text style={styles.cardLabel}>{title}</Text>
      <StatusPill value={diagnostic.status} />
      <Text style={styles.metric}>{diagnostic.latency_ms == null ? "—" : `${diagnostic.latency_ms.toFixed(0)} ms`}</Text>
      <Text style={styles.muted}>Diperiksa {formatDate(diagnostic.checked_at)}</Text>
    </View>
  );
}

export default function OperationsScreen() {
  const [data, setData] = useState<OfficeOperationsSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setError("");
      setData(await getOfficeOperations());
    } catch (value) {
      setError(value instanceof Error ? value.message : "Gagal memuat pemantauan operasional.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  if (loading && !data) {
    return <View style={styles.center}><ActivityIndicator size="large" color={theme.colors.primary} /><Text style={styles.muted}>Memeriksa layanan...</Text></View>;
  }

  return (
    <ScrollView contentContainerStyle={styles.page} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load(); }} />}>
      <Text style={styles.eyebrow}>NEXORA CONTROL PLANE</Text>
      <Text accessibilityRole="header" style={styles.title}>Operations</Text>
      <Text style={styles.subtitle}>Pantau pemeriksaan layanan dan peringatan operasional. Halaman ini hanya membaca status; tidak melakukan restart atau perubahan konfigurasi.</Text>
      {error ? <View style={styles.errorBox}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void load()}><Text style={styles.retry}>Coba lagi</Text></Pressable></View> : null}
      {data ? <>
        <View style={styles.overallCard}>
          <View style={styles.overallTop}>
            <View style={{ flex: 1 }}>
              <Text style={styles.overallLabel}>Status operasional</Text>
              <Text style={styles.overallStatus}>{data.status.toUpperCase()}</Text>
            </View>
            <StatusPill value={data.status} />
          </View>
          <Text style={styles.overallMeta}>Pemeriksaan terakhir: {formatDate(data.checked_at)}</Text>
        </View>

        <View style={styles.sectionHeader}>
          <Text accessibilityRole="header" style={styles.sectionTitle}>Service health</Text>
          <Text style={styles.muted}>Pemeriksaan langsung</Text>
        </View>
        <View style={styles.diagnostics}>
          <DiagnosticCard title="Database" diagnostic={data.diagnostics.database} />
          <DiagnosticCard title="Firebase" diagnostic={data.diagnostics.firebase} />
          <DiagnosticCard title="API inventory" diagnostic={data.diagnostics.api} />
        </View>

        <View style={styles.metricsRow}>
          <View style={styles.metricCard}>
            <Text style={styles.metric}>{data.metrics.api_route_count ?? "—"}</Text>
            <Text style={styles.cardLabel}>Rute API terdaftar</Text>
          </View>
          <View style={styles.metricCard}>
            <Text style={styles.metric}>{data.metrics.failed_audit_events_24h ?? "—"}</Text>
            <Text style={styles.cardLabel}>Kegagalan audit · 24 jam</Text>
          </View>
          <View style={styles.metricCard}>
            <Text style={styles.metric}>{data.metrics.background_jobs?.failed ?? "—"}</Text>
            <Text style={styles.cardLabel}>Background job gagal</Text>
          </View>
        </View>

        <View style={styles.metricCard}>
          <Text style={styles.cardLabel}>Scheduler reliability · {data.scheduler_monitoring.status === "awaiting_first_run" ? "AWAITING FIRST RUN" : data.scheduler_monitoring.status.toUpperCase()}</Text>
          <Text style={styles.metric}>{data.metrics.scheduler?.overdue ?? "—"} jadwal terlambat</Text>
          <Text style={styles.muted}>
            {data.metrics.scheduler?.configured ?? 0} dikonfigurasi · {data.metrics.scheduler?.unconfigured ?? 0} belum dikonfigurasi
          </Text>
        </View>

        <View style={styles.sectionHeader}>
          <Text accessibilityRole="header" style={styles.sectionTitle}>Alert Center</Text>
          <Text style={styles.muted}>{data.alert_count} peringatan</Text>
        </View>
        {data.alerts.length ? data.alerts.map((alert) => {
          const color = alert.severity === "critical" ? theme.colors.danger : theme.colors.warning;
          return (
            <View key={alert.id} style={styles.alertCard}>
              <View style={styles.alertTop}>
                <View style={[styles.alertMarker, { backgroundColor: color }]} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.alertTitle}>{alert.title}</Text>
                  <Text style={styles.alertSource}>{alert.source.toUpperCase()} · {alert.severity.toUpperCase()}</Text>
                </View>
              </View>
              <Text style={styles.alertMessage}>{alert.message}</Text>
              <Text style={styles.alertDate}>{formatDate(alert.occurred_at)}</Text>
            </View>
          );
        }) : <View style={styles.empty}><Text style={styles.emptyTitle}>Tidak ada peringatan aktif</Text><Text style={styles.muted}>Tidak ada kondisi layanan bermasalah atau kegagalan administratif yang terdeteksi dalam jendela pemeriksaan.</Text></View>}

        <View style={styles.infoBox}>
          <Text style={styles.infoTitle}>Batas pemeriksaan</Text>
          <Text style={styles.infoText}>{data.note}</Text>
          <Text style={styles.infoText}>Kegagalan audit dihitung dari peristiwa Control Plane dalam 24 jam terakhir. Background job berasal dari antrean domain yang terdaftar. Jadwal terlewat hanya dihitung jika interval deployment telah dikonfigurasi. Alert dihitung saat permintaan berlangsung, bukan dikirim sebagai notifikasi real-time.</Text>
        </View>
      </> : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: { padding: 20, paddingBottom: 40 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 10 },
  eyebrow: { color: theme.colors.primary, fontSize: 11, fontWeight: "800", letterSpacing: 1.2 },
  title: { color: theme.colors.text, fontSize: 26, fontWeight: "800", marginTop: 5 },
  subtitle: { color: theme.colors.muted, lineHeight: 20, marginTop: 7, marginBottom: 18 },
  overallCard: { backgroundColor: theme.colors.primary, borderRadius: 16, padding: 17, marginBottom: 22 },
  overallTop: { flexDirection: "row", alignItems: "center", gap: 10 },
  overallLabel: { color: "#DCE8F6", fontSize: 12 },
  overallStatus: { color: "#FFFFFF", fontSize: 23, fontWeight: "800", marginTop: 5 },
  overallMeta: { color: "#DCE8F6", fontSize: 10, marginTop: 12 },
  statusPill: { alignSelf: "flex-start", flexDirection: "row", alignItems: "center", gap: 5, borderRadius: 18, paddingHorizontal: 8, paddingVertical: 6 },
  dot: { width: 6, height: 6, borderRadius: 4 },
  statusText: { fontSize: 9, fontWeight: "800" },
  sectionHeader: { flexDirection: "row", alignItems: "baseline", justifyContent: "space-between", marginBottom: 10, marginTop: 4 },
  sectionTitle: { color: theme.colors.text, fontSize: 17, fontWeight: "800" },
  diagnostics: { gap: 8, marginBottom: 14 },
  diagnosticCard: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 13, padding: 13, gap: 7 },
  cardLabel: { color: theme.colors.muted, fontSize: 11, fontWeight: "600" },
  metric: { color: theme.colors.text, fontSize: 21, fontWeight: "800" },
  muted: { color: theme.colors.muted, fontSize: 10, lineHeight: 15 },
  metricsRow: { flexDirection: "row", gap: 9, marginBottom: 20 },
  metricCard: { flex: 1, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 13, padding: 13, gap: 5 },
  alertCard: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 13, padding: 14, marginBottom: 9 },
  alertTop: { flexDirection: "row", alignItems: "center", gap: 10 },
  alertMarker: { width: 9, height: 9, borderRadius: 6 },
  alertTitle: { color: theme.colors.text, fontSize: 13, fontWeight: "800" },
  alertSource: { color: theme.colors.muted, fontSize: 9, fontWeight: "700", marginTop: 4 },
  alertMessage: { color: theme.colors.text, fontSize: 11, lineHeight: 17, marginTop: 11 },
  alertDate: { color: theme.colors.muted, fontSize: 10, marginTop: 8 },
  empty: { borderWidth: 1, borderStyle: "dashed", borderColor: theme.colors.border, borderRadius: 13, padding: 17, marginBottom: 14, gap: 5 },
  emptyTitle: { color: theme.colors.success, fontSize: 13, fontWeight: "700" },
  infoBox: { backgroundColor: theme.colors.primarySoft, borderRadius: 13, padding: 13, marginTop: 8, gap: 6 },
  infoTitle: { color: theme.colors.text, fontSize: 12, fontWeight: "800" },
  infoText: { color: theme.colors.muted, fontSize: 10, lineHeight: 16 },
  errorBox: { backgroundColor: "#FCEDEE", borderRadius: 12, padding: 13, marginBottom: 14 },
  errorText: { color: theme.colors.danger, fontSize: 12 },
  retry: { color: theme.colors.primary, fontWeight: "700", marginTop: 7 },
});
