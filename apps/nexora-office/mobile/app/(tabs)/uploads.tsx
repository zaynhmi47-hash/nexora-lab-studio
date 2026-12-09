import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { theme } from "@/constants/theme";
import { getOfficeNexverseUploads, reconcileOfficeNexverseUpload, type OfficeNexverseUploadsSnapshot } from "@/lib/api";

function formatBytes(value: number) {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Waktu tidak tersedia" : date.toLocaleString();
}

function Metric({ value, label }: { value: number; label: string }) {
  return <View style={styles.metric}><Text style={styles.metricValue}>{value}</Text><Text style={styles.metricLabel}>{label}</Text></View>;
}

export default function UploadsScreen() {
  const [data, setData] = useState<OfficeNexverseUploadsSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [recoveringId, setRecoveringId] = useState<string | null>(null);
  const idempotencyKeys = useRef<Record<string, string>>({});

  const load = useCallback(async () => {
    try {
      setError("");
      setData(await getOfficeNexverseUploads());
    } catch (value) {
      setError(value instanceof Error ? value.message : "Gagal memuat lifecycle upload Nexverse.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const reconcile = useCallback(async (sessionId: string) => {
    try {
      setRecoveringId(sessionId);
      setError("");
      setNotice("");
      const idempotencyKey = idempotencyKeys.current[sessionId] ?? [
        "office",
        sessionId,
        Date.now().toString(36),
        Math.random().toString(36).slice(2),
      ].join(":");
      idempotencyKeys.current[sessionId] = idempotencyKey;
      const result = await reconcileOfficeNexverseUpload(sessionId, idempotencyKey);
      delete idempotencyKeys.current[sessionId];
      await load();
      setNotice(result.detail);
    } catch (value) {
      if (value && typeof value === "object" && "status" in value && typeof value.status === "number") {
        delete idempotencyKeys.current[sessionId];
      }
      setError(value instanceof Error ? value.message : "Rekonsiliasi provider gagal.");
    } finally {
      setRecoveringId(null);
    }
  }, [load]);

  if (loading && !data) {
    return <View style={styles.center}><ActivityIndicator size="large" color={theme.colors.primary} /><Text style={styles.muted}>Memuat lifecycle upload...</Text></View>;
  }

  return (
    <ScrollView contentContainerStyle={styles.page} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load(); }} />}>
      <Text style={styles.eyebrow}>NEXORA CONTROL PLANE</Text>
      <Text accessibilityRole="header" style={styles.title}>Nexverse upload lifecycle</Text>
      <Text style={styles.subtitle}>Pemantauan lifecycle dan kebijakan pemulihan. Dashboard hanya mengizinkan pembacaan ulang status provider pada sesi yang masih valid; transfer byte tidak pernah di-retry dari Control Plane.</Text>
      {error ? <View style={styles.errorBox}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void load()}><Text style={styles.retry}>Coba lagi</Text></Pressable></View> : null}
      {notice ? <View style={styles.infoBox}><Text style={styles.body}>{notice}</Text></View> : null}
      {data ? <>
        <View style={styles.statusCard}>
          <Text style={styles.statusLabel}>STATUS LIFECYCLE</Text>
          <Text style={styles.statusValue}>{data.status.toUpperCase()}</Text>
          <Text style={styles.muted}>Snapshot {formatDate(data.checked_at)} · {data.summary.sessions_total} sesi tercatat</Text>
        </View>
        <View style={styles.grid}>
          <Metric value={data.summary.created} label="Created" />
          <Metric value={data.summary.verifying} label="Verifying" />
          <Metric value={data.summary.uploaded} label="Uploaded" />
          <Metric value={data.summary.processing} label="Processing" />
          <Metric value={data.summary.ready} label="Ready" />
          <Metric value={data.summary.failed} label="Failed" />
          <Metric value={data.summary.rejected} label="Rejected" />
          <Metric value={data.summary.expired} label="Expired" />
        </View>
        <Text accessibilityRole="header" style={styles.sectionTitle}>Lifecycle alerts</Text>
        {data.alerts.length ? data.alerts.map((alert) => (
          <View key={alert.id} style={styles.alertCard}>
            <Text style={styles.alertTitle}>{alert.title} · {alert.count}</Text>
            <Text style={styles.body}>{alert.message}</Text>
          </View>
        )) : <View style={styles.empty}><Text style={styles.emptyTitle}>Tidak ada anomali yang terdeteksi</Text><Text style={styles.muted}>Tidak ada kondisi peringatan pada snapshot database ini.</Text></View>}
        <View style={styles.metricsRow}>
          <Metric value={data.summary.expired_but_open} label="Created melewati expiry" />
          <Metric value={data.summary.stale_verification} label="Verifikasi >10 menit" />
          <Metric value={data.summary.stale_processing} label="Processing lease >15 menit" />
        </View>
        <Text accessibilityRole="header" style={styles.sectionTitle}>Transfer resumable terpantau</Text>
        <View style={styles.metricsRow}>
          <Metric value={data.summary.resumable_sessions} label="Sesi resumable" />
          <Metric value={data.summary.transfer_in_progress} label="Transfer berjalan" />
          <Metric value={data.summary.transfer_awaiting_completion} label="Menunggu completion" />
        </View>
        {data.transfer_progress.length ? data.transfer_progress.map((item) => (
          <View key={item.id} style={styles.card}>
            <Text style={styles.cardTitle}>{item.asset_type.toUpperCase()} · {item.state.replace(/_/g, " ").toUpperCase()}</Text>
            <Text style={styles.muted}>Sesi {item.id}</Text>
            <View style={styles.progressTrack}>
              <View style={[styles.progressFill, { width: `${item.progress_percent ?? 0}%` }]} />
            </View>
            <Text style={styles.body}>{item.progress_percent === null ? "Progress tidak tersedia" : `${item.progress_percent}%`} · {formatBytes(item.acknowledged_bytes)} / {formatBytes(item.expected_bytes)}</Text>
            <Text style={styles.muted}>Berdasarkan offset terakhir yang dikonfirmasi provider; bukan estimasi client.</Text>
          </View>
        )) : <View style={styles.empty}><Text style={styles.emptyTitle}>Tidak ada sesi resumable aktif</Text><Text style={styles.muted}>Upload Firebase client-side atau sesi yang belum memulai resumable transfer tidak menyediakan progress byte terverifikasi.</Text></View>}
        <Text accessibilityRole="header" style={styles.sectionTitle}>Insiden transfer provider</Text>
        <Text style={styles.muted}>Insiden ini tersimpan sebagai audit event. Rekonsiliasi hanya membaca offset terbaru dari provider, tidak mengirim ulang chunk.</Text>
        {data.transfer_incidents.length ? data.transfer_incidents.map((item) => (
          <View key={item.id} style={styles.card}>
            <Text style={styles.cardTitle}>TRANSFER FAILED · {item.failure_stage.replace(/_/g, " ").toUpperCase()}</Text>
            <Text style={styles.muted}>Sesi {item.session_id}</Text>
            <Text style={styles.muted}>Error type: {item.error_type} · {formatDate(item.occurred_at)}</Text>
            {item.correlation_id ? <Text style={styles.muted}>Correlation: {item.correlation_id}</Text> : null}
            <Text style={styles.body}>Kebijakan: {item.recovery_policy.action_label}</Text>
            <Text style={styles.muted}>{item.recovery_policy.reason}</Text>
            {item.recovery_policy.action === "reconcile_provider_status" && data.actions.can_reconcile ? (
              <Pressable
                accessibilityRole="button"
                disabled={recoveringId !== null}
                onPress={() => void reconcile(item.session_id)}
                style={[styles.reconcileButton, recoveringId === item.session_id && styles.reconcileButtonDisabled]}
              >
                <Text style={styles.reconcileButtonText}>{recoveringId === item.session_id ? "Memeriksa provider..." : item.recovery_policy.action_label}</Text>
              </Pressable>
            ) : item.recovery_policy.action === "reconcile_provider_status" ? (
              <Text style={styles.muted}>Aksi ini memerlukan izin operations.manage.</Text>
            ) : (
              <Text style={styles.muted}>Tidak ada aksi pemulihan operator yang diizinkan untuk kondisi ini.</Text>
            )}
          </View>
        )) : <View style={styles.empty}><Text style={styles.emptyTitle}>Tidak ada insiden transfer tercatat</Text></View>}
        {data.actions.can_view_action_history ? <>
          <Text accessibilityRole="header" style={styles.sectionTitle}>Riwayat aksi operator</Text>
          <Text style={styles.muted}>Riwayat ini berasal dari receipt aksi backend. Key idempotensi dan payload internal tidak ditampilkan.</Text>
          {data.operator_actions.length ? data.operator_actions.map((action) => (
            <View key={action.id} style={styles.card}>
              <Text style={styles.cardTitle}>REKONSILIASI UPLOAD · {action.response_status !== null && action.response_status >= 200 && action.response_status < 300 ? "BERHASIL" : action.response_status !== null ? "GAGAL" : action.status.toUpperCase()}</Text>
              <Text style={styles.muted}>Sesi {action.session_id}</Text>
              <Text style={styles.muted}>Operator: {action.actor_email}</Text>
              <Text style={styles.muted}>HTTP {action.response_status ?? "belum selesai"} · {formatDate(action.occurred_at)}</Text>
            </View>
          )) : <View style={styles.empty}><Text style={styles.emptyTitle}>Belum ada aksi operator</Text></View>}
        </> : null}
        {data.operator_action_monitoring ? <>
          <Text accessibilityRole="header" style={styles.sectionTitle}>Anomali aktivitas operator</Text>
          <View style={styles.card}>
            <Text style={styles.cardTitle}>STATUS DETEKSI · {data.operator_action_monitoring.status.toUpperCase()}</Text>
            {data.operator_action_monitoring.summary ? <>
              <View style={styles.metricsRow}>
                <Metric value={data.operator_action_monitoring.summary.idempotency_conflicts_24h} label="Konflik key · 24 jam" />
                <Metric value={data.operator_action_monitoring.summary.failed_reconciliations_1h} label="Rekonsiliasi gagal · 1 jam" />
              </View>
              <View style={styles.metricsRow}>
                <Metric value={data.operator_action_monitoring.summary.operators_with_action_burst_1h} label="Operator dengan lonjakan" />
                <Metric value={data.operator_action_monitoring.summary.actions_by_burst_operators_1h} label="Aksi pada kelompok" />
              </View>
            </> : <Text style={styles.muted}>Metrik anomali sementara tidak tersedia.</Text>}
          </View>
          {data.operator_action_monitoring.alerts.length ? data.operator_action_monitoring.alerts.map((alert) => (
            <View key={alert.id} style={styles.alertCard}>
              <Text style={styles.alertTitle}>{alert.title} · {alert.count}</Text>
              <Text style={styles.body}>{alert.message}</Text>
            </View>
          )) : <View style={styles.empty}><Text style={styles.emptyTitle}>Tidak ada ambang anomali yang terlampaui</Text><Text style={styles.muted}>Ini bukan jaminan tidak ada aktivitas berisiko.</Text></View>}
          {data.operator_action_monitoring.limitations.map((item, index) => <Text key={index} style={styles.muted}>• {item}</Text>)}
        </> : null}
                <Text accessibilityRole="header" style={styles.sectionTitle}>Kegagalan pemrosesan dan sesi</Text>
        <Text style={styles.muted}>{data.summary.processing_failures} kegagalan pemrosesan aset tercatat. Kegagalan request transfer yang tidak tersimpan di backend tidak dihitung sebagai processing failure.</Text>
        {data.recent_failures.length ? data.recent_failures.map((item) => (
          <View key={item.id} style={styles.card}>
            <Text style={styles.cardTitle}>{item.asset_type.toUpperCase()} · {item.status.toUpperCase()}</Text>
            <Text style={styles.muted}>Sesi {item.id}</Text>
            <Text style={styles.muted}>Waktu: {formatDate(item.occurred_at)}</Text>
            <Text style={styles.muted}>Malware scan: {item.malware_scan_status}</Text>
            <Text style={styles.muted}>{item.error_present ? "Detail error disembunyikan." : "Tidak ada detail error."}</Text>
          </View>
        )) : <View style={styles.empty}><Text style={styles.emptyTitle}>Tidak ada kegagalan terbaru</Text></View>}
        <View style={styles.infoBox}>
          <Text style={styles.sectionTitle}>Batas pemantauan</Text>
          {data.limitations.map((item, index) => <Text key={index} style={styles.body}>• {item}</Text>)}
        </View>
      </> : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: { padding: 20, paddingBottom: 42 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 10 },
  eyebrow: { color: theme.colors.primary, fontSize: 11, fontWeight: "800", letterSpacing: 1.2 },
  title: { color: theme.colors.text, fontSize: 25, fontWeight: "800", marginTop: 5 },
  subtitle: { color: theme.colors.muted, lineHeight: 20, marginTop: 7, marginBottom: 18 },
  statusCard: { backgroundColor: theme.colors.primary, borderRadius: 15, padding: 16, marginBottom: 14, gap: 5 },
  statusLabel: { color: "#DCE8F6", fontSize: 10, fontWeight: "700" },
  statusValue: { color: "#FFFFFF", fontSize: 23, fontWeight: "800" },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 18 },
  metricsRow: { flexDirection: "row", gap: 8, marginBottom: 18 },
  metric: { flex: 1, minWidth: "28%", backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 12, padding: 11, gap: 4 },
  metricValue: { color: theme.colors.text, fontSize: 20, fontWeight: "800" },
  metricLabel: { color: theme.colors.muted, fontSize: 9 },
  sectionTitle: { color: theme.colors.text, fontSize: 16, fontWeight: "800", marginBottom: 9, marginTop: 4 },
  card: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 13, padding: 13, marginBottom: 8, gap: 5 },
  cardTitle: { color: theme.colors.text, fontSize: 12, fontWeight: "800" },
  progressTrack: { height: 8, borderRadius: 8, backgroundColor: theme.colors.border, overflow: "hidden", marginTop: 4 },
  progressFill: { height: 8, borderRadius: 8, backgroundColor: theme.colors.primary },
  reconcileButton: { alignSelf: "flex-start", backgroundColor: theme.colors.primary, borderRadius: 9, paddingHorizontal: 12, paddingVertical: 9, marginTop: 6 },
  reconcileButtonDisabled: { opacity: 0.55 },
  reconcileButtonText: { color: "#FFFFFF", fontSize: 10, fontWeight: "800" },
  alertCard: { backgroundColor: "#FFF4E5", borderRadius: 12, padding: 13, marginBottom: 8, gap: 5 },
  alertTitle: { color: "#8A4B08", fontSize: 12, fontWeight: "800" },
  body: { color: theme.colors.muted, fontSize: 10, lineHeight: 16 },
  muted: { color: theme.colors.muted, fontSize: 9, lineHeight: 15 },
  empty: { borderWidth: 1, borderStyle: "dashed", borderColor: theme.colors.border, borderRadius: 12, padding: 14, marginBottom: 10, gap: 5 },
  emptyTitle: { color: theme.colors.success, fontSize: 12, fontWeight: "700" },
  infoBox: { backgroundColor: theme.colors.primarySoft, borderRadius: 13, padding: 13, marginTop: 10, gap: 7 },
  errorBox: { backgroundColor: "#FCEDEE", borderRadius: 12, padding: 13, marginBottom: 14 },
  errorText: { color: theme.colors.danger, fontSize: 12 },
  retry: { color: theme.colors.primary, fontWeight: "700", marginTop: 7 },
});
