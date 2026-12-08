import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Alert, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { theme } from "@/constants/theme";
import { getOfficePrincipals, updateOfficePrincipal, type OfficePrincipal, type OfficeRole } from "@/lib/api";
import { useAuth } from "@/lib/auth/AuthProvider";

export default function OperatorsScreen() {
  const { user } = useAuth();
  const [principals, setPrincipals] = useState<OfficePrincipal[]>([]);
  const [roles, setRoles] = useState<OfficeRole[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [busyId, setBusyId] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setError("");
      const result = await getOfficePrincipals();
      setPrincipals(result.principals);
      setRoles(result.roles);
    } catch (value) {
      setError(value instanceof Error ? value.message : "Gagal memuat daftar operator.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const save = async (principal: OfficePrincipal, patch: { role?: string; enabled?: boolean }) => {
    try {
      setBusyId(principal.user_id);
      setError("");
      const updated = await updateOfficePrincipal({ user_id: principal.user_id, ...patch });
      setPrincipals((current) => current.map((item) => item.user_id === updated.user_id ? updated : item));
    } catch (value) {
      setError(value instanceof Error ? value.message : "Perubahan operator gagal disimpan.");
    } finally {
      setBusyId("");
    }
  };

  const chooseRole = (principal: OfficePrincipal) => {
    Alert.alert("Ubah peran operator", principal.email, [
      { text: "Batal", style: "cancel" },
      ...roles.filter((role) => role.value !== principal.role).map((role) => ({
        text: role.label,
        onPress: () => void save(principal, { role: role.value }),
      })),
    ]);
  };

  const confirmStatus = (principal: OfficePrincipal) => {
    const nextEnabled = !principal.enabled;
    Alert.alert(nextEnabled ? "Aktifkan operator?" : "Nonaktifkan operator?", principal.email, [
      { text: "Batal", style: "cancel" },
      { text: nextEnabled ? "Aktifkan" : "Nonaktifkan", style: nextEnabled ? "default" : "destructive", onPress: () => void save(principal, { enabled: nextEnabled }) },
    ]);
  };

  if (loading) {
    return <View style={styles.center}><ActivityIndicator size="large" color={theme.colors.primary} /><Text style={styles.muted}>Memuat operator...</Text></View>;
  }

  return (
    <ScrollView contentContainerStyle={styles.page} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load(); }} />}>
      <Text style={styles.eyebrow}>ACCESS CONTROL</Text>
      <Text style={styles.title}>Operator management</Text>
      <Text style={styles.subtitle}>Kelola peran dan status akses akun internal Nexora Office. Perubahan dicatat pada audit log.</Text>
      {error ? <View style={styles.errorBox}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void load()}><Text style={styles.retry}>Coba lagi</Text></Pressable></View> : null}
      <View style={styles.summary}>
        <View><Text style={styles.summaryValue}>{principals.length}</Text><Text style={styles.summaryLabel}>Operator terdaftar</Text></View>
        <View><Text style={styles.summaryValue}>{principals.filter((item) => item.enabled).length}</Text><Text style={styles.summaryLabel}>Akses aktif</Text></View>
      </View>
      {principals.map((principal) => {
        const isSelf = principal.email === user?.email;
        const busy = busyId === principal.user_id;
        const roleLabel = roles.find((role) => role.value === principal.role)?.label ?? principal.role;
        return (
          <View key={principal.user_id} style={styles.card}>
            <View style={styles.cardTop}>
              <View style={styles.avatar}><Text style={styles.avatarText}>{principal.email.slice(0, 1).toUpperCase()}</Text></View>
              <View style={styles.identity}>
                <Text style={styles.email}>{principal.email}</Text>
                <Text style={styles.meta}>{isSelf ? "Akun Anda" : "Operator Nexora"}</Text>
              </View>
              <View style={[styles.status, principal.enabled ? styles.statusActive : styles.statusDisabled]}>
                <Text style={[styles.statusText, { color: principal.enabled ? theme.colors.success : theme.colors.danger }]}>{principal.enabled ? "Aktif" : "Nonaktif"}</Text>
              </View>
            </View>
            <View style={styles.roleRow}>
              <View><Text style={styles.fieldLabel}>Peran</Text><Text style={styles.roleValue}>{roleLabel}</Text></View>
              <View style={styles.actions}>
                <Pressable disabled={busy} onPress={() => chooseRole(principal)} style={({ pressed }) => [styles.actionButton, pressed && styles.pressed, busy && styles.dimmed]}>
                  <Text style={styles.actionText}>Ubah peran</Text>
                </Pressable>
                <Pressable disabled={busy} onPress={() => confirmStatus(principal)} style={({ pressed }) => [styles.actionButton, principal.enabled && styles.dangerButton, pressed && styles.pressed, busy && styles.dimmed]}>
                  <Text style={[styles.actionText, principal.enabled && styles.dangerText]}>{principal.enabled ? "Nonaktifkan" : "Aktifkan"}</Text>
                </Pressable>
              </View>
            </View>
            {busy ? <ActivityIndicator size="small" color={theme.colors.primary} /> : null}
            <Text style={styles.lastSeen}>{principal.last_authenticated_at ? `Login terakhir: ${new Date(principal.last_authenticated_at).toLocaleString()}` : "Belum ada riwayat login"}</Text>
          </View>
        );
      })}
      <Text style={styles.footnote}>Pembuatan akun dan undangan operator belum tersedia pada tahap ini. Akun harus sudah terdaftar sebagai identitas Nexora sebelum dapat diberi akses Office.</Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: { padding: 20, paddingBottom: 36 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 10 },
  eyebrow: { color: theme.colors.primary, fontSize: 11, fontWeight: "800", letterSpacing: 1.3 },
  title: { color: theme.colors.text, fontSize: 25, fontWeight: "800", marginTop: 5 },
  subtitle: { color: theme.colors.muted, lineHeight: 20, marginTop: 7, marginBottom: 18 },
  summary: { flexDirection: "row", gap: 12, marginBottom: 16 },
  summaryValue: { color: theme.colors.text, fontSize: 22, fontWeight: "800" },
  summaryLabel: { color: theme.colors.muted, fontSize: 11, marginTop: 2 },
  card: { backgroundColor: theme.colors.surface, borderColor: theme.colors.border, borderWidth: 1, borderRadius: 15, padding: 15, marginBottom: 11, gap: 12 },
  cardTop: { flexDirection: "row", alignItems: "center", gap: 10 },
  avatar: { width: 40, height: 40, borderRadius: 13, backgroundColor: theme.colors.primarySoft, alignItems: "center", justifyContent: "center" },
  avatarText: { color: theme.colors.primary, fontWeight: "800", fontSize: 16 },
  identity: { flex: 1 },
  email: { color: theme.colors.text, fontWeight: "700", fontSize: 13 },
  meta: { color: theme.colors.muted, fontSize: 11, marginTop: 3 },
  status: { borderRadius: 20, paddingHorizontal: 9, paddingVertical: 5 },
  statusActive: { backgroundColor: "#E8F5EF" },
  statusDisabled: { backgroundColor: "#FCEDEE" },
  statusText: { fontSize: 11, fontWeight: "700" },
  roleRow: { borderTopWidth: 1, borderTopColor: theme.colors.border, paddingTop: 12, flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  fieldLabel: { color: theme.colors.muted, fontSize: 10 },
  roleValue: { color: theme.colors.text, fontWeight: "700", marginTop: 3, fontSize: 13 },
  actions: { flexDirection: "row", gap: 7 },
  actionButton: { borderRadius: 9, paddingHorizontal: 10, paddingVertical: 8, backgroundColor: theme.colors.primarySoft },
  actionText: { color: theme.colors.primary, fontSize: 11, fontWeight: "700" },
  dangerButton: { backgroundColor: "#FCEDEE" },
  dangerText: { color: theme.colors.danger },
  pressed: { opacity: 0.7 },
  dimmed: { opacity: 0.45 },
  lastSeen: { color: theme.colors.muted, fontSize: 10 },
  errorBox: { backgroundColor: "#FCEDEE", borderRadius: 12, padding: 13, marginBottom: 12 },
  errorText: { color: theme.colors.danger, lineHeight: 19 },
  retry: { color: theme.colors.primary, fontWeight: "700", marginTop: 7 },
  footnote: { color: theme.colors.muted, fontSize: 11, lineHeight: 17, marginTop: 7 },
  muted: { color: theme.colors.muted, fontSize: 12 },
});
