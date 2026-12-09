import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { theme } from "@/constants/theme";
import { getOfficeAudit, type OfficeAuditResult } from "@/lib/api";

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Waktu tidak tersedia" : date.toLocaleString();
}

function eventLabel(value: string) {
  return value.replaceAll("_", " ").toLowerCase().replace(/(^|\\s)\\S/g, (letter) => letter.toUpperCase());
}

export default function AuditScreen() {
  const [data, setData] = useState<OfficeAuditResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [page, setPage] = useState(1);
  const [eventType, setEventType] = useState("");
  const [success, setSuccess] = useState<"" | "true" | "false">("");
  const [actor, setActor] = useState("");
  const [target, setTarget] = useState("");
  const [appliedActor, setAppliedActor] = useState("");
  const [appliedTarget, setAppliedTarget] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setError("");
      const result = await getOfficeAudit({
        page,
        page_size: 20,
        event_type: eventType,
        success,
        actor: appliedActor,
        target: appliedTarget,
      });
      setData(result);
    } catch (value) {
      setError(value instanceof Error ? value.message : "Gagal memuat audit log.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [page, eventType, success, appliedActor, appliedTarget]);

  useEffect(() => { void load(); }, [load]);

  const applySearch = () => {
    setPage(1);
    setAppliedActor(actor.trim());
    setAppliedTarget(target.trim());
  };

  const resetFilters = () => {
    setPage(1);
    setEventType("");
    setSuccess("");
    setActor("");
    setTarget("");
    setAppliedActor("");
    setAppliedTarget("");
  };

  if (loading && !data) {
    return <View style={styles.center}><ActivityIndicator size="large" color={theme.colors.primary} /><Text style={styles.muted}>Memuat audit log...</Text></View>;
  }

  return (
    <ScrollView contentContainerStyle={styles.page} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load(); }} />}>
      <Text style={styles.eyebrow}>GOVERNANCE & COMPLIANCE</Text>
      <Text accessibilityRole="header" style={styles.title}>Audit Explorer</Text>
      <Text style={styles.subtitle}>Telusuri tindakan administratif Control Plane. Metadata dibatasi pada ringkasan yang diizinkan; payload mentah dan kredensial tidak ditampilkan.</Text>

      <View style={styles.filterCard}>
        <Text style={styles.filterTitle}>Jenis peristiwa</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
          <Pressable onPress={() => { setPage(1); setEventType(""); }} style={[styles.chip, !eventType && styles.chipSelected]}><Text style={[styles.chipText, !eventType && styles.chipTextSelected]}>Semua</Text></Pressable>
          {(data?.event_types ?? []).map((item) => (
            <Pressable key={item.value} onPress={() => { setPage(1); setEventType(item.value); }} style={[styles.chip, eventType === item.value && styles.chipSelected]}>
              <Text style={[styles.chipText, eventType === item.value && styles.chipTextSelected]}>{item.label}</Text>
            </Pressable>
          ))}
        </ScrollView>
        <Text style={styles.filterTitle}>Hasil tindakan</Text>
        <View style={styles.row}>
          {([{ value: "", label: "Semua" }, { value: "true", label: "Berhasil" }, { value: "false", label: "Gagal" }] as const).map((item) => (
            <Pressable key={item.value || "all"} onPress={() => { setPage(1); setSuccess(item.value); }} style={[styles.chip, success === item.value && styles.chipSelected]}>
              <Text style={[styles.chipText, success === item.value && styles.chipTextSelected]}>{item.label}</Text>
            </Pressable>
          ))}
        </View>
        <Text style={styles.filterTitle}>Akun pelaku</Text>
        <TextInput value={actor} onChangeText={setActor} autoCapitalize="none" keyboardType="email-address" placeholder="Cari email pelaku" placeholderTextColor={theme.colors.muted} style={styles.input} />
        <Text style={styles.filterTitle}>Akun sasaran</Text>
        <TextInput value={target} onChangeText={setTarget} autoCapitalize="none" keyboardType="email-address" placeholder="Cari email sasaran" placeholderTextColor={theme.colors.muted} style={styles.input} />
        <View style={styles.row}>
          <Pressable onPress={applySearch} style={styles.primaryButton}><Text style={styles.primaryButtonText}>Terapkan filter</Text></Pressable>
          <Pressable onPress={resetFilters} style={styles.secondaryButton}><Text style={styles.secondaryButtonText}>Reset</Text></Pressable>
        </View>
      </View>

      {error ? <View style={styles.errorBox}><Text style={styles.errorText}>{error}</Text><Pressable onPress={() => void load()}><Text style={styles.retry}>Coba lagi</Text></Pressable></View> : null}
      <View style={styles.listHeader}>
        <Text accessibilityRole="header" style={styles.sectionTitle}>Catatan audit</Text>
        <Text style={styles.muted}>{data?.pagination.total ?? 0} peristiwa</Text>
      </View>
      {data?.events.length ? data.events.map((event) => (
        <View key={event.id} style={styles.card}>
          <View style={styles.cardTop}>
            <Text style={styles.eventTitle}>{eventLabel(event.event_type)}</Text>
            <View style={[styles.status, event.success ? styles.statusSuccess : styles.statusFailure]}>
              <Text style={[styles.statusText, { color: event.success ? theme.colors.success : theme.colors.danger }]}>{event.success ? "Berhasil" : "Gagal"}</Text>
            </View>
          </View>
          <Text style={styles.detail}>Pelaku: {event.actor?.email ?? "Sistem / tidak tersedia"}</Text>
          <Text style={styles.detail}>Sasaran: {event.target?.email ?? "Tidak ada sasaran"}</Text>
          <Text style={styles.timestamp}>{formatDate(event.occurred_at)}</Text>
          {Object.keys(event.metadata_summary).length ? (
            <View style={styles.metadata}>
              {Object.entries(event.metadata_summary).map(([key, value]) => (
                <Text key={key} style={styles.metadataText}>{key.replaceAll("_", " ")}: {String(value)}</Text>
              ))}
            </View>
          ) : null}
        </View>
      )) : <View style={styles.empty}><Text style={styles.muted}>Tidak ada peristiwa yang cocok dengan filter.</Text></View>}

      <View style={styles.pagination}>
        <Pressable disabled={!data || page <= 1} onPress={() => setPage((value) => Math.max(1, value - 1))} style={[styles.pageButton, (!data || page <= 1) && styles.disabled]}><Text style={styles.pageButtonText}>Sebelumnya</Text></Pressable>
        <Text style={styles.pageLabel}>{data?.pagination.page ?? page} / {data?.pagination.total_pages ?? 0}</Text>
        <Pressable disabled={!data || page >= data.pagination.total_pages} onPress={() => setPage((value) => value + 1)} style={[styles.pageButton, (!data || page >= data.pagination.total_pages) && styles.disabled]}><Text style={styles.pageButtonText}>Berikutnya</Text></Pressable>
      </View>
      <Text style={styles.footnote}>Audit log bersifat baca-saja. Data historis tidak dapat diubah dari aplikasi ini. Filter waktu lanjutan tersedia melalui API; UI saat ini menyediakan filter jenis peristiwa, status, pelaku, dan sasaran.</Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: { padding: 20, paddingBottom: 40 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 10 },
  eyebrow: { color: theme.colors.primary, fontSize: 11, fontWeight: "800", letterSpacing: 1.2 },
  title: { color: theme.colors.text, fontSize: 26, fontWeight: "800", marginTop: 5 },
  subtitle: { color: theme.colors.muted, lineHeight: 20, marginTop: 7, marginBottom: 18 },
  filterCard: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 14, padding: 14, marginBottom: 18, gap: 8 },
  filterTitle: { color: theme.colors.text, fontSize: 12, fontWeight: "700", marginTop: 5 },
  chips: { flexDirection: "row", gap: 7, paddingVertical: 3 },
  row: { flexDirection: "row", alignItems: "center", gap: 8, flexWrap: "wrap" },
  chip: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: 18, paddingHorizontal: 11, paddingVertical: 7 },
  chipSelected: { backgroundColor: theme.colors.primarySoft, borderColor: theme.colors.primary },
  chipText: { color: theme.colors.muted, fontSize: 11, fontWeight: "600" },
  chipTextSelected: { color: theme.colors.primary },
  input: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 9, color: theme.colors.text, fontSize: 12 },
  primaryButton: { backgroundColor: theme.colors.primary, borderRadius: 9, paddingHorizontal: 13, paddingVertical: 10 },
  primaryButtonText: { color: "#FFFFFF", fontSize: 11, fontWeight: "700" },
  secondaryButton: { backgroundColor: theme.colors.primarySoft, borderRadius: 9, paddingHorizontal: 13, paddingVertical: 10 },
  secondaryButtonText: { color: theme.colors.primary, fontSize: 11, fontWeight: "700" },
  listHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "baseline", marginBottom: 10 },
  sectionTitle: { color: theme.colors.text, fontSize: 17, fontWeight: "800" },
  card: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 14, padding: 14, marginBottom: 9 },
  cardTop: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 10 },
  eventTitle: { color: theme.colors.text, fontSize: 13, fontWeight: "800", flex: 1 },
  status: { borderRadius: 20, paddingHorizontal: 9, paddingVertical: 5 },
  statusSuccess: { backgroundColor: "#E8F5EF" },
  statusFailure: { backgroundColor: "#FCEDEE" },
  statusText: { fontSize: 10, fontWeight: "700" },
  detail: { color: theme.colors.text, fontSize: 11, marginTop: 8 },
  timestamp: { color: theme.colors.muted, fontSize: 10, marginTop: 7 },
  metadata: { borderTopWidth: 1, borderTopColor: theme.colors.border, marginTop: 10, paddingTop: 8, gap: 4 },
  metadataText: { color: theme.colors.muted, fontSize: 10 },
  pagination: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: 10 },
  pageButton: { backgroundColor: theme.colors.primarySoft, borderRadius: 9, paddingHorizontal: 12, paddingVertical: 9 },
  pageButtonText: { color: theme.colors.primary, fontSize: 11, fontWeight: "700" },
  pageLabel: { color: theme.colors.text, fontSize: 11, fontWeight: "700" },
  disabled: { opacity: 0.35 },
  empty: { borderWidth: 1, borderStyle: "dashed", borderColor: theme.colors.border, borderRadius: 13, padding: 18, marginBottom: 16 },
  muted: { color: theme.colors.muted, fontSize: 11 },
  errorBox: { backgroundColor: "#FCEDEE", borderRadius: 12, padding: 13, marginBottom: 14 },
  errorText: { color: theme.colors.danger, fontSize: 12 },
  retry: { color: theme.colors.primary, fontWeight: "700", marginTop: 7 },
  footnote: { color: theme.colors.muted, fontSize: 11, lineHeight: 17, marginTop: 15 },
});
