import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'expo-router';
import { ActivityIndicator, Alert, Pressable, RefreshControl, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { colors } from '@/constants/theme';
import { healthApi, type HealthProfile } from '@/lib/health-api';

const modules = [
  { icon: 'document-text-outline' as const, title: 'Rekam medis', detail: 'Riwayat pemeriksaan dan catatan pribadi', status: 'Tersedia' },
  { icon: 'heart-outline' as const, title: 'Vital & kesehatan', detail: 'Tekanan darah, nadi, dan pengukuran', status: 'Tersedia' },
  { icon: 'medkit-outline' as const, title: 'Obat & jadwal', detail: 'Daftar obat dan pencatatan dosis', status: 'Tersedia' },
  { icon: 'walk-outline' as const, title: 'Aktivitas & kebugaran', detail: 'Aktivitas, tidur, dan nutrisi', status: 'Dalam pengembangan' },
];

export default function HealthHomeScreen() {
  const router = useRouter();
  const [profiles, setProfiles] = useState<HealthProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newProfileName, setNewProfileName] = useState('');
  const [creatingProfile, setCreatingProfile] = useState(false);

  const loadProfiles = useCallback(async () => {
    setError(null);
    try {
      setProfiles(await healthApi.listProfiles());
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Tidak dapat memuat profil kesehatan.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { void loadProfiles(); }, [loadProfiles]);

  const createProfile = async () => {
    const displayName = newProfileName.trim();
    if (!displayName) { Alert.alert('Nama profil diperlukan', 'Masukkan nama untuk profil kesehatan.'); return; }
    setCreatingProfile(true);
    try {
      await healthApi.createProfile({ display_name: displayName });
      setNewProfileName('');
      setShowCreateForm(false);
      await loadProfiles();
    } catch (cause) {
      Alert.alert('Profil gagal dibuat', cause instanceof Error ? cause.message : 'Terjadi kesalahan.');
    } finally { setCreatingProfile(false); }
  };

  const onRefresh = () => {
    setRefreshing(true);
    void loadProfiles();
  };

  return (
    <ScrollView contentContainerStyle={styles.container} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.primary} />}>
      <View style={styles.hero}>
        <View style={styles.heroTop}>
          <View style={styles.brandMark}><Ionicons name="heart" size={20} color="#FFFFFF" /></View>
          <Text style={styles.eyebrow}>NEXORA ECOSYSTEM</Text>
        </View>
        <Text style={styles.heroTitle}>Kesehatan,{ '\n' }dalam kendali Anda.</Text>
        <Text style={styles.heroCopy}>Kelola informasi kesehatan pribadi dan keluarga dengan akses yang transparan.</Text>
        <View style={styles.privacyPill}><Ionicons name="shield-checkmark-outline" size={15} color="#DDF5ED" /><Text style={styles.privacyText}>Privasi dan persetujuan sebagai prioritas</Text></View>
      </View>

      <View style={styles.sectionHeading}>
        <View><Text style={styles.sectionTitle}>Profil kesehatan</Text><Text style={styles.sectionSub}>Data yang dapat Anda akses</Text></View>
        <Pressable onPress={() => setShowCreateForm(value => !value)} style={styles.addProfile}><Ionicons name="add" size={17} color={colors.primary} /><Text style={styles.addProfileText}>Tambah</Text></Pressable>
      </View>
      {showCreateForm && <View style={styles.createCard}>
        <Text style={styles.createTitle}>Buat profil kesehatan</Text>
        <TextInput value={newProfileName} onChangeText={setNewProfileName} placeholder="Nama profil (mis. Saya)" placeholderTextColor={colors.textMuted} style={styles.createInput} maxLength={120} />
        <Pressable onPress={() => void createProfile()} disabled={creatingProfile} style={[styles.createButton, creatingProfile && { opacity: 0.6 }]}>
          {creatingProfile ? <ActivityIndicator color="#FFFFFF" /> : <Text style={styles.createButtonText}>Simpan profil</Text>}
        </Pressable>
      </View>}

      {loading ? <View style={styles.stateCard}><ActivityIndicator color={colors.primary} /><Text style={styles.stateText}>Memuat profil...</Text></View> :
        error ? <View style={styles.stateCard}><Ionicons name="cloud-offline-outline" size={24} color={colors.warning} /><Text style={styles.stateText}>{error}</Text><Pressable onPress={() => { setLoading(true); void loadProfiles(); }} style={styles.retry}><Text style={styles.retryText}>Coba lagi</Text></Pressable></View> :
        profiles.length === 0 ? <View style={styles.stateCard}><Ionicons name="person-add-outline" size={25} color={colors.primary} /><Text style={styles.emptyTitle}>Belum ada profil</Text><Text style={styles.stateText}>Profil kesehatan akan muncul setelah dibuat melalui layanan Nexora Health.</Text></View> :
        profiles.map(profile => <View key={profile.id} style={styles.profileCard}><View style={styles.avatar}><Ionicons name="person" size={20} color={colors.primary} /></View><View style={styles.profileInfo}><Text style={styles.profileName}>{profile.displayName}</Text><Text style={styles.profileMeta}>{profile.dateOfBirth ? `Tanggal lahir: ${profile.dateOfBirth}` : 'Tanggal lahir belum ditambahkan'}</Text><View style={styles.profileActions}><Pressable onPress={() => router.push({ pathname: '/records/[profileId]', params: { profileId: profile.id } })} style={styles.profileAction}><Ionicons name="document-text-outline" size={14} color={colors.primary} /><Text style={styles.profileActionText}>Rekam medis</Text></Pressable><Pressable onPress={() => router.push({ pathname: '/vitals/[profileId]', params: { profileId: profile.id } })} style={styles.profileAction}><Ionicons name="heart-outline" size={14} color={colors.primary} /><Text style={styles.profileActionText}>Vital</Text></Pressable><Pressable onPress={() => router.push({ pathname: '/medications/[profileId]', params: { profileId: profile.id } })} style={styles.profileAction}><Ionicons name="medkit-outline" size={14} color={colors.primary} /><Text style={styles.profileActionText}>Obat</Text></Pressable><Pressable onPress={() => router.push({ pathname: '/access/[profileId]', params: { profileId: profile.id } })} style={styles.profileAction}><Ionicons name="people-outline" size={14} color={colors.primary} /><Text style={styles.profileActionText}>Akses</Text></Pressable></View></View></View>)
      }

      <View style={styles.sectionHeading}><View><Text style={styles.sectionTitle}>Layanan kesehatan</Text><Text style={styles.sectionSub}>Modul yang dikembangkan bertahap</Text></View></View>
      <View style={styles.moduleGrid}>
        {modules.map(item => <View key={item.title} style={styles.moduleCard}><View style={styles.moduleIcon}><Ionicons name={item.icon} size={21} color={colors.primary} /></View><Text style={styles.moduleTitle}>{item.title}</Text><Text style={styles.moduleDetail}>{item.detail}</Text><Text style={styles.comingSoon}>{item.status}</Text></View>)}
      </View>
      <Text style={styles.disclaimer}>Nexora Health membantu mengelola informasi kesehatan. Aplikasi ini bukan pengganti diagnosis atau konsultasi tenaga medis.</Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 18, paddingBottom: 36 },
  hero: { backgroundColor: colors.primary, borderRadius: 24, padding: 22, marginBottom: 26 },
  heroTop: { flexDirection: 'row', alignItems: 'center', gap: 9, marginBottom: 22 },
  brandMark: { width: 34, height: 34, borderRadius: 12, backgroundColor: '#FFFFFF22', alignItems: 'center', justifyContent: 'center' },
  eyebrow: { color: '#D7EEE7', fontSize: 11, fontWeight: '800', letterSpacing: 1.4 },
  heroTitle: { color: '#FFFFFF', fontSize: 29, fontWeight: '800', lineHeight: 35 },
  heroCopy: { color: '#E0F1EC', fontSize: 14, lineHeight: 21, marginTop: 10, maxWidth: 290 },
  privacyPill: { flexDirection: 'row', alignItems: 'center', gap: 7, alignSelf: 'flex-start', backgroundColor: '#FFFFFF20', borderRadius: 20, paddingHorizontal: 11, paddingVertical: 8, marginTop: 19 },
  privacyText: { color: '#E6F6F0', fontSize: 11, fontWeight: '600' },
  sectionHeading: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 13, marginTop: 2 },
  sectionTitle: { color: colors.text, fontSize: 18, fontWeight: '800' },
  sectionSub: { color: colors.textMuted, fontSize: 12, marginTop: 3 },
  stateCard: { backgroundColor: colors.surface, borderRadius: 18, padding: 22, alignItems: 'center', gap: 9, borderWidth: 1, borderColor: colors.border, marginBottom: 25 },
  stateText: { color: colors.textMuted, textAlign: 'center', fontSize: 13, lineHeight: 19 },
  emptyTitle: { color: colors.text, fontSize: 15, fontWeight: '700' },
  retry: { paddingHorizontal: 16, paddingVertical: 9, backgroundColor: colors.primarySoft, borderRadius: 12, marginTop: 4 },
  retryText: { color: colors.primary, fontWeight: '700', fontSize: 13 },
  addProfile: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: colors.primarySoft, paddingHorizontal: 11, paddingVertical: 8, borderRadius: 12 },
  addProfileText: { color: colors.primary, fontWeight: '800', fontSize: 11 },
  createCard: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: 16, padding: 14, marginBottom: 15, gap: 10 },
  createTitle: { color: colors.text, fontSize: 13, fontWeight: '800' },
  createInput: { borderWidth: 1, borderColor: colors.border, borderRadius: 11, paddingHorizontal: 12, paddingVertical: 10, color: colors.text, fontSize: 13 },
  createButton: { backgroundColor: colors.primary, borderRadius: 11, paddingVertical: 11, alignItems: 'center' },
  createButtonText: { color: '#FFFFFF', fontSize: 12, fontWeight: '800' },
  profileCard: { backgroundColor: colors.surface, borderRadius: 17, padding: 15, borderWidth: 1, borderColor: colors.border, flexDirection: 'row', alignItems: 'center', marginBottom: 24 },
  avatar: { width: 42, height: 42, borderRadius: 15, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center', marginRight: 12 },
  profileInfo: { flex: 1 },
  profileName: { color: colors.text, fontWeight: '700', fontSize: 14 },
  profileMeta: { color: colors.textMuted, fontSize: 11, marginTop: 4 },
  profileActions: { flexDirection: 'row', gap: 7, marginTop: 8 },
  profileAction: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: colors.primarySoft, borderRadius: 9, paddingHorizontal: 9, paddingVertical: 6 },
  profileActionText: { color: colors.primary, fontSize: 10, fontWeight: '800' },
  moduleGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 11 },
  moduleCard: { width: '48%', flexGrow: 1, backgroundColor: colors.surface, borderRadius: 18, padding: 14, borderWidth: 1, borderColor: colors.border, minHeight: 166 },
  moduleIcon: { width: 38, height: 38, borderRadius: 13, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center', marginBottom: 12 },
  moduleTitle: { color: colors.text, fontWeight: '700', fontSize: 13 },
  moduleDetail: { color: colors.textMuted, fontSize: 11, lineHeight: 16, marginTop: 5 },
  comingSoon: { color: colors.primary, fontSize: 10, fontWeight: '700', marginTop: 12 },
  disclaimer: { color: colors.textMuted, fontSize: 11, lineHeight: 17, marginTop: 22 },
});
