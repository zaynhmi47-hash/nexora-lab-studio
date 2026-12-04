import { useCallback, useEffect, useState } from 'react';
import { useLocalSearchParams } from 'expo-router';
import { ActivityIndicator, Alert, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { colors } from '@/constants/theme';
import { healthApi, type HealthAccessGrant } from '@/lib/health-api';

const scopeOptions = [
  { value: 'profile.read', label: 'Lihat profil' },
  { value: 'records.read', label: 'Lihat rekam medis' },
  { value: 'records.write', label: 'Kelola rekam medis' },
  { value: 'vitals.read', label: 'Lihat pengukuran vital' },
  { value: 'vitals.write', label: 'Tambah pengukuran vital' },
  { value: 'medications.read', label: 'Lihat obat' },
  { value: 'medications.write', label: 'Kelola obat dan dosis' },
];

export default function HealthAccessScreen() {
  const { profileId } = useLocalSearchParams<{ profileId: string }>();
  const [grants, setGrants] = useState<HealthAccessGrant[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [granteeId, setGranteeId] = useState('');
  const [role, setRole] = useState<'viewer' | 'caregiver' | 'clinician'>('viewer');
  const [scopes, setScopes] = useState<string[]>(['profile.read']);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try { setGrants(await healthApi.listAccessGrants(profileId)); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Tidak dapat memuat daftar akses.'); }
    finally { setLoading(false); }
  }, [profileId]);

  useEffect(() => { void load(); }, [load]);

  const toggleScope = (scope: string) => setScopes(current =>
    current.includes(scope) ? current.filter(item => item !== scope) : [...current, scope],
  );

  const grant = async () => {
    const id = granteeId.trim();
    const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
    if (!uuidPattern.test(id)) { Alert.alert('ID Nexora tidak valid', 'Masukkan UUID akun Nexora penerima akses.'); return; }
    if (!scopes.length) { Alert.alert('Pilih izin', 'Minimal satu izin harus dipilih.'); return; }
    setSaving(true);
    try {
      await healthApi.grantProfileAccess(profileId, {
        grantee_id: id, role, scopes, policy_version: 'health-access-policy-v1',
      });
      setGranteeId('');
      setScopes(['profile.read']);
      await load();
      Alert.alert('Akses diberikan', 'Persetujuan dan izin akses telah tercatat.');
    } catch (cause) {
      Alert.alert('Gagal memberikan akses', cause instanceof Error ? cause.message : 'Terjadi kesalahan.');
    } finally { setSaving(false); }
  };

  const revoke = (grantItem: HealthAccessGrant) => {
    Alert.alert('Cabut akses?', 'Penerima tidak dapat lagi membaca atau mengubah data kesehatan melalui izin ini.', [
      { text: 'Batal', style: 'cancel' },
      { text: 'Cabut akses', style: 'destructive', onPress: async () => {
        setSaving(true);
        try {
          await healthApi.revokeProfileAccess(profileId, grantItem.granteeId);
          await load();
        } catch (cause) {
          Alert.alert('Gagal mencabut akses', cause instanceof Error ? cause.message : 'Terjadi kesalahan.');
        } finally { setSaving(false); }
      } },
    ]);
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <View style={styles.notice}>
        <Ionicons name="shield-checkmark-outline" size={20} color={colors.primary} />
        <View style={{ flex: 1 }}>
          <Text style={styles.noticeTitle}>Kontrol akses data kesehatan</Text>
          <Text style={styles.noticeText}>Hanya pemilik profil yang dapat mengelola izin. Hubungan keluarga tidak otomatis memberikan akses.</Text>
        </View>
      </View>

      <Text style={styles.sectionTitle}>Berikan akses</Text>
      <View style={styles.card}>
        <Text style={styles.label}>UUID akun Nexora penerima</Text>
        <TextInput value={granteeId} onChangeText={setGranteeId} autoCapitalize="none" autoCorrect={false} placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" placeholderTextColor={colors.textMuted} style={styles.input} />
        <Text style={styles.label}>Peran</Text>
        <View style={styles.roleRow}>
          {(['viewer', 'caregiver', 'clinician'] as const).map(value => (
            <Pressable key={value} onPress={() => setRole(value)} style={[styles.roleOption, role === value && styles.selectedOption]}>
              <Text style={[styles.roleText, role === value && styles.selectedText]}>{value === 'viewer' ? 'Pembaca' : value === 'caregiver' ? 'Pendamping' : 'Tenaga medis'}</Text>
            </Pressable>
          ))}
        </View>
        <Text style={styles.label}>Izin spesifik</Text>
        {scopeOptions.map(option => (
          <Pressable key={option.value} onPress={() => toggleScope(option.value)} style={styles.scopeRow}>
            <Ionicons name={scopes.includes(option.value) ? 'checkbox' : 'square-outline'} size={19} color={scopes.includes(option.value) ? colors.primary : colors.textMuted} />
            <Text style={styles.scopeText}>{option.label}</Text>
          </Pressable>
        ))}
        <Pressable onPress={() => void grant()} disabled={saving} style={[styles.primaryButton, saving && { opacity: 0.6 }]}>
          {saving ? <ActivityIndicator color="#FFFFFF" /> : <Text style={styles.primaryButtonText}>Simpan persetujuan akses</Text>}
        </Pressable>
      </View>

      <View style={styles.listHeader}>
        <Text style={styles.sectionTitle}>Akses yang tercatat</Text>
        <Pressable onPress={() => { setLoading(true); void load(); }}><Ionicons name="refresh" size={19} color={colors.primary} /></Pressable>
      </View>
      {loading ? <ActivityIndicator color={colors.primary} style={{ margin: 22 }} /> :
        error ? <View style={styles.card}><Text style={styles.errorText}>{error}</Text><Text style={styles.helper}>Pastikan Anda masuk sebagai pemilik profil untuk mengelola delegasi.</Text></View> :
        grants.length === 0 ? <View style={styles.card}><Text style={styles.helper}>Belum ada akses delegasi pada profil ini.</Text></View> :
        grants.map(item => <View key={item.granteeId} style={styles.grantCard}>
          <View style={styles.grantTop}>
            <View style={styles.grantIcon}><Ionicons name="person-outline" size={18} color={colors.primary} /></View>
            <View style={{ flex: 1 }}>
              <Text style={styles.grantId}>{item.granteeId}</Text>
              <Text style={styles.helper}>{item.role} · {item.consentStatus} · {item.isActive ? 'Aktif' : 'Tidak aktif'}</Text>
            </View>
            {item.isActive && <Pressable onPress={() => revoke(item)} disabled={saving} style={styles.revokeButton}><Text style={styles.revokeText}>Cabut</Text></Pressable>}
          </View>
          <Text style={styles.scopeSummary}>{item.scopes.join(' · ')}</Text>
          <Text style={styles.helper}>Versi kebijakan: {item.policyVersion ?? '—'}</Text>
          {item.expiresAt && <Text style={styles.helper}>Berakhir: {new Date(item.expiresAt).toLocaleString()}</Text>}
          {item.revokedAt && <Text style={styles.helper}>Dicabut: {new Date(item.revokedAt).toLocaleString()}</Text>}
        </View>)
      }
      <Text style={styles.footer}>Pencabutan dicatat dalam audit dan langsung diperiksa pada setiap permintaan data yang dilindungi.</Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 18, paddingBottom: 36, gap: 12 },
  notice: { flexDirection: 'row', gap: 11, padding: 14, backgroundColor: colors.primarySoft, borderRadius: 15, marginBottom: 8 },
  noticeTitle: { color: colors.text, fontSize: 13, fontWeight: '800' },
  noticeText: { color: colors.textMuted, fontSize: 11, lineHeight: 17, marginTop: 4 },
  sectionTitle: { color: colors.text, fontSize: 17, fontWeight: '800' },
  card: { backgroundColor: colors.surface, borderRadius: 17, borderWidth: 1, borderColor: colors.border, padding: 15, gap: 10 },
  label: { color: colors.text, fontSize: 12, fontWeight: '700', marginTop: 4 },
  input: { borderWidth: 1, borderColor: colors.border, borderRadius: 11, padding: 11, color: colors.text, fontSize: 12 },
  roleRow: { flexDirection: 'row', gap: 7, flexWrap: 'wrap' },
  roleOption: { borderWidth: 1, borderColor: colors.border, borderRadius: 10, paddingHorizontal: 10, paddingVertical: 8 },
  selectedOption: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  roleText: { color: colors.textMuted, fontSize: 11, fontWeight: '700' },
  selectedText: { color: colors.primary },
  scopeRow: { flexDirection: 'row', alignItems: 'center', gap: 9, paddingVertical: 5 },
  scopeText: { color: colors.text, fontSize: 12 },
  primaryButton: { backgroundColor: colors.primary, borderRadius: 12, padding: 13, alignItems: 'center', marginTop: 8 },
  primaryButtonText: { color: '#FFFFFF', fontWeight: '800', fontSize: 12 },
  listHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 15 },
  errorText: { color: colors.warning, fontSize: 12 },
  helper: { color: colors.textMuted, fontSize: 10, lineHeight: 15 },
  grantCard: { backgroundColor: colors.surface, borderRadius: 16, borderWidth: 1, borderColor: colors.border, padding: 14, gap: 8 },
  grantTop: { flexDirection: 'row', alignItems: 'center', gap: 9 },
  grantIcon: { width: 34, height: 34, borderRadius: 11, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
  grantId: { color: colors.text, fontSize: 11, fontWeight: '700' },
  revokeButton: { paddingHorizontal: 10, paddingVertical: 7, backgroundColor: '#FDECEC', borderRadius: 9 },
  revokeText: { color: '#A52A2A', fontSize: 10, fontWeight: '800' },
  scopeSummary: { color: colors.text, fontSize: 10, lineHeight: 16 },
  footer: { color: colors.textMuted, fontSize: 10, lineHeight: 16, marginTop: 8 },
});
