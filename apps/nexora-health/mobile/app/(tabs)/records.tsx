import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';

export default function MedicalRecordsScreen() {
  return (
    <View style={styles.page}>
      <Text style={styles.eyebrow}>HEALTH LIBRARY</Text>
      <Text style={styles.title}>Rekam medis</Text>
      <Text style={styles.subtitle}>Catatan kesehatan yang terhubung ke profil terotorisasi.</Text>
      <View style={styles.panel}>
        <Ionicons name="documents-outline" size={28} color="#176B5B" />
        <Text style={styles.panelTitle}>Belum ada rekam medis</Text>
        <Text style={styles.panelText}>Rekam medis akan dimuat dari API setelah autentikasi Nexora dan otorisasi profil terhubung.</Text>
      </View>
      <Text style={styles.footnote}>Data klinis tidak disimpan secara lokal oleh layar ini.</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  page: { flex: 1, backgroundColor: '#F5F8F6', padding: 22, paddingTop: 62 },
  eyebrow: { color: '#176B5B', fontSize: 10, fontWeight: '800', letterSpacing: 1.4 },
  title: { color: '#18332D', fontSize: 28, fontWeight: '800', marginTop: 8 },
  subtitle: { color: '#71817B', fontSize: 13, lineHeight: 19, marginTop: 6 },
  panel: { backgroundColor: '#FFFFFF', borderColor: '#E5ECE9', borderWidth: 1, borderRadius: 18, padding: 22, alignItems: 'center', marginTop: 28 },
  panelTitle: { color: '#18332D', fontSize: 15, fontWeight: '800', marginTop: 12 },
  panelText: { color: '#71817B', fontSize: 12, lineHeight: 18, textAlign: 'center', marginTop: 7 },
  footnote: { color: '#82918D', fontSize: 10, marginTop: 16 },
});