import { useCallback, useEffect, useState } from 'react';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { ActivityIndicator, Alert, AppState, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { colors } from '@/constants/theme';
import { healthApi, type Medication, type MedicationDoseLog } from '@/lib/health-api';
import { areMedicationRemindersEnabled, disableMedicationReminders, enableMedicationReminders, syncMedicationReminders } from '@/services/medication-reminders';

const frequencies: { value: Medication['frequency']; label: string }[] = [
  { value: 'daily', label: '1× sehari' },
  { value: 'twice_daily', label: '2× sehari' },
  { value: 'three_times_daily', label: '3× sehari' },
  { value: 'weekly', label: 'Mingguan' },
  { value: 'as_needed', label: 'Bila perlu' },
  { value: 'custom', label: 'Khusus' },
];

const weekdays = [{ value: 1, label: 'Sen' }, { value: 2, label: 'Sel' }, { value: 3, label: 'Rab' }, { value: 4, label: 'Kam' }, { value: 5, label: 'Jum' }, { value: 6, label: 'Sab' }, { value: 7, label: 'Min' }];

const routes: { value: Medication['route']; label: string }[] = [
  { value: 'oral', label: 'Oral' },
  { value: 'topical', label: 'Topikal' },
  { value: 'inhaled', label: 'Inhalasi' },
  { value: 'injection', label: 'Injeksi' },
  { value: 'other', label: 'Lainnya' },
];

function localDate() {
  const date = new Date();
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function dateLabel(value: string) {
  return new Date(value).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' });
}

export default function MedicationManagementScreen() {
  const { profileId } = useLocalSearchParams<{ profileId: string }>();
  const router = useRouter();
  const [items, setItems] = useState<Medication[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState('');
  const [ingredient, setIngredient] = useState('');
  const [dosage, setDosage] = useState('');
  const [frequency, setFrequency] = useState<Medication['frequency']>('daily');
  const [route, setRoute] = useState<Medication['route']>('oral');
  const [times, setTimes] = useState('08:00');
  const [daysOfWeek, setDaysOfWeek] = useState<number[]>([1, 3, 5]);
  const [startDate, setStartDate] = useState(localDate());
  const [instructions, setInstructions] = useState('');
  const [historyId, setHistoryId] = useState<string | null>(null);
  const [history, setHistory] = useState<MedicationDoseLog[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [reminderEnabled, setReminderEnabled] = useState(false);
  const [reminderBusy, setReminderBusy] = useState(false);
  const [reminderSummary, setReminderSummary] = useState('Pengingat lokal belum diaktifkan.');

  const load = useCallback(async () => {
    if (!profileId) return;
    setLoading(true);
    try {
      const medications = await healthApi.listMedications(profileId);
      setItems(medications);
      const enabled = await areMedicationRemindersEnabled();
      setReminderEnabled(enabled);
      if (enabled) {
        try {
          const result = await syncMedicationReminders(medications, profileId);
          setReminderEnabled(result.enabled);
          setReminderSummary(
            !result.enabled
              ? 'Izin notifikasi tidak aktif. Periksa pengaturan notifikasi perangkat.'
              : result.scheduled > 0
                ? `${result.scheduled} pengingat dijadwalkan untuk 14 hari ke depan.${result.truncated ? ' Sebagian jadwal menunggu sinkronisasi berikutnya.' : ''}`
                : 'Belum ada jadwal aktif yang dapat diingatkan.',
          );
        } catch {
          setReminderSummary('Sinkronisasi pengingat gagal. Coba muat ulang daftar obat.');
        }
      } else {
        setReminderSummary('Pengingat lokal belum diaktifkan.');
      }
    } catch (cause) {
      Alert.alert('Tidak dapat memuat obat', cause instanceof Error ? cause.message : 'Terjadi kesalahan.');
    } finally {
      setLoading(false);
    }
  }, [profileId]);

  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    const subscription = AppState.addEventListener('change', state => {
      if (state === 'active') void load();
    });
    return () => subscription.remove();
  }, [load]);

  const create = async () => {
    if (!profileId || !name.trim() || !dosage.trim() || !/^\d{4}-\d{2}-\d{2}$/.test(startDate)) {
      Alert.alert('Data belum lengkap', 'Isi nama, dosis, dan tanggal mulai dengan format YYYY-MM-DD.');
      return;
    }
    const scheduleTimes = times.split(',').map(value => value.trim()).filter(Boolean);
    const expectedTimes: Partial<Record<Medication['frequency'], number>> = { daily: 1, twice_daily: 2, three_times_daily: 3 };
    const expectedCount = expectedTimes[frequency];
    if (expectedCount !== undefined && scheduleTimes.length !== expectedCount) {
      Alert.alert('Jumlah waktu tidak sesuai', `Frekuensi yang dipilih memerlukan tepat ${expectedCount} waktu, pisahkan dengan koma.`);
      return;
    }
    if (frequency === 'weekly' && daysOfWeek.length === 0) {
      Alert.alert('Hari belum dipilih', 'Pilih minimal satu hari untuk jadwal mingguan.');
      return;
    }
    if (frequency === 'weekly' && scheduleTimes.length === 0) {
      Alert.alert('Waktu belum diisi', 'Masukkan minimal satu waktu untuk jadwal mingguan.');
      return;
    }
    if (frequency === 'custom' && scheduleTimes.length === 0) {
      Alert.alert('Jadwal diperlukan', 'Tambahkan minimal satu waktu untuk jadwal khusus.');
      return;
    }
    setSaving(true);
    try {
      await healthApi.createMedication(profileId, {
        name: name.trim(),
        active_ingredient: ingredient.trim(),
        dosage: dosage.trim(),
        route,
        frequency,
        schedule_times: scheduleTimes,
        days_of_week: frequency === 'weekly' ? daysOfWeek : [],
        start_date: startDate,
        instructions: instructions.trim(),
        source_type: 'self_reported',
      });
      setName('');
      setIngredient('');
      setDosage('');
      setInstructions('');
      setTimes('08:00');
      await load();
    } catch (cause) {
      Alert.alert('Tidak dapat menyimpan obat', cause instanceof Error ? cause.message : 'Periksa kembali data obat.');
    } finally {
      setSaving(false);
    }
  };

  const toggleReminders = async () => {
    if (reminderBusy) return;
    setReminderBusy(true);
    try {
      if (reminderEnabled) {
        await disableMedicationReminders();
        setReminderEnabled(false);
        setReminderSummary('Semua pengingat obat lokal telah dimatikan.');
      } else {
        const result = await enableMedicationReminders(items, profileId);
        if (!result.enabled) {
          setReminderSummary('Izin notifikasi belum diberikan. Aktifkan izin melalui pengaturan perangkat.');
          Alert.alert('Izin notifikasi diperlukan', 'Nexora Health tidak dapat menjadwalkan pengingat tanpa izin notifikasi.');
          return;
        }
        setReminderEnabled(true);
        setReminderSummary(
          result.scheduled > 0
            ? `${result.scheduled} pengingat dijadwalkan untuk 14 hari ke depan.${result.truncated ? ' Sebagian jadwal menunggu sinkronisasi berikutnya.' : ''}`
            : 'Belum ada jadwal waktu pada obat aktif yang dapat diingatkan.',
        );
      }
    } catch (cause) {
      Alert.alert('Pengaturan pengingat gagal', cause instanceof Error ? cause.message : 'Terjadi kesalahan.');
    } finally {
      setReminderBusy(false);
    }
  };

  const logDose = async (medication: Medication, status: 'taken' | 'skipped') => {
    if (!profileId) return;
    const now = new Date();
    try {
      await healthApi.createMedicationDose(profileId, medication.id, {
        scheduled_for: now.toISOString(),
        status,
        ...(status === 'taken' ? { taken_at: now.toISOString() } : {}),
      });
      Alert.alert('Catatan dosis tersimpan', status === 'taken' ? 'Konsumsi dicatat.' : 'Dosis dicatat sebagai dilewati.');
      if (historyId === medication.id) await loadHistory(medication.id);
    } catch (cause) {
      Alert.alert('Tidak dapat mencatat dosis', cause instanceof Error ? cause.message : 'Terjadi kesalahan.');
    }
  };

  const loadHistory = async (medicationId: string) => {
    if (!profileId) return;
    setHistoryId(medicationId);
    setHistoryLoading(true);
    try {
      setHistory(await healthApi.listMedicationDoses(profileId, medicationId));
    } catch (cause) {
      Alert.alert('Riwayat dosis gagal dimuat', cause instanceof Error ? cause.message : 'Terjadi kesalahan.');
    } finally {
      setHistoryLoading(false);
    }
  };

  const toggleStatus = async (medication: Medication) => {
    if (!profileId) return;
    const next = medication.status === 'active' ? 'paused' : 'active';
    try {
      await healthApi.updateMedication(profileId, medication.id, { status: next });
      await load();
    } catch (cause) {
      Alert.alert('Status obat tidak berubah', cause instanceof Error ? cause.message : 'Terjadi kesalahan.');
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
      <View style={styles.header}>
        <Pressable onPress={() => router.push({ pathname: '/vitals/[profileId]', params: { profileId: profileId ?? '' } })} style={styles.back}>
          <Ionicons name="arrow-back" size={18} color={colors.primary} />
        </Pressable>
        <View style={{ flex: 1 }}>
          <Text style={styles.title}>Obat & jadwal</Text>
          <Text style={styles.subtitle}>Kelola daftar obat dan catat dosis yang diminum atau dilewati.</Text>
        </View>
      </View>

      <View style={styles.notice}>
        <Ionicons name="information-circle-outline" size={18} color={colors.primary} />
        <Text style={styles.noticeText}>{reminderSummary} Pengingat berjalan di perangkat ini, menggunakan waktu lokal, dan bukan pengganti instruksi tenaga medis atau label obat.</Text>
      </View>
      <Pressable onPress={() => void toggleReminders()} disabled={reminderBusy} style={[styles.reminderButton, reminderBusy && styles.disabled]}>
        {reminderBusy ? <ActivityIndicator color={colors.primary} /> : <Ionicons name={reminderEnabled ? 'notifications-off-outline' : 'notifications-outline'} size={17} color={colors.primary} />}
        <Text style={styles.reminderButtonText}>{reminderEnabled ? 'Matikan pengingat obat' : 'Aktifkan pengingat obat'}</Text>
      </Pressable>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>Tambah obat</Text>
        <Text style={styles.label}>Nama obat *</Text>
        <TextInput value={name} onChangeText={setName} placeholder="Contoh: Vitamin D" style={styles.input} placeholderTextColor={colors.textMuted} />
        <Text style={styles.label}>Zat aktif (opsional)</Text>
        <TextInput value={ingredient} onChangeText={setIngredient} placeholder="Nama kandungan" style={styles.input} placeholderTextColor={colors.textMuted} />
        <Text style={styles.label}>Dosis *</Text>
        <TextInput value={dosage} onChangeText={setDosage} placeholder="Contoh: 500 mg" style={styles.input} placeholderTextColor={colors.textMuted} />
        <Text style={styles.label}>Cara penggunaan</Text>
        <View style={styles.chips}>
          {routes.map(item => <Pressable key={item.value} onPress={() => setRoute(item.value)} style={[styles.chip, route === item.value && styles.chipActive]}><Text style={[styles.chipText, route === item.value && styles.chipTextActive]}>{item.label}</Text></Pressable>)}
        </View>
        <Text style={styles.label}>Frekuensi</Text>
        <View style={styles.chips}>
          {frequencies.map(item => <Pressable key={item.value} onPress={() => setFrequency(item.value)} style={[styles.chip, frequency === item.value && styles.chipActive]}><Text style={[styles.chipText, frequency === item.value && styles.chipTextActive]}>{item.label}</Text></Pressable>)}
        </View>
        {frequency === 'weekly' && <>
          <Text style={styles.label}>Hari pengulangan</Text>
          <View style={styles.chips}>
            {weekdays.map(day => {
              const selected = daysOfWeek.includes(day.value);
              return <Pressable key={day.value} onPress={() => setDaysOfWeek(current => selected ? current.filter(value => value !== day.value) : [...current, day.value].sort())} style={[styles.chip, selected && styles.chipActive]}>
                <Text style={[styles.chipText, selected && styles.chipTextActive]}>{day.label}</Text>
              </Pressable>;
            })}
          </View>
          <Text style={styles.smallText}>Hari menggunakan standar Senin sampai Minggu.</Text>
        </>}
        <Text style={styles.label}>Waktu (format HH:MM, pisahkan koma)</Text>
        <TextInput value={times} onChangeText={setTimes} placeholder="08:00, 20:00" style={styles.input} placeholderTextColor={colors.textMuted} />
        {frequency !== 'as_needed' && <View style={styles.previewBox}>
          <Text style={styles.previewTitle}>Pratinjau jadwal berikutnya</Text>
          {(() => {
            const previewTimes = times.split(',').map(value => value.trim()).filter(value => /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value));
            const preview: string[] = [];
            const now = new Date();
            for (let offset = 0; offset < 14 && preview.length < 3; offset += 1) {
              const day = new Date(now.getFullYear(), now.getMonth(), now.getDate() + offset);
              const isoDay = day.getDay() === 0 ? 7 : day.getDay();
              if (frequency === 'weekly' && !daysOfWeek.includes(isoDay)) continue;
              for (const time of previewTimes) {
                const [hour, minute] = time.split(':').map(Number);
                const occurrence = new Date(day.getFullYear(), day.getMonth(), day.getDate(), hour, minute);
                if (occurrence <= now) continue;
                preview.push(occurrence.toLocaleString('id-ID', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }));
                if (preview.length === 3) break;
              }
            }
            return preview.length ? preview.map((value, index) => <Text key={index} style={styles.previewItem}>{value}</Text>) : <Text style={styles.smallText}>Lengkapi waktu dan hari untuk melihat jadwal.</Text>;
          })()}
          <Text style={styles.previewHint}>Waktu mengikuti zona waktu perangkat. Pratinjau bukan instruksi dosis.</Text>
        </View>}
        <Text style={styles.label}>Tanggal mulai (YYYY-MM-DD)</Text>
        <TextInput value={startDate} onChangeText={setStartDate} style={styles.input} placeholder="2026-11-30" placeholderTextColor={colors.textMuted} />
        <Text style={styles.label}>Instruksi tambahan</Text>
        <TextInput value={instructions} onChangeText={setInstructions} style={[styles.input, styles.multiline]} multiline placeholder="Contoh: setelah makan" placeholderTextColor={colors.textMuted} />
        <Pressable onPress={() => void create()} disabled={saving} style={[styles.primaryButton, saving && styles.disabled]}>
          {saving ? <ActivityIndicator color="#FFFFFF" /> : <Text style={styles.primaryButtonText}>Simpan obat</Text>}
        </Pressable>
      </View>

      <View style={styles.listHeader}>
        <View><Text style={styles.cardTitle}>Daftar obat</Text><Text style={styles.smallText}>Informasi yang dicatat pada profil ini</Text></View>
        <Pressable onPress={() => void load()}><Ionicons name="refresh" size={20} color={colors.primary} /></Pressable>
      </View>
      {loading ? <ActivityIndicator color={colors.primary} style={{ marginTop: 20 }} /> :
        items.length === 0 ? <View style={styles.empty}><Ionicons name="medkit-outline" size={26} color={colors.textMuted} /><Text style={styles.smallText}>Belum ada obat yang dicatat.</Text></View> :
        items.map(item => (
          <View key={item.id} style={styles.medicationCard}>
            <View style={styles.medicationTop}>
              <View style={styles.medicationIcon}><Ionicons name="medkit" size={19} color={colors.primary} /></View>
              <View style={{ flex: 1 }}>
                <Text style={styles.medicationName}>{item.name}</Text>
                <Text style={styles.medicationDosage}>{item.dosage} · {item.route}</Text>
              </View>
              <Text style={[styles.status, item.status === 'active' ? styles.statusActive : styles.statusMuted]}>{item.status}</Text>
            </View>
            <Text style={styles.medicationSchedule}>{frequencies.find(value => value.value === item.frequency)?.label ?? item.frequency}{item.scheduleTimes.length ? ` · ${item.scheduleTimes.join(', ')}` : ''}{item.frequency === 'weekly' && item.daysOfWeek.length ? ` · ${item.daysOfWeek.map(day => weekdays.find(value => value.value === day)?.label ?? day).join(', ')}` : ''}</Text>
            {item.instructions ? <Text style={styles.smallText}>{item.instructions}</Text> : null}
            {item.status === 'active' && <View style={styles.actions}>
              <Pressable onPress={() => void logDose(item, 'taken')} style={styles.actionPrimary}><Ionicons name="checkmark" size={15} color="#FFFFFF" /><Text style={styles.actionPrimaryText}>Diminum sekarang</Text></Pressable>
              <Pressable onPress={() => void logDose(item, 'skipped')} style={styles.actionSecondary}><Text style={styles.actionSecondaryText}>Lewati</Text></Pressable>
            </View>}
            <View style={styles.cardFooter}>
              <Pressable onPress={() => void loadHistory(item.id)}><Text style={styles.linkText}>Riwayat dosis</Text></Pressable>
              <Pressable onPress={() => void toggleStatus(item)}><Text style={styles.linkText}>{item.status === 'active' ? 'Jeda obat' : 'Aktifkan kembali'}</Text></Pressable>
            </View>
            {historyId === item.id && <View style={styles.history}>
              <Text style={styles.historyTitle}>Riwayat dosis</Text>
              {historyLoading ? <ActivityIndicator color={colors.primary} /> : history.length === 0 ? <Text style={styles.smallText}>Belum ada catatan dosis.</Text> :
                history.map(dose => <View key={dose.id} style={styles.historyRow}><Text style={styles.smallText}>{dateLabel(dose.scheduledFor)}</Text><Text style={styles.historyStatus}>{dose.status === 'taken' ? 'Diminum' : 'Dilewati'}</Text></View>)}
            </View>}
          </View>
        ))
      }
      <Text style={styles.disclaimer}>Pencatatan obat bukan instruksi terapi. Jangan memulai, menghentikan, atau mengubah dosis tanpa arahan tenaga medis.</Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 17, paddingBottom: 42 },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 16 },
  back: { width: 40, height: 40, borderRadius: 13, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
  title: { color: colors.text, fontSize: 23, fontWeight: '800' },
  subtitle: { color: colors.textMuted, fontSize: 12, lineHeight: 17, marginTop: 4 },
  notice: { flexDirection: 'row', gap: 9, backgroundColor: colors.primarySoft, borderRadius: 14, padding: 12, marginBottom: 18 },
  noticeText: { color: colors.text, fontSize: 11, lineHeight: 17, flex: 1 },
  reminderButton: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, borderWidth: 1, borderColor: colors.primary, borderRadius: 12, paddingVertical: 12, marginBottom: 18 },
  reminderButtonText: { color: colors.primary, fontSize: 12, fontWeight: '800' },
  card: { backgroundColor: colors.surface, borderRadius: 19, borderWidth: 1, borderColor: colors.border, padding: 15, marginBottom: 23 },
  cardTitle: { color: colors.text, fontSize: 17, fontWeight: '800' },
  label: { color: colors.text, fontSize: 11, fontWeight: '700', marginTop: 14, marginBottom: 7 },
  previewBox: { backgroundColor: colors.primarySoft, borderRadius: 12, padding: 11, marginTop: 10 },
  previewTitle: { color: colors.text, fontSize: 11, fontWeight: '800', marginBottom: 5 },
  previewItem: { color: colors.text, fontSize: 11, marginTop: 4 },
  previewHint: { color: colors.textMuted, fontSize: 9, lineHeight: 14, marginTop: 7 },
  input: { borderWidth: 1, borderColor: colors.border, backgroundColor: '#FAFCFB', borderRadius: 11, paddingHorizontal: 12, paddingVertical: 11, color: colors.text, fontSize: 13 },
  multiline: { minHeight: 65, textAlignVertical: 'top' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 7 },
  chip: { borderWidth: 1, borderColor: colors.border, borderRadius: 20, paddingHorizontal: 10, paddingVertical: 8 },
  chipActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  chipText: { color: colors.textMuted, fontSize: 10, fontWeight: '700' },
  chipTextActive: { color: '#FFFFFF' },
  primaryButton: { backgroundColor: colors.primary, borderRadius: 12, paddingVertical: 13, alignItems: 'center', marginTop: 17 },
  primaryButtonText: { color: '#FFFFFF', fontWeight: '800', fontSize: 12 },
  disabled: { opacity: 0.6 },
  listHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  smallText: { color: colors.textMuted, fontSize: 11, lineHeight: 16, marginTop: 4 },
  empty: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: 15, padding: 20, alignItems: 'center', gap: 7 },
  medicationCard: { backgroundColor: colors.surface, borderRadius: 17, borderWidth: 1, borderColor: colors.border, padding: 14, marginBottom: 10 },
  medicationTop: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  medicationIcon: { width: 38, height: 38, borderRadius: 12, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
  medicationName: { color: colors.text, fontSize: 14, fontWeight: '800' },
  medicationDosage: { color: colors.textMuted, fontSize: 11, marginTop: 3 },
  status: { fontSize: 9, fontWeight: '800', textTransform: 'uppercase' },
  statusActive: { color: colors.primary },
  statusMuted: { color: colors.textMuted },
  medicationSchedule: { color: colors.text, fontSize: 11, fontWeight: '700', marginTop: 12 },
  actions: { flexDirection: 'row', gap: 8, marginTop: 13 },
  actionPrimary: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: colors.primary, borderRadius: 10, paddingHorizontal: 10, paddingVertical: 9 },
  actionPrimaryText: { color: '#FFFFFF', fontSize: 10, fontWeight: '800' },
  actionSecondary: { borderWidth: 1, borderColor: colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9 },
  actionSecondaryText: { color: colors.textMuted, fontSize: 10, fontWeight: '700' },
  cardFooter: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 13, paddingTop: 11, borderTopWidth: 1, borderTopColor: colors.border },
  linkText: { color: colors.primary, fontSize: 10, fontWeight: '800' },
  history: { marginTop: 12, paddingTop: 10, borderTopWidth: 1, borderTopColor: colors.border, gap: 7 },
  historyTitle: { color: colors.text, fontSize: 11, fontWeight: '800' },
  historyRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  historyStatus: { color: colors.primary, fontSize: 10, fontWeight: '700' },
  disclaimer: { color: colors.textMuted, fontSize: 10, lineHeight: 16, marginTop: 18 },
});
