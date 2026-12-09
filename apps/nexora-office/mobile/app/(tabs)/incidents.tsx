import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { theme } from "@/constants/theme";
import { disableOfficePushNotifications, enableOfficePushNotifications, getOfficePushPermissionState } from "@/lib/notifications";
import {
  createOfficeSecurityIncident,
  getOfficeSecurityIncidents,
  markOfficeIncidentNotificationRead,
  updateOfficeSecurityIncident,
  type OfficeSecurityIncident,
  type OfficeSecurityIncidentsSnapshot,
} from "@/lib/api";

function dateLabel(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Waktu tidak tersedia" : date.toLocaleString();
}

export default function IncidentsScreen() {
  const [data, setData] = useState<OfficeSecurityIncidentsSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [noteDrafts, setNoteDrafts] = useState<Record<string, string>>({});
  const [assignmentOpenId, setAssignmentOpenId] = useState<string | null>(null);
  const [pushState, setPushState] = useState<"granted" | "not_granted" | "unsupported" | "unknown">("unknown");

  const load = useCallback(async () => {
    try {
      setError("");
      setData(await getOfficeSecurityIncidents());
    } catch (value) {
      setError(value instanceof Error ? value.message : "Gagal memuat kasus keamanan.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    void getOfficePushPermissionState().then(setPushState).catch(() => setPushState("unknown"));
  }, [load]);

  const togglePush = useCallback(async () => {
    try {
      setBusy("push");
      setError("");
      if (pushState === "granted") {
        await disableOfficePushNotifications();
        setPushState("not_granted");
      } else {
        await enableOfficePushNotifications();
        setPushState("granted");
      }
    } catch (value) {
      setError(value instanceof Error ? value.message : "Pengaturan notifikasi push gagal.");
      void getOfficePushPermissionState().then(setPushState).catch(() => setPushState("unknown"));
    } finally {
      setBusy("");
    }
  }, [pushState]);

  const createCase = useCallback(async (alertId: string) => {
    try {
      setBusy(alertId);
      setError("");
      await createOfficeSecurityIncident(alertId);
      await load();
    } catch (value) {
      setError(value instanceof Error ? value.message : "Kasus tidak dapat dibuat.");
    } finally {
      setBusy("");
    }
  }, [load]);

  const saveNote = useCallback(async (incident: OfficeSecurityIncident) => {
    const note = noteDrafts[incident.id]?.trim();
    if (!note) return;
    try {
      setBusy(incident.id);
      setError("");
      await updateOfficeSecurityIncident(incident.id, { note });
      setNoteDrafts((current) => ({ ...current, [incident.id]: "" }));
      await load();
    } catch (value) {
      setError(value instanceof Error ? value.message : "Catatan investigasi gagal disimpan.");
    } finally {
      setBusy("");
    }
  }, [load, noteDrafts]);

  const assignIncident = useCallback(async (incident: OfficeSecurityIncident, userId: string | null) => {
    try {
      setBusy(incident.id);
      setError("");
      await updateOfficeSecurityIncident(incident.id, { assigned_to_user_id: userId });
      setAssignmentOpenId(null);
      await load();
    } catch (value) {
      setError(value instanceof Error ? value.message : "Penugasan gagal diperbarui.");
    } finally {
      setBusy("");
    }
  }, [load]);

  const markNotificationRead = useCallback(async (notificationId: string) => {
    try {
      setBusy(notificationId);
      await markOfficeIncidentNotificationRead(notificationId);
      await load();
    } catch (value) {
      setError(value instanceof Error ? value.message : "Notifikasi gagal diperbarui.");
    } finally {
      setBusy("");
    }
  }, [load]);

  const transition = useCallback(async (incident: OfficeSecurityIncident, status: OfficeSecurityIncident["status"]) => {
    try {
      setBusy(incident.id);
      setError("");
      const resolution_code = status === "resolved" ? "no_action_required" : status === "false_positive" ? "false_positive" : undefined;
      await updateOfficeSecurityIncident(incident.id, { status, ...(resolution_code ? { resolution_code } : {}) });
      await load();
    } catch (value) {
      setError(value instanceof Error ? value.message : "Perubahan status gagal.");
    } finally {
      setBusy("");
    }
  }, [load]);

  if (loading && !data) {
    return <View style={styles.center}><ActivityIndicator size="large" color={theme.colors.primary} /><Text style={styles.muted}>Memuat security incidents...</Text></View>;
  }

  return (
    <ScrollView contentContainerStyle={styles.page} refreshControl={<RefreshControl refreshing={busy === "refresh"} onRefresh={() => { setBusy("refresh"); void load().finally(() => setBusy("")); }} />}>
      <Text style={styles.eyebrow}>NEXORA CONTROL PLANE</Text>
      <Text accessibilityRole="header" style={styles.title}>Security incident triage</Text>
      <Text style={styles.subtitle}>Kasus berasal dari sinyal anomali operator. Pembuatan dan perubahan status dicatat pada audit log. Sinyal bukan bukti kompromi.</Text>
      {pushState !== "unsupported" ? (
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Notifikasi push perangkat</Text>
          <Text style={styles.muted}>{pushState === "granted" ? "Izin Android aktif. Token perangkat telah diregistrasikan ke Identity API." : "Aktifkan notifikasi agar perangkat ini dapat didaftarkan untuk menerima pemberitahuan insiden."}</Text>
          <Action label={busy === "push" ? "Memproses..." : pushState === "granted" ? "Nonaktifkan perangkat ini" : "Aktifkan notifikasi Android"} disabled={!!busy || pushState === "unknown"} onPress={() => void togglePush()} />
          <Text style={styles.muted}>Pengiriman menggunakan outbox Django dan Firebase Cloud Messaging. Pesan dikirim oleh worker terjadwal; status antrean dan hasil per perangkat ditampilkan pada notifikasi. Pastikan scheduler deployment aktif untuk pengiriman otomatis.</Text>
        </View>
      ) : null}
      {error ? <View style={styles.error}><Text style={styles.errorText}>{error}</Text></View> : null}

      {data?.actions.can_read_notifications ? (
        <>
          <Text accessibilityRole="header" style={styles.section}>Notifikasi eskalasi · {data.unread_notification_count} belum dibaca</Text>
          {data.notifications.length ? data.notifications.map((notification) => (
            <View key={notification.id} style={[styles.card, notification.read_at ? styles.readCard : styles.unreadCard]}>
              <Text style={styles.cardTitle}>{notification.title}</Text>
              <Text style={styles.body}>{notification.body}</Text>
              <Text style={styles.muted}>Level {notification.level} · {dateLabel(notification.created_at)}</Text>
              <Text style={styles.muted}>Push: {notification.push_delivery.status.replace(/_/g, " ")} · {notification.push_delivery.devices} perangkat terdaftar</Text>
              {!notification.read_at ? <Action label="Tandai dibaca" disabled={!!busy} onPress={() => void markNotificationRead(notification.id)} /> : <Text style={styles.muted}>Sudah dibaca</Text>}
            </View>
          )) : <Text style={styles.muted}>Belum ada notifikasi eskalasi.</Text>}
        </>
      ) : null}

      <Text accessibilityRole="header" style={styles.section}>Sinyal aktif</Text>
      {data?.signals.length ? data.signals.map((signal) => (
        <View key={signal.id} style={styles.card}>
          <Text style={styles.cardTitle}>{signal.title} · {signal.count}</Text>
          <Text style={styles.body}>{signal.message}</Text>
          {data.actions.can_manage ? (
            <Pressable disabled={!!busy} onPress={() => void createCase(signal.id)} style={styles.button}>
              <Text style={styles.buttonText}>{busy === signal.id ? "Membuat kasus..." : "Buat kasus triage"}</Text>
            </Pressable>
          ) : <Text style={styles.muted}>Memerlukan izin operations.manage untuk membuat kasus.</Text>}
        </View>
      )) : <Text style={styles.muted}>Tidak ada sinyal aktif dari pemantauan anomali.</Text>}

      <Text accessibilityRole="header" style={styles.section}>Kasus tercatat</Text>
      {data?.incidents.length ? data.incidents.map((incident) => (
        <View key={incident.id} style={styles.card}>
          <Text style={styles.cardTitle}>{incident.title}</Text>
          <Text style={styles.meta}>{incident.severity.toUpperCase()} · {incident.status.replace(/_/g, " ").toUpperCase()}</Text>
          <Text style={styles.body}>{incident.summary}</Text>
          <Text style={styles.muted}>Dibuat {dateLabel(incident.created_at)} · Diperbarui {dateLabel(incident.updated_at)}</Text>
          <Text style={styles.muted}>Penanggung jawab: {incident.assigned_to?.email ?? "Belum ditugaskan"}</Text>
          {data.actions.can_manage ? (
            <View style={styles.noteEditor}>
              <Action label={assignmentOpenId === incident.id ? "Tutup daftar operator" : "Ubah penanggung jawab"} disabled={!!busy} onPress={() => setAssignmentOpenId(assignmentOpenId === incident.id ? null : incident.id)} />
              {assignmentOpenId === incident.id ? (
                <View style={styles.actions}>
                  <Action label="Tanpa penanggung jawab" disabled={!!busy || !incident.assigned_to} onPress={() => void assignIncident(incident, null)} />
                  {data.assignable_operators.map((operator) => (
                    <Action key={operator.user_id} label={operator.email + (incident.assigned_to?.user_id === operator.user_id ? " · Aktif" : "")} disabled={!!busy || incident.assigned_to?.user_id === operator.user_id} onPress={() => void assignIncident(incident, operator.user_id)} />
                  ))}
                </View>
              ) : null}
            </View>
          ) : null}
          <Text style={styles.muted}>Eskalasi: level {incident.escalation_level} · Batas respons {incident.acknowledgement_due_at ? dateLabel(incident.acknowledgement_due_at) : "belum ditetapkan"} · Batas penyelesaian {incident.resolution_due_at ? dateLabel(incident.resolution_due_at) : "belum ditetapkan"}</Text>
          {incident.notes ? <Text style={styles.body}>Catatan investigasi:\n{incident.notes}</Text> : null}
          {data.actions.can_manage ? (
            <View style={styles.noteEditor}>
              <TextInput
                value={noteDrafts[incident.id] ?? ""}
                onChangeText={(value) => setNoteDrafts((current) => ({ ...current, [incident.id]: value }))}
                placeholder="Tambahkan catatan investigasi..."
                placeholderTextColor={theme.colors.muted}
                multiline
                maxLength={1000}
                style={styles.noteInput}
              />
              <Action label="Simpan catatan" disabled={!!busy || !(noteDrafts[incident.id] ?? "").trim()} onPress={() => void saveNote(incident)} />
            </View>
          ) : null}
          {data.actions.can_manage && incident.status !== "resolved" && incident.status !== "false_positive" ? (
            <View style={styles.actions}>
              {incident.status === "open" ? <Action label="Akui" disabled={!!busy} onPress={() => void transition(incident, "acknowledged")} /> : null}
              {incident.status !== "investigating" ? <Action label="Investigasi" disabled={!!busy} onPress={() => void transition(incident, "investigating")} /> : null}
              <Action label="Selesai" disabled={!!busy} onPress={() => void transition(incident, "resolved")} />
              <Action label="False positive" disabled={!!busy} onPress={() => void transition(incident, "false_positive")} />
            </View>
          ) : null}
          {incident.resolution_code ? <Text style={styles.muted}>Resolusi: {incident.resolution_code}</Text> : null}
        </View>
      )) : <Text style={styles.muted}>Belum ada kasus triage. Buat kasus dari sinyal aktif di atas.</Text>}

      {data?.limitations.map((item, index) => <Text key={index} style={styles.muted}>• {item}</Text>)}
    </ScrollView>
  );
}

function Action({ label, disabled, onPress }: { label: string; disabled: boolean; onPress: () => void }) {
  return <Pressable disabled={disabled} onPress={onPress} style={[styles.action, disabled && styles.disabled]}><Text style={styles.actionText}>{label}</Text></Pressable>;
}

const styles = StyleSheet.create({
  page: { padding: 20, paddingBottom: 44 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 10 },
  eyebrow: { color: theme.colors.primary, fontSize: 11, fontWeight: "800", letterSpacing: 1.1 },
  title: { color: theme.colors.text, fontSize: 24, fontWeight: "800", marginTop: 5 },
  subtitle: { color: theme.colors.muted, lineHeight: 20, marginTop: 7, marginBottom: 16 },
  section: { color: theme.colors.text, fontSize: 16, fontWeight: "800", marginTop: 15, marginBottom: 9 },
  card: { backgroundColor: theme.colors.surface, borderColor: theme.colors.border, borderWidth: 1, borderRadius: 13, padding: 13, marginBottom: 9, gap: 6 },
  cardTitle: { color: theme.colors.text, fontWeight: "800", fontSize: 13 },
  meta: { color: theme.colors.primary, fontSize: 10, fontWeight: "800" },
  body: { color: theme.colors.muted, fontSize: 11, lineHeight: 17 },
  muted: { color: theme.colors.muted, fontSize: 10, lineHeight: 16 },
  button: { backgroundColor: theme.colors.primary, borderRadius: 9, padding: 10, alignSelf: "flex-start", marginTop: 5 },
  buttonText: { color: "#FFFFFF", fontSize: 11, fontWeight: "800" },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: 7, marginTop: 7 },
  noteEditor: { gap: 7, marginTop: 5 },
  unreadCard: { borderColor: theme.colors.primary },
  readCard: { opacity: 0.75 },
  noteInput: { minHeight: 70, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 9, padding: 10, color: theme.colors.text, textAlignVertical: "top", fontSize: 11 },
  action: { backgroundColor: theme.colors.primarySoft, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8 },
  actionText: { color: theme.colors.primary, fontSize: 10, fontWeight: "800" },
  disabled: { opacity: 0.45 },
  error: { backgroundColor: "#FCEDEE", borderRadius: 10, padding: 12, marginBottom: 12 },
  errorText: { color: theme.colors.danger, fontSize: 11 },
});
