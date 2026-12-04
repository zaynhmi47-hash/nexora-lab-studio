import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View, ActivityIndicator } from 'react-native';
import { Stack, router } from 'expo-router';
import { useQuery } from '@tanstack/react-query';

import { useDatingApi } from '@/src/api/provider';
import { datingColors, datingRadii, datingSpacing } from '@/src/ui/tokens';

const statusLabel: Record<string, string> = {
  open: 'Menunggu peninjauan',
  accepted: 'Banding diterima',
  rejected: 'Banding ditolak',
};

export default function MomentAppealsScreen() {
  const api = useDatingApi();
  const appeals = useQuery({
    queryKey: ['dating', 'my-moment-appeals'],
    queryFn: () => api.getMyMomentAppeals(),
  });

  return (
    <ScrollView
      style={styles.screen}
      contentContainerStyle={styles.content}
      refreshControl={<RefreshControl refreshing={appeals.isRefetching} onRefresh={() => void appeals.refetch()} tintColor={datingColors.primary} />}
    >
      <Stack.Screen options={{ title: 'Riwayat banding' }} />
      <View style={styles.header}>
        <Pressable accessibilityRole="button" onPress={() => router.back()} style={styles.back}>
          <Text style={styles.backText}>Kembali</Text>
        </Pressable>
        <Text style={styles.eyebrow}>MOMENT MODERATION</Text>
        <Text style={styles.title}>Riwayat banding</Text>
        <Text style={styles.subtitle}>Pantau status peninjauan ulang Moment yang kamu ajukan. Catatan moderator ditampilkan jika sudah tersedia.</Text>
      </View>

      {appeals.isLoading ? <View style={styles.state}><ActivityIndicator color={datingColors.primary} /><Text style={styles.muted}>Memuat riwayat banding…</Text></View> : null}
      {appeals.isError ? (
        <View style={styles.state}>
          <Text style={styles.cardTitle}>Riwayat belum dapat dimuat</Text>
          <Text style={styles.muted}>{appeals.error instanceof Error ? appeals.error.message : 'Terjadi gangguan saat memuat data.'}</Text>
          <Pressable accessibilityRole="button" onPress={() => void appeals.refetch()} style={styles.retry}><Text style={styles.retryText}>Coba lagi</Text></Pressable>
        </View>
      ) : null}
      {!appeals.isLoading && !appeals.isError && !appeals.data?.items.length ? (
        <View style={styles.state}>
          <Text style={styles.cardTitle}>Belum ada banding</Text>
          <Text style={styles.muted}>Jika Moment milikmu ditolak, formulir banding akan tersedia pada kartu Moment tersebut.</Text>
        </View>
      ) : null}
      {appeals.data?.items.map((item) => {
        const date = new Date(item.created_at);
        return (
          <View key={item.id} style={styles.card}>
            <View style={styles.cardHeader}>
              <Text style={styles.cardTitle}>Banding Moment</Text>
              <View style={[styles.status, item.status === 'accepted' ? styles.accepted : item.status === 'rejected' ? styles.rejected : styles.open]}>
                <Text style={styles.statusText}>{statusLabel[item.status] ?? 'Status tidak diketahui'}</Text>
              </View>
            </View>
            <Text style={styles.message}>{item.message}</Text>
            <Text style={styles.meta}>Dikirim {Number.isNaN(date.getTime()) ? 'pada tanggal tidak diketahui' : date.toLocaleString()}</Text>
            {item.reviewer_note ? (
              <View style={styles.review}>
                <Text style={styles.reviewTitle}>Catatan moderator</Text>
                <Text style={styles.reviewText}>{item.reviewer_note}</Text>
                {item.reviewed_at ? <Text style={styles.meta}>Ditinjau {new Date(item.reviewed_at).toLocaleString()}</Text> : null}
              </View>
            ) : <Text style={styles.meta}>Belum ada catatan peninjauan.</Text>}
          </View>
        );
      })}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: datingColors.background },
  content: { padding: datingSpacing.lg, paddingBottom: 40, gap: datingSpacing.md },
  header: { gap: 8, paddingTop: 6 },
  back: { alignSelf: 'flex-start', paddingHorizontal: 13, paddingVertical: 9, borderRadius: datingRadii.md, borderWidth: 1, borderColor: datingColors.border },
  backText: { color: datingColors.text, fontWeight: '700', fontSize: 12 },
  eyebrow: { color: datingColors.primary, fontSize: 10, fontWeight: '900', letterSpacing: 1.3 },
  title: { color: datingColors.text, fontSize: 27, fontWeight: '900' },
  subtitle: { color: datingColors.textSecondary, fontSize: 13, lineHeight: 19 },
  state: { padding: 20, borderRadius: datingRadii.lg, backgroundColor: datingColors.surface, borderWidth: 1, borderColor: datingColors.border, alignItems: 'center', gap: 10 },
  muted: { color: datingColors.textSecondary, fontSize: 12, lineHeight: 18, textAlign: 'center' },
  retry: { borderRadius: datingRadii.pill, backgroundColor: datingColors.primary, paddingHorizontal: 17, paddingVertical: 10 },
  retryText: { color: datingColors.white, fontWeight: '800', fontSize: 12 },
  card: { padding: 16, borderRadius: datingRadii.lg, backgroundColor: datingColors.surface, borderWidth: 1, borderColor: datingColors.border, gap: 11 },
  cardHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 },
  cardTitle: { color: datingColors.text, fontWeight: '900', fontSize: 14 },
  status: { borderRadius: datingRadii.pill, paddingHorizontal: 10, paddingVertical: 6 },
  open: { backgroundColor: '#F2EAFB' },
  accepted: { backgroundColor: '#E7F5EC' },
  rejected: { backgroundColor: '#FCEBEC' },
  statusText: { color: datingColors.text, fontSize: 10, fontWeight: '800' },
  message: { color: datingColors.text, fontSize: 13, lineHeight: 20 },
  meta: { color: datingColors.textSecondary, fontSize: 10, lineHeight: 15 },
  review: { padding: 12, borderRadius: datingRadii.md, backgroundColor: datingColors.surfaceMuted, gap: 6 },
  reviewTitle: { color: datingColors.text, fontSize: 11, fontWeight: '900' },
  reviewText: { color: datingColors.text, fontSize: 12, lineHeight: 18 },
});
