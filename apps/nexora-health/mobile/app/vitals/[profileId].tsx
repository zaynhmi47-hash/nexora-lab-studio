import { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { colors } from '@/constants/theme';
import { healthApi, type VitalMetric, type VitalMeasurement } from '@/lib/health-api';

const metrics: { key: VitalMetric; label: string; unit: string; icon: keyof typeof Ionicons.glyphMap }[] = [
  { key: 'blood_pressure', label: 'Tekanan darah', unit: 'mmHg', icon: 'heart-outline' },
  { key: 'heart_rate', label: 'Detak jantung', unit: 'bpm', icon: 'pulse-outline' },
  { key: 'body_temperature', label: 'Suhu tubuh', unit: '°C', icon: 'thermometer-outline' },
  { key: 'body_weight', label: 'Berat badan', unit: 'kg', icon: 'scale-outline' },
  { key: 'height', label: 'Tinggi badan', unit: 'cm', icon: 'resize-outline' },
  { key: 'blood_glucose', label: 'Gula darah', unit: 'mg/dL', icon: 'water-outline' },
  { key: 'oxygen_saturation', label: 'Saturasi oksigen', unit: '%', icon: 'fitness-outline' },
];

export default function VitalMonitoringScreen() {
  const { profileId } = useLocalSearchParams<{ profileId: string }>();
  const router = useRouter();
  const [selected, setSelected] = useState<VitalMetric>('blood_pressure');
  const [value, setValue] = useState('');
  const [secondary, setSecondary] = useState('');
  const [notes, setNotes] = useState('');
  const [items, setItems] = useState<VitalMeasurement[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const metric = useMemo(() => metrics.find(item => item.key === selected) ?? metrics[0], [selected]);

  const load = useCallback(async () => {
    if (!profileId) return;
    setError(null);
    try {
      setItems(await healthApi.listVitals(profileId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Riwayat pengukuran gagal dimuat.');
    } finally {
      setLoading(false);
    }
  }, [profileId]);

  useEffect(() => { void load(); }, [load]);

  const save = async () => {
    if (!profileId || !value.trim() || (selected === 'blood_pressure' && !secondary.trim())) {
      Alert.alert('Data belum lengkap', 'Masukkan nilai pengukuran yang diperlukan.');
      return;
    }
    if (!Number.isFinite(Number(value)) || Number(value) < 0 ||
      (selected === 'blood_pressure' && (!Number.isFinite(Number(secondary)) || Number(secondary) < 0))) {
      Alert.alert('Nilai tidak valid', 'Gunakan angka nol atau lebih.');
      return;
    }
    setSaving(true);
    try {
      await healthApi.createVital(profileId, {
        metric: selected,
        value: value.trim(),
        ...(selected === 'blood_pressure' ? { secondary_value: secondary.trim() } : {}),
        unit: metric.unit,
        measured_at: new Date().toISOString(),
        source_type: 'self_reported',
        source_label: 'Dicatat manual',
        notes: notes.trim(),
      });
      setValue('');
      setSecondary('');
      setNotes('');
      await load();
    } catch (cause) {
      Alert.alert('Tidak dapat menyimpan', cause instanceof Error ? cause.message : 'Terjadi kesalahan.');
    } finally {
      setSaving(false);
    }
  };

  const metricLabel = (key: string) => metrics.find(item => item.key === key)?.label ?? key;
  const dateLabel = (value: string) => new Date(value).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' });

  return (
    <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
      <View style={styles.intro}>
        <View style={styles.iconCircle}><Ionicons name="heart" size={23} color={colors.primary} /></View>
        <Text style={styles.title}>Pemantauan vital</Text>
        <Text style={styles.subtitle}>Catat dan tinjau pengukuran kesehatan Anda. Data perangkat konsumen bukan diagnosis klinis.</Text>
        <Pressable onPress={() => router.push({ pathname: '/medications/[profileId]', params: { profileId: profileId ?? '' } })} style={styles.medicationLink}><Ionicons name="medkit-outline" size={16} color={colors.primary} /><Text style={styles.medicationLinkText}>Kelola obat dan jadwal</Text></Pressable>
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>Catat pengukuran</Text>
        <Text style={styles.label}>Jenis pengukuran</Text>
        <View style={styles.metricGrid}>
          {metrics.map(item => (
            <Pressable key={item.key} onPress={() => { setSelected(item.key); setValue(''); setSecondary(''); }}
              style={[styles.metricOption, selected === item.key && styles.metricOptionActive]}>
              <Ionicons name={item.icon} size={18} color={selected === item.key ? '#FFFFFF' : colors.primary} />
              <Text style={[styles.metricText, selected === item.key && styles.metricTextActive]}>{item.label}</Text>
            </Pressable>
          ))}
        </View>

        <Text style={styles.label}>{selected === 'blood_pressure' ? 'Sistolik (atas)' : 'Nilai'} · {metric.unit}</Text>
        <TextInput value={value} onChangeText={setValue} keyboardType="decimal-pad" placeholder="Masukkan nilai" placeholderTextColor={colors.textMuted} style={styles.input} />
        {selected === 'blood_pressure' && <>
          <Text style={styles.label}>Diastolik (bawah) · mmHg</Text>
          <TextInput value={secondary} onChangeText={setSecondary} keyboardType="decimal-pad" placeholder="Masukkan nilai bawah" placeholderTextColor={colors.textMuted} style={styles.input} />
        </>}
        <Text style={styles.label}>Catatan (opsional)</Text>
        <TextInput value={notes} onChangeText={setNotes} placeholder="Contoh: diukur setelah istirahat" placeholderTextColor={colors.textMuted} style={[styles.input, styles.notes]} multiline />
        <Text style={styles.sourceNote}>Sumber: input manual · Waktu: saat disimpan</Text>
        <Pressable onPress={() => void save()} disabled={saving} style={[styles.saveButton, saving && styles.disabled]}>
          {saving ? <ActivityIndicator color="#FFFFFF" /> : <><Ionicons name="save-outline" size={18} color="#FFFFFF" /><Text style={styles.saveText}>Simpan pengukuran</Text></>}
        </Pressable>
      </View>

      <View style={styles.historyHeader}>
        <View><Text style={styles.cardTitle}>Riwayat pengukuran</Text><Text style={styles.historySub}>Urut dari data terbaru</Text></View>
        <Pressable onPress={() => void load()} hitSlop={10}><Ionicons name="refresh" size={20} color={colors.primary} /></Pressable>
      </View>
      {loading ? <ActivityIndicator color={colors.primary} style={{ marginTop: 22 }} /> :
        error ? <View style={styles.empty}><Text style={styles.error}>{error}</Text><Pressable onPress={() => void load()}><Text style={styles.retry}>Coba lagi</Text></Pressable></View> :
        items.length === 0 ? <View style={styles.empty}><Ionicons name="analytics-outline" size={27} color={colors.textMuted} /><Text style={styles.emptyText}>Belum ada pengukuran tersimpan.</Text></View> :
        items.map(item => (
          <View key={item.id} style={styles.historyCard}>
            <View style={styles.historyIcon}><Ionicons name={metrics.find(m => m.key === item.metric)?.icon ?? 'pulse-outline'} size={20} color={colors.primary} /></View>
            <View style={styles.historyInfo}>
              <Text style={styles.historyTitle}>{metricLabel(item.metric)}</Text>
              <Text style={styles.historyValue}>{item.value}{item.secondaryValue ? ` / ${item.secondaryValue}` : ''} {item.unit}</Text>
              <Text style={styles.historyDate}>{dateLabel(item.measuredAt)} · {item.sourceLabel || item.sourceType}</Text>
              {item.notes ? <Text style={styles.historyNotes}>{item.notes}</Text> : null}
            </View>
          </View>
        ))
      }
      <Text style={styles.disclaimer}>Catatan kesehatan bersifat informatif. Jangan mengubah pengobatan atau mengambil keputusan medis hanya berdasarkan angka di aplikasi.</Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 17, paddingBottom: 40 },
  intro: { marginBottom: 18 },
  iconCircle: { width: 46, height: 46, borderRadius: 16, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center', marginBottom: 13 },
  medicationLink: { flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', gap: 7, backgroundColor: colors.primarySoft, borderRadius: 11, paddingHorizontal: 11, paddingVertical: 9, marginTop: 12 },
  medicationLinkText: { color: colors.primary, fontSize: 11, fontWeight: '800' },
  title: { color: colors.text, fontSize: 24, fontWeight: '800' },
  subtitle: { color: colors.textMuted, fontSize: 12, lineHeight: 18, marginTop: 6 },
  card: { backgroundColor: colors.surface, borderRadius: 20, padding: 16, borderWidth: 1, borderColor: colors.border, marginBottom: 24 },
  cardTitle: { color: colors.text, fontSize: 17, fontWeight: '800' },
  label: { color: colors.text, fontSize: 12, fontWeight: '700', marginTop: 15, marginBottom: 8 },
  metricGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 7 },
  metricOption: { width: '48%', minHeight: 45, flexGrow: 1, borderRadius: 12, backgroundColor: colors.primarySoft, paddingHorizontal: 9, paddingVertical: 8, flexDirection: 'row', alignItems: 'center', gap: 7 },
  metricOptionActive: { backgroundColor: colors.primary },
  metricText: { color: colors.text, fontSize: 11, fontWeight: '700', flexShrink: 1 },
  metricTextActive: { color: '#FFFFFF' },
  input: { borderWidth: 1, borderColor: colors.border, backgroundColor: '#FAFCFB', borderRadius: 12, paddingHorizontal: 13, paddingVertical: 12, color: colors.text, fontSize: 14 },
  notes: { minHeight: 72, textAlignVertical: 'top' },
  sourceNote: { color: colors.textMuted, fontSize: 10, marginTop: 10 },
  saveButton: { backgroundColor: colors.primary, borderRadius: 13, paddingVertical: 13, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 8, marginTop: 16 },
  saveText: { color: '#FFFFFF', fontSize: 13, fontWeight: '800' },
  disabled: { opacity: 0.65 },
  historyHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 },
  historySub: { color: colors.textMuted, fontSize: 11, marginTop: 3 },
  empty: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: 16, padding: 20, alignItems: 'center', gap: 9 },
  emptyText: { color: colors.textMuted, fontSize: 12 },
  error: { color: colors.warning, fontSize: 12, textAlign: 'center' },
  retry: { color: colors.primary, fontWeight: '700', fontSize: 12 },
  historyCard: { flexDirection: 'row', alignItems: 'flex-start', backgroundColor: colors.surface, borderRadius: 15, padding: 13, borderWidth: 1, borderColor: colors.border, marginBottom: 9 },
  historyIcon: { width: 38, height: 38, borderRadius: 12, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center', marginRight: 11 },
  historyInfo: { flex: 1 },
  historyTitle: { color: colors.text, fontWeight: '700', fontSize: 12 },
  historyValue: { color: colors.primary, fontWeight: '800', fontSize: 17, marginTop: 4 },
  historyDate: { color: colors.textMuted, fontSize: 10, marginTop: 4 },
  historyNotes: { color: colors.textMuted, fontSize: 11, marginTop: 5 },
  disclaimer: { color: colors.textMuted, fontSize: 10, lineHeight: 16, marginTop: 18 },
});
