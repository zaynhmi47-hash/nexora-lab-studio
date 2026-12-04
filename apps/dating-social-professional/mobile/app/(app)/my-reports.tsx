import { useQuery } from '@tanstack/react-query';
import { Stack } from 'expo-router';
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useDatingApi } from '@/src/api/provider';
import { datingColors, datingRadii, datingSpacing } from '@/src/ui/tokens';

const statusLabels: Record<string, string> = {
  open: 'Received',
  investigating: 'Under review',
  action_taken: 'Action taken',
  dismissed: 'Closed',
};
const reasonLabels: Record<string, string> = {
  harassment: 'Harassment',
  scam: 'Scam or fraud',
  impersonation: 'Impersonation',
  inappropriate: 'Inappropriate content',
  other: 'Other',
};
export default function MyReportsScreen() {
  const api = useDatingApi();
  const query = useQuery({ queryKey: ['dating', 'my-reports'], queryFn: () => api.getMyReports() });
  return <ScrollView style={styles.screen} contentContainerStyle={styles.content}
    refreshControl={<RefreshControl refreshing={query.isRefetching} onRefresh={() => void query.refetch()} tintColor={datingColors.primary} />}>
    <Stack.Screen options={{ title: 'My reports' }} />
    <Text style={styles.title}>My reports</Text>
    <Text style={styles.subtitle}>This private list shows reports submitted from your account and their current public status. Internal review notes are not displayed.</Text>
    {query.isLoading ? <View style={styles.state}><ActivityIndicator color={datingColors.primary} /><Text style={styles.muted}>Loading reports…</Text></View> : null}
    {query.isError ? <View style={styles.state}><Text style={styles.muted}>Your reports could not be loaded.</Text><Pressable onPress={() => void query.refetch()}><Text style={styles.link}>Try again</Text></Pressable></View> : null}
    {query.data?.items.map(item => <View key={item.id} style={styles.card}>
      <View style={styles.row}><Text style={styles.reason}>{reasonLabels[item.reason] ?? 'Safety report'}</Text><Text style={styles.status}>{statusLabels[item.status] ?? 'Received'}</Text></View>
      <Text style={styles.date}>Submitted {new Date(item.created_at).toLocaleString()}</Text>
      {item.reviewed_at ? <Text style={styles.date}>Last updated {new Date(item.reviewed_at).toLocaleString()}</Text> : null}
    </View>)}
    {!query.isLoading && !query.isError && !query.data?.items.length ? <View style={styles.state}><Ionicons name="document-text-outline" size={28} color={datingColors.textSecondary} /><Text style={styles.reason}>No reports submitted</Text><Text style={styles.muted}>Reports you submit will appear here.</Text></View> : null}
  </ScrollView>;
}
const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: datingColors.background },
  content: { padding: datingSpacing.lg, gap: 12 },
  title: { color: datingColors.text, fontSize: 28, fontWeight: '900' },
  subtitle: { color: datingColors.textSecondary, fontSize: 13, lineHeight: 19, marginBottom: 6 },
  card: { backgroundColor: datingColors.surface, borderWidth: 1, borderColor: datingColors.border, borderRadius: datingRadii.lg, padding: 15, gap: 8 },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  reason: { color: datingColors.text, fontSize: 14, fontWeight: '800' },
  status: { color: datingColors.primary, fontSize: 11, fontWeight: '800' },
  date: { color: datingColors.textSecondary, fontSize: 11 },
  state: { alignItems: 'center', justifyContent: 'center', gap: 10, padding: 24 },
  muted: { color: datingColors.textSecondary, fontSize: 12, textAlign: 'center', lineHeight: 18 },
  link: { color: datingColors.primary, fontWeight: '800' },
});