import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { disableOfficePushNotifications, enableOfficePushNotifications, getOfficePushPermissionState } from "@/lib/notifications";
import { theme } from "@/constants/theme";
import { getOfficeSecurityOverview, type OfficeSecurityOverview } from "@/lib/api";

const eventLabels: Record<string, string> = {
  login_verified: "Login terverifikasi",
  device_registered: "Perangkat didaftarkan",
  device_seen: "Perangkat aktif",
  device_trusted: "Perangkat dipercaya",
  device_revoked: "Perangkat dicabut",
  all_sessions_revoked: "Semua sesi dicabut",
};

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Waktu tidak tersedia" : date.toLocaleString();
}

export default function SecurityScreen() {
  const [data, setData] = useState<OfficeSecurityOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [pushBusy, setPushBusy] = useState(false);
  const [pushEnabled, setPushEnabled] = useState(false);
  const [pushAvailable, setPushAvailable] = useState(false);
  const [pushMessage, setPushMessage] = useState("");

  const togglePush = useCallback(async () => {
    setPushBusy(true);
    setPushMessage("");
    try {
      if (pushEnabled) {
        await disableOfficePushNotifications();
        setPushEnabled(false);
        setPushMessage("Notifikasi keamanan dinonaktifkan untuk perangkat ini.");
      } else {
        await enableOfficePushNotifications();
        setPushEnabled(true);
        setPushMessage("Token perangkat berhasil didaftarkan. Pengiriman insiden menggunakan outbox FCM backend dan memerlukan scheduler aktif.");
      }
    } catch (value) {
      setPushMessage(value instanceof Error ? value.message : "Pengaturan notifikasi gagal.");
    } finally {
      setPushBusy(false);
    }
  }, [pushEnabled]);

  const load = useCallback(async () => {
    try {
      setError("");
      setData(await getOfficeSecurityOverview(30));
    } catch (value) {
      setError(value instanceof Error ? value.message : "Gagal memuat Security Center.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load();
    void getOfficePushPermissionState().then((state) => {
      setPushEnabled(state === "granted");
      setPushAvailable(state !== "unsupported");
    }).catch(() => setPushAvailable(true));
  }, [load]);

  if (loading) {
    return <View style={styles.center}><ActivityIndicator size="large" color={theme.colors.primary} /><Text style={styles.muted}>Memuat Security Center...</Text></View>;
  }

  return (
    <ScrollView contentContainerStyle={styles.page} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load(); }} />}>
      <Text style={styles.eyebrow}>NEXORA CONTROL PLANE</Text>
      <Text accessibilityRole="header" style={styles.title}>Security Center</Text>
      <Text style={styles.subtitle}>Pantau autentikasi dan inventaris perangkat lintas akun. Data bersumber dari catatan Identity; lokasi dan alamat IP tidak disimpulkan.</Text>
      {pushAvailable ? <View style={styles.pushCard}>
        <Text style={styles.pushTitle}>Notifikasi keamanan perangkat</Text>
        <Text style={styles.pushDescription}>Daftarkan token native perangkat Android ke Identity. Token dikirim melalui koneksi terenkripsi dan disimpan terenkripsi di backend.</Text>
        <Pressable accessibilityRole="button" disabled={pushBusy} onPress={() => { void togglePush(); }} style={[styles.pushButton, pushEnabled && styles.pushButtonDisabled, pushBusy && styles.pushButtonBusy]}>
          <Text style={styles.pushButtonText}>{pushBusy ? "Memproses..." : pushEnabled ? "Nonaktifkan notifikasi" : "Aktifkan notifikasi"}</Text>
        </Pressable>
        {pushMessage ? <Text style={styles.pushMessage}>{pushMessage}</Text> : null}
        <Text style={styles.pushFootnote}>FCM Android menggunakan antrean outbox, retry terbatas, dan worker terjadwal. Status pengiriman insiden tersedia pada tab Incidents. Verifikasi penerimaan tetap memerlukan perangkat Android fisik; iOS/APNs belum diaktifkan.</Text>
      </View> : null}
      {error ? <View style={styles.errorBox}><Text style={styles.errorText}>{error}</Text></View> : null}
      {data ? <>
        <View style={styles.metrics}>
          <View style={styles.metric}><Text style={styles.metricValue}>{data.summary.active_devices}</Text><Text style={styles.metricLabel}>Perangkat aktif</Text></View>
          <View style={styles.metric}><Text style={styles.metricValue}>{data.summary.revoked_devices}</Text><Text style={styles.metricLabel}>Perangkat dicabut</Text></View>
          <View style={styles.metric}><Text style={styles.metricValue}>{data.summary.login_events_returned}</Text><Text style={styles.metricLabel}>Aktivitas terbaru</Text></View>
        </View>
        <View style={styles.sectionHeader}><Text accessibilityRole="header" style={styles.sectionTitle}>Riwayat autentikasi</Text><Text style={styles.sectionMeta}>30 peristiwa terakhir</Text></View>
        {data.events.length ? data.events.map((event, index) => (
          <View key={`${event.user_id}-${event.occurred_at}-${index}`} style={styles.card}>
            <View style={styles.eventTop}>
              <View style={styles.eventIcon}><Text style={styles.eventIconText}>↗</Text></View>
              <View style={styles.eventContent}>
                <Text style={styles.eventTitle}>{eventLabels[event.event_type] ?? event.event_type}</Text>
                <Text style={styles.email}>{event.email}</Text>
              </View>
            </View>
            <Text style={styles.detail}>{event.device ? `${event.device.display_name || "Perangkat"} · ${event.device.platform}` : "Perangkat tidak teridentifikasi"}</Text>
            <Text style={styles.timestamp}>{formatDate(event.occurred_at)}</Text>
          </View>
        )) : <View style={styles.empty}><Text style={styles.emptyText}>Belum ada peristiwa autentikasi yang tercatat.</Text></View>}
        <View style={styles.sectionHeader}><Text accessibilityRole="header" style={styles.sectionTitle}>Inventaris perangkat</Text><Text style={styles.sectionMeta}>Maksimal 100 perangkat</Text></View>
        {data.devices.length ? data.devices.map((device) => (
          <View key={device.id} style={styles.deviceCard}>
            <View style={styles.deviceTop}>
              <View style={styles.deviceIcon}><Text style={styles.deviceIconText}>▣</Text></View>
              <View style={styles.eventContent}>
                <Text style={styles.eventTitle}>{device.display_name || "Perangkat tanpa nama"}</Text>
                <Text style={styles.email}>{device.email}</Text>
              </View>
              <View style={[styles.status, device.revoked_at ? styles.statusRevoked : styles.statusActive]}>
                <Text style={[styles.statusText, { color: device.revoked_at ? theme.colors.danger : theme.colors.success }]}>{device.revoked_at ? "Dicabut" : "Aktif"}</Text>
              </View>
            </View>
            <Text style={styles.detail}>{device.platform.toUpperCase()} · {device.trusted_at ? "Dipercaya" : "Belum dipercaya"}</Text>
            <Text style={styles.timestamp}>Terakhir terlihat: {formatDate(device.last_seen_at)}</Text>
          </View>
        )) : <View style={styles.empty}><Text style={styles.emptyText}>Belum ada perangkat terdaftar.</Text></View>}
        <Text style={styles.footnote}>Tampilan ini bersifat baca-saja. Pencabutan sesi Firebase saat ini berlaku untuk seluruh sesi akun terkait, bukan hanya satu perangkat. Tindakan tersebut belum disediakan di layar ini.</Text>
        <Text style={styles.updated}>Diperiksa: {formatDate(data.checked_at)}</Text>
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
  pushCard: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 14, padding: 14, marginBottom: 22 },
  pushTitle: { color: theme.colors.text, fontSize: 14, fontWeight: "800" },
  pushDescription: { color: theme.colors.muted, fontSize: 11, lineHeight: 17, marginTop: 6 },
  pushButton: { backgroundColor: theme.colors.primary, borderRadius: 10, padding: 12, alignItems: "center", marginTop: 12 },
  pushButtonDisabled: { backgroundColor: theme.colors.danger },
  pushButtonBusy: { opacity: 0.6 },
  pushButtonText: { color: "#FFFFFF", fontSize: 12, fontWeight: "800" },
  pushMessage: { color: theme.colors.text, fontSize: 11, lineHeight: 16, marginTop: 9 },
  pushFootnote: { color: theme.colors.muted, fontSize: 10, lineHeight: 15, marginTop: 9 },
  metrics: { flexDirection: "row", gap: 8, marginBottom: 24 },
  metric: { flex: 1, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 13, padding: 12 },
  metricValue: { color: theme.colors.text, fontSize: 22, fontWeight: "800" },
  metricLabel: { color: theme.colors.muted, fontSize: 10, marginTop: 3 },
  sectionHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "baseline", marginBottom: 10, marginTop: 3 },
  sectionTitle: { color: theme.colors.text, fontSize: 17, fontWeight: "800" },
  sectionMeta: { color: theme.colors.muted, fontSize: 10 },
  card: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 14, padding: 14, marginBottom: 9 },
  eventTop: { flexDirection: "row", alignItems: "center", gap: 10 },
  eventIcon: { width: 36, height: 36, borderRadius: 11, backgroundColor: theme.colors.primarySoft, alignItems: "center", justifyContent: "center" },
  eventIconText: { color: theme.colors.primary, fontSize: 18, fontWeight: "800" },
  eventContent: { flex: 1 },
  eventTitle: { color: theme.colors.text, fontSize: 13, fontWeight: "700" },
  email: { color: theme.colors.muted, fontSize: 11, marginTop: 3 },
  detail: { color: theme.colors.text, fontSize: 11, marginTop: 11 },
  timestamp: { color: theme.colors.muted, fontSize: 10, marginTop: 5 },
  deviceCard: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 14, padding: 14, marginBottom: 9 },
  deviceTop: { flexDirection: "row", alignItems: "center", gap: 10 },
  deviceIcon: { width: 36, height: 36, borderRadius: 11, backgroundColor: theme.colors.primarySoft, alignItems: "center", justifyContent: "center" },
  deviceIconText: { color: theme.colors.primary, fontSize: 17 },
  status: { borderRadius: 20, paddingHorizontal: 9, paddingVertical: 5 },
  statusActive: { backgroundColor: "#E8F5EF" },
  statusRevoked: { backgroundColor: "#FCEDEE" },
  statusText: { fontSize: 10, fontWeight: "700" },
  empty: { borderWidth: 1, borderStyle: "dashed", borderColor: theme.colors.border, borderRadius: 13, padding: 18, marginBottom: 16 },
  emptyText: { color: theme.colors.muted, fontSize: 12, textAlign: "center" },
  errorBox: { backgroundColor: "#FCEDEE", borderRadius: 12, padding: 13, marginBottom: 14 },
  errorText: { color: theme.colors.danger, fontSize: 12 },
  footnote: { color: theme.colors.muted, fontSize: 11, lineHeight: 17, marginTop: 12 },
  updated: { color: theme.colors.muted, fontSize: 10, marginTop: 10 },
  muted: { color: theme.colors.muted, fontSize: 12 },
});
