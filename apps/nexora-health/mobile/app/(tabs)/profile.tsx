import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';

const rows = [
  { icon: 'person-outline' as const, title: 'Profil kesehatan', detail: 'Identitas dan informasi dasar' },
  { icon: 'people-outline' as const, title: 'Akses keluarga', detail: 'Delegasi akses berbasis persetujuan' },
  { icon: 'shield-checkmark-outline' as const, title: 'Persetujuan data', detail: 'Tujuan, cakupan, dan masa berlaku' },
  { icon: 'lock-closed-outline' as const, title: 'Privasi & keamanan', detail: 'Kontrol akses dan riwayat aktivitas' },
];

export default function HealthProfileScreen() {
  return (
    <View style={styles.page}>
      <Text style={styles.eyebrow}>ACCOUNT & PRIVACY</Text>
      <Text style={styles.title}>Profil kesehatan</Text>
      <Text style={styles.subtitle}>Pengaturan profil dan kontrol akses kesehatan.</Text>
      <View style={styles.list}>
        {rows.map((row) => (
          <View key={row.title} style={styles.row}>
            <View style={styles.icon}><Ionicons name={row.icon} size={19} color="#176B5B" /></View>
            <View style={styles.copy}><Text style={styles.rowTitle}>{row.title}</Text><Text style={styles.rowDetail}>{row.detail}</Text></View>
            <Ionicons name="chevron-forward" size={17} color="#9AA9A3" />
          </View>
        ))}
      </View>
      <View style={styles.info}>
        <Ionicons name="information-circle-outline" size={17} color="#A96B18" />
        <Text style={styles.infoText}>Menu pengaturan akan diaktifkan setelah alur identitas, persetujuan, dan API terintegrasi.</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  page: { flex: 1, backgroundColor: '#F5F8F6', padding: 22, paddingTop: 62 },
  eyebrow: { color: '#176B5B', fontSize: 10, fontWeight: '800', letterSpacing: 1.4 },
  title: { color: '#18332D', fontSize: 28, fontWeight: '800', marginTop: 8 },
  subtitle: { color: '#71817B', fontSize: 13, lineHeight: 19, marginTop: 6 },
  list: { backgroundColor: '#FFFFFF', borderColor: '#E5ECE9', borderWidth: 1, borderRadius: 18, paddingHorizontal: 14, marginTop: 26 },
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 15, borderBottomWidth: 1, borderBottomColor: '#EEF2F0', gap: 11 },
  icon: { width: 36, height: 36, borderRadius: 12, backgroundColor: '#EAF4F0', alignItems: 'center', justifyContent: 'center' },
  copy: { flex: 1 },
  rowTitle: { color: '#18332D', fontSize: 12, fontWeight: '700' },
  rowDetail: { color: '#82918D', fontSize: 10, marginTop: 4 },
  info: { flexDirection: 'row', gap: 8, marginTop: 18, alignItems: 'flex-start' },
  infoText: { flex: 1, color: '#71817B', fontSize: 10, lineHeight: 15 },
});