import { Ionicons } from '@expo/vector-icons';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

const colors = {
  ink: '#18332D',
  muted: '#71817B',
  green: '#176B5B',
  pale: '#EAF4F0',
  line: '#E5ECE9',
  white: '#FFFFFF',
  amber: '#A96B18',
};

function SectionTitle({ children }: { children: string }) {
  return <Text style={styles.sectionTitle}>{children}</Text>;
}

function ModuleCard({ icon, title, description }: { icon: keyof typeof Ionicons.glyphMap; title: string; description: string }) {
  return (
    <View style={styles.moduleCard}>
      <View style={styles.moduleIcon}><Ionicons name={icon} size={21} color={colors.green} /></View>
      <Text style={styles.moduleTitle}>{title}</Text>
      <Text style={styles.moduleDescription}>{description}</Text>
    </View>
  );
}

export default function HealthOverviewScreen() {
  return (
    <ScrollView style={styles.page} contentContainerStyle={styles.content}>
      <View style={styles.header}>
        <View>
          <Text style={styles.eyebrow}>NEXORA ECOSYSTEM</Text>
          <Text style={styles.heading}>Health</Text>
          <Text style={styles.subtitle}>Kelola informasi kesehatan dalam satu tempat.</Text>
        </View>
        <View style={styles.avatar}><Ionicons name="heart" color={colors.green} size={22} /></View>
      </View>

      <View style={styles.notice}>
        <View style={styles.noticeIcon}><Ionicons name="shield-checkmark-outline" size={20} color={colors.green} /></View>
        <View style={styles.noticeCopy}>
          <Text style={styles.noticeTitle}>Privasi adalah prioritas</Text>
          <Text style={styles.noticeText}>Data kesehatan hanya ditampilkan setelah akun terautentikasi dan memiliki akses ke profil terkait.</Text>
        </View>
      </View>

      <SectionTitle>Ringkasan kesehatan</SectionTitle>
      <View style={styles.emptyPanel}>
        <View style={styles.emptyIcon}><Ionicons name="pulse-outline" size={26} color={colors.green} /></View>
        <Text style={styles.emptyTitle}>Belum ada data kesehatan</Text>
        <Text style={styles.emptyText}>Hubungkan akun dan buat profil kesehatan untuk mulai mencatat informasi Anda. Tidak ada data contoh yang ditampilkan.</Text>
        <View style={styles.statusPill}><View style={styles.statusDot} /><Text style={styles.statusText}>Menunggu koneksi akun</Text></View>
      </View>

      <SectionTitle>Modul kesehatan</SectionTitle>
      <View style={styles.moduleGrid}>
        <ModuleCard icon="folder-open-outline" title="Rekam medis" description="Dokumen dan riwayat medis" />
        <ModuleCard icon="heart-outline" title="Tanda vital" description="Pengukuran dan tren tubuh" />
        <ModuleCard icon="medkit-outline" title="Obat" description="Daftar dan jadwal obat" />
        <ModuleCard icon="fitness-outline" title="Aktivitas" description="Kebugaran dan kebiasaan" />
      </View>

      <View style={styles.footer}>
        <Ionicons name="information-circle-outline" size={16} color={colors.amber} />
        <Text style={styles.footerText}>Nexora Health bukan layanan diagnosis atau pengganti tenaga kesehatan.</Text>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: { flex: 1, backgroundColor: '#F5F8F6' },
  content: { padding: 20, paddingTop: 58, paddingBottom: 32 },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 22 },
  eyebrow: { color: colors.green, fontSize: 10, fontWeight: '800', letterSpacing: 1.6, marginBottom: 7 },
  heading: { color: colors.ink, fontSize: 31, fontWeight: '800', letterSpacing: -0.8 },
  subtitle: { color: colors.muted, fontSize: 13, marginTop: 5 },
  avatar: { width: 46, height: 46, borderRadius: 16, backgroundColor: colors.pale, alignItems: 'center', justifyContent: 'center' },
  notice: { flexDirection: 'row', backgroundColor: colors.pale, borderRadius: 16, padding: 14, gap: 11, marginBottom: 26 },
  noticeIcon: { width: 34, height: 34, borderRadius: 11, backgroundColor: colors.white, alignItems: 'center', justifyContent: 'center' },
  noticeCopy: { flex: 1 },
  noticeTitle: { color: colors.ink, fontWeight: '700', fontSize: 13, marginBottom: 3 },
  noticeText: { color: '#526A62', fontSize: 11, lineHeight: 17 },
  sectionTitle: { color: colors.ink, fontWeight: '800', fontSize: 17, marginBottom: 12, marginTop: 3 },
  emptyPanel: { backgroundColor: colors.white, borderColor: colors.line, borderWidth: 1, borderRadius: 19, padding: 20, alignItems: 'center', marginBottom: 26 },
  emptyIcon: { width: 54, height: 54, borderRadius: 18, backgroundColor: colors.pale, alignItems: 'center', justifyContent: 'center', marginBottom: 12 },
  emptyTitle: { color: colors.ink, fontWeight: '800', fontSize: 15 },
  emptyText: { color: colors.muted, fontSize: 12, textAlign: 'center', lineHeight: 18, marginTop: 7, maxWidth: 280 },
  statusPill: { flexDirection: 'row', alignItems: 'center', gap: 7, backgroundColor: '#F4F6F5', borderRadius: 30, paddingHorizontal: 11, paddingVertical: 7, marginTop: 15 },
  statusDot: { width: 6, height: 6, borderRadius: 3, backgroundColor: colors.amber },
  statusText: { color: colors.muted, fontSize: 10, fontWeight: '700' },
  moduleGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 11 },
  moduleCard: { width: '48%', minHeight: 124, backgroundColor: colors.white, borderRadius: 16, borderWidth: 1, borderColor: colors.line, padding: 13 },
  moduleIcon: { width: 34, height: 34, borderRadius: 11, backgroundColor: colors.pale, alignItems: 'center', justifyContent: 'center', marginBottom: 10 },
  moduleTitle: { color: colors.ink, fontWeight: '700', fontSize: 12 },
  moduleDescription: { color: colors.muted, fontSize: 10, lineHeight: 15, marginTop: 4 },
  footer: { flexDirection: 'row', alignItems: 'flex-start', gap: 7, marginTop: 22 },
  footerText: { flex: 1, color: colors.muted, fontSize: 10, lineHeight: 15 },
});