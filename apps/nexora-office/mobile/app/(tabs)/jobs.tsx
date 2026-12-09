import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { theme } from "@/constants/theme";
import { getOfficeJobs, type OfficeJobsSnapshot, type OfficeJobQueue, type OfficeWorkerComponent, type OfficeSchedule } from "@/lib/api";

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Waktu tidak tersedia" : date.toLocaleString();
}

function colorForStatus(status: string) {
  if (status === "healthy") return theme.colors.success;
  if (status === "degraded") return theme.colors.warning;
  return theme.colors.danger;
}

function Metric({ value, label }: { value: number; label: string }) {
  return <View style={styles.metricCard}><Text style={styles.metric}>{value}</Text><Text style={styles.metricLabel}>{label}</Text></View>;
}

function QueueCard({ queue }: { queue: OfficeJobQueue }) {
  const color = colorForStatus(queue.status);
  return (
    <View style={styles.card}>
      <View style={styles.cardHeader}>
        <View style={{ flex: 1 }}>
          <Text style={styles.queueName}>{queue.name}</Text>
          <Text style={styles.meta}>{queue.application.toUpperCase()} · {queue.jobs_total} JOB</Text>
        </View>
        <View style={[styles.pill, { backgroundColor: color + "18" }]}><Text style={[styles.pillText, { color }]}>{queue.status.toUpperCase()}</Text></View>
      </View>
      <View style={styles.countGrid}>
        <View><Text style={styles.count}>{queue.counts.pending}</Text><Text style={styles.countLabel}>Pending</Text></View>
        <View><Text style={styles.count}>{queue.counts.processing}</Text><Text style={styles.countLabel}>Processing</Text></View>
        <View><Text style={styles.count}>{queue.counts.succeeded}</Text><Text style={styles.countLabel}>Sukses</Text></View>
        <View><Text style={[styles.count, queue.counts.failed ? { color: theme.colors.danger } : null]}>{queue.counts.failed}</Text><Text style={styles.countLabel}>Gagal</Text></View>
      </View>
      <View style={styles.queueFooter}>
        <Text style={styles.footerText}>Retry: {queue.counts.retrying}</Text>
        <Text style={styles.footerText}>Lease stale: {queue.counts.stale_processing}</Text>
        <Text style={styles.footerText}>Tertunda lama: {queue.counts.overdue_pending}</Text>
      </View>
    </View>
  );
}

function WorkerCard({ component }: { component: OfficeWorkerComponent }) {
  const color = component.status === "healthy" ? theme.colors.success
    : component.status === "running" ? theme.colors.primary
    : component.status === "never_seen" ? theme.colors.muted : theme.colors.warning;
  const latest = component.instances[0];
  return (
    <View style={styles.card}>
      <View style={styles.cardHeader}>
        <View style={{ flex: 1 }}>
          <Text style={styles.queueName}>{component.name}</Text>
          <Text style={styles.meta}>{component.application.toUpperCase()} · {component.component_type.toUpperCase()}</Text>
        </View>
        <View style={[styles.pill, { backgroundColor: color + "18" }]}>
          <Text style={[styles.pillText, { color }]}>{component.status.replace("_", " ").toUpperCase()}</Text>
        </View>
      </View>
      {latest ? <>
        <Text style={styles.footerText}>Mulai terakhir: {formatDate(latest.last_started_at)}</Text>
        <Text style={styles.footerText}>Selesai terakhir: {latest.last_finished_at ? formatDate(latest.last_finished_at) : "Masih berjalan / belum selesai"}</Text>
        <Text style={styles.footerText}>Berhasil terakhir: {latest.last_success_at ? formatDate(latest.last_success_at) : "Belum ada"}</Text>
        <Text style={styles.footerText}>Jumlah eksekusi: {latest.run_count}</Text>
        {latest.last_error_type ? <Text style={styles.errorText}>Error type: {latest.last_error_type}</Text> : null}
      </> : <Text style={styles.muted}>Belum ada heartbeat dari command ini pada database.</Text>}
    </View>
  );
}

function ScheduleCard({ schedule }: { schedule: OfficeSchedule }) {
  const color = schedule.status === "on_schedule" ? theme.colors.success
    : schedule.status === "unconfigured" || schedule.status === "awaiting_first_run" ? theme.colors.muted
    : theme.colors.warning;
  const statusLabel = schedule.status.replaceAll("_", " ").toUpperCase();
  const intervalLabel = schedule.interval_seconds === null
    ? "Interval belum diatur"
    : schedule.interval_seconds >= 3600
      ? `${(schedule.interval_seconds / 3600).toFixed(1)} jam`
      : `${Math.round(schedule.interval_seconds / 60)} menit`;
  return (
    <View style={styles.card}>
      <View style={styles.cardHeader}>
        <View style={{ flex: 1 }}>
          <Text style={styles.queueName}>{schedule.name}</Text>
          <Text style={styles.meta}>{schedule.application.toUpperCase()} · {intervalLabel}</Text>
        </View>
        <View style={[styles.pill, { backgroundColor: color + "18" }]}>
          <Text style={[styles.pillText, { color }]}>{statusLabel}</Text>
        </View>
      </View>
      <Text style={styles.footerText}>Eksekusi terakhir: {schedule.last_started_at ? formatDate(schedule.last_started_at) : "Belum pernah tercatat"}</Text>
      <Text style={styles.footerText}>Eksekusi berikutnya: {schedule.next_due_at ? formatDate(schedule.next_due_at) : "Belum dapat dihitung"}</Text>
      <Text style={styles.footerText}>Toleransi keterlambatan: {schedule.grace_seconds === null ? "Tidak valid" : `${schedule.grace_seconds} detik`}</Text>
      {schedule.late_by_seconds ? <Text style={styles.errorText}>Terlambat sekitar {Math.ceil(schedule.late_by_seconds / 60)} menit.</Text> : null}
      {schedule.status === "unconfigured" ? <Text style={styles.muted}>Atur interval environment sesuai jadwal scheduler produksi.</Text> : null}
      {schedule.status === "awaiting_first_run" ? <Text style={styles.muted}>Interval tersedia, tetapi belum ada eksekusi pertama yang tercatat.</Text> : null}
      {schedule.status === "invalid_config" ? <Text style={styles.errorText}>Nilai interval atau grace period tidak valid.</Text> : null}
      {schedule.last_execution_status === "failed" ? <Text style={styles.errorText}>Eksekusi terakhir gagal. Detail error tidak ditampilkan.</Text> : null}
    </View>
  );
}

export default function JobsScreen() {
  const [data, setData] = useState<OfficeJobsSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setError("");
      setData(await getOfficeJobs());
    } catch (value) {
      setError(value instanceof Error ? value.message : "Gagal memuat antrean background job.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  if (loading && !data) {
    return <View style={styles.center}><ActivityIndicator size="large" color={theme.colors.primary} /><Text style={styles.muted}>Memuat status job...</Text></View>;
  }

  return (
    <ScrollView contentContainerStyle={styles.page} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load(); }} />}>
      <Text style={styles.eyebrow}>NEXORA CONTROL PLANE</Text>
      <Text accessibilityRole="header" style={styles.title}>Background jobs</Text>
      <Text style={styles.subtitle}>Ringkasan antrean durable yang sudah dimiliki domain Nexverse dan Day-Date. Halaman ini hanya membaca metrik; tidak menjalankan ulang atau mengubah job.</Text>
      {error ? <View style={styles.errorBox}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void load()}><Text style={styles.retry}>Coba lagi</Text></Pressable></View> : null}
      {data ? <>
        <View style={styles.overviewCard}>
          <View style={styles.overviewTop}>
            <View style={{ flex: 1 }}>
              <Text style={styles.overviewLabel}>Queue status</Text>
              <Text style={styles.overviewStatus}>{data.status.toUpperCase()}</Text>
            </View>
            <Text style={styles.overviewTime}>{formatDate(data.checked_at)}</Text>
          </View>
          <Text style={styles.overviewCaption}>{data.summary.queues_monitored} antrean terdaftar · {data.summary.jobs_total} job tercatat</Text>
        </View>
        <View style={styles.metricsGrid}>
          <Metric value={data.summary.pending} label="Pending" />
          <Metric value={data.summary.processing} label="Processing" />
          <Metric value={data.summary.failed} label="Failed" />
          <Metric value={data.summary.retrying} label="Menunggu retry" />
          <Metric value={data.summary.stale_processing} label="Lease stale" />
          <Metric value={data.summary.overdue_pending} label="Backlog >15 menit" />
        </View>
        <Text accessibilityRole="header" style={styles.sectionTitle}>Worker & scheduler execution</Text>
        <Text style={styles.muted}>Status berasal dari eksekusi command terakhir yang tercatat, bukan probe uptime proses.</Text>
        <View style={styles.metricsGrid}>
          <Metric value={data.worker_monitoring.summary.components_seen} label="Pernah berjalan" />
          <Metric value={data.worker_monitoring.summary.components_never_seen} label="Belum pernah tercatat" />
          <Metric value={data.worker_monitoring.summary.components_degraded} label="Perlu diperiksa" />
        </View>
        {data.worker_monitoring.components.map((component) => <WorkerCard key={component.id} component={component} />)}
        <View style={styles.infoBox}>
          <Text style={styles.infoTitle}>Batas heartbeat</Text>
          {data.worker_monitoring.limitations.map((item, index) => <Text key={index} style={styles.muted}>• {item}</Text>)}
        </View>
        <Text accessibilityRole="header" style={styles.sectionTitle}>Scheduler reliability</Text>
        <Text style={styles.muted}>Keterlambatan dihitung hanya untuk interval yang dikonfigurasi oleh deployment.</Text>
        <View style={styles.metricsGrid}>
          <Metric value={data.schedule_monitoring.summary.configured} label="Jadwal dikonfigurasi" />
          <Metric value={data.schedule_monitoring.summary.overdue} label="Terlambat" />
          <Metric value={data.schedule_monitoring.summary.unconfigured} label="Belum dikonfigurasi" />
          <Metric value={data.schedule_monitoring.summary.failed} label="Eksekusi gagal" />
        </View>
        {data.schedule_monitoring.schedules.map((schedule) => <ScheduleCard key={schedule.id} schedule={schedule} />)}
        <View style={styles.infoBox}>
          <Text style={styles.infoTitle}>Catatan konfigurasi scheduler</Text>
          {data.schedule_monitoring.limitations.map((item, index) => <Text key={index} style={styles.muted}>• {item}</Text>)}
        </View>
        <Text accessibilityRole="header" style={styles.sectionTitle}>Queue registry</Text>
        {data.queues.map((queue) => <QueueCard key={queue.id} queue={queue} />)}
        <Text accessibilityRole="header" style={styles.sectionTitle}>Kegagalan terbaru</Text>
        {data.recent_failures.length ? data.recent_failures.map((failure) => (
          <View key={failure.id} style={styles.failureCard}>
            <Text style={styles.failureTitle}>{failure.queue_name}</Text>
            <Text style={styles.meta}>{failure.application.toUpperCase()} · {failure.attempts} percobaan</Text>
            <Text style={styles.failureDate}>{formatDate(failure.failed_at)}</Text>
            <Text style={styles.muted}>{failure.error_present ? "Detail error disembunyikan dari dashboard." : "Tidak ada detail error yang tercatat."}</Text>
          </View>
        )) : <View style={styles.empty}><Text style={styles.emptyTitle}>Tidak ada job gagal</Text><Text style={styles.muted}>Tidak ada job dalam status failed pada antrean yang dipantau.</Text></View>}
        <View style={styles.infoBox}>
          <Text style={styles.infoTitle}>Batas pemantauan</Text>
          {data.limitations.map((item, index) => <Text key={index} style={styles.muted}>• {item}</Text>)}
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
  overviewCard: { backgroundColor: theme.colors.primary, borderRadius: 16, padding: 16, marginBottom: 14 },
  overviewTop: { flexDirection: "row", alignItems: "center", gap: 8 },
  overviewLabel: { color: "#DCE8F6", fontSize: 11 },
  overviewStatus: { color: "#FFFFFF", fontSize: 22, fontWeight: "800", marginTop: 4 },
  overviewTime: { color: "#DCE8F6", fontSize: 9, maxWidth: 130, textAlign: "right" },
  overviewCaption: { color: "#DCE8F6", fontSize: 10, marginTop: 12 },
  metricsGrid: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 20 },
  metricCard: { width: "31.5%", flexGrow: 1, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 12, padding: 11, gap: 4 },
  metric: { color: theme.colors.text, fontSize: 20, fontWeight: "800" },
  metricLabel: { color: theme.colors.muted, fontSize: 9 },
  sectionTitle: { color: theme.colors.text, fontSize: 17, fontWeight: "800", marginBottom: 10, marginTop: 4 },
  card: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 14, padding: 13, marginBottom: 9, gap: 12 },
  cardHeader: { flexDirection: "row", alignItems: "center", gap: 8 },
  queueName: { color: theme.colors.text, fontSize: 13, fontWeight: "800" },
  meta: { color: theme.colors.muted, fontSize: 9, marginTop: 4 },
  pill: { borderRadius: 16, paddingHorizontal: 8, paddingVertical: 6 },
  pillText: { fontSize: 8, fontWeight: "800" },
  countGrid: { flexDirection: "row", justifyContent: "space-between" },
  count: { color: theme.colors.text, fontSize: 18, fontWeight: "800" },
  countLabel: { color: theme.colors.muted, fontSize: 9, marginTop: 3 },
  queueFooter: { borderTopWidth: 1, borderTopColor: theme.colors.border, paddingTop: 9, gap: 4 },
  footerText: { color: theme.colors.muted, fontSize: 9 },
  failureCard: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 12, padding: 13, marginBottom: 8, gap: 4 },
  failureTitle: { color: theme.colors.text, fontSize: 12, fontWeight: "800" },
  failureDate: { color: theme.colors.text, fontSize: 10, marginTop: 4 },
  empty: { borderWidth: 1, borderStyle: "dashed", borderColor: theme.colors.border, borderRadius: 13, padding: 16, marginBottom: 12, gap: 5 },
  emptyTitle: { color: theme.colors.success, fontSize: 12, fontWeight: "700" },
  infoBox: { backgroundColor: theme.colors.primarySoft, borderRadius: 13, padding: 13, marginTop: 10, gap: 7 },
  infoTitle: { color: theme.colors.text, fontSize: 12, fontWeight: "800" },
  muted: { color: theme.colors.muted, fontSize: 9, lineHeight: 15 },
  errorBox: { backgroundColor: "#FCEDEE", borderRadius: 12, padding: 13, marginBottom: 14 },
  errorText: { color: theme.colors.danger, fontSize: 12 },
  retry: { color: theme.colors.primary, fontWeight: "700", marginTop: 7 },
});
