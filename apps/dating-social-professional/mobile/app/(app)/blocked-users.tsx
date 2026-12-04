import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Stack } from 'expo-router';
import { ActivityIndicator, Alert, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useDatingApi } from '@/src/api/provider';
import { datingColors, datingRadii, datingSpacing } from '@/src/ui/tokens';

export default function BlockedUsersScreen() {
  const api = useDatingApi();
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['dating', 'blocked-users'], queryFn: () => api.getBlockedUsers() });
  const unblock = useMutation({
    mutationFn: (userId: string) => api.unblockUser(userId),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ['dating', 'blocked-users'] });
      void client.invalidateQueries({ queryKey: ['dating', 'discovery'] });
      void client.invalidateQueries({ queryKey: ['dating', 'matches'] });
    },
    onError: () => Alert.alert('Blocked accounts', 'The account could not be unblocked. Try again.'),
  });
  return <ScrollView style={styles.screen} contentContainerStyle={styles.content}
    refreshControl={<RefreshControl refreshing={query.isRefetching} onRefresh={() => void query.refetch()} tintColor={datingColors.primary} />}>
    <Stack.Screen options={{ title: 'Blocked accounts' }} />
    <Text style={styles.title}>Blocked accounts</Text>
    <Text style={styles.subtitle}>Blocked accounts cannot contact you or appear in your Discovery results while the block is active.</Text>
    {query.isLoading ? <View style={styles.state}><ActivityIndicator color={datingColors.primary} /><Text style={styles.muted}>Loading…</Text></View> : null}
    {query.isError ? <View style={styles.state}><Text style={styles.muted}>Blocked accounts could not be loaded.</Text><Pressable onPress={() => void query.refetch()}><Text style={styles.link}>Try again</Text></Pressable></View> : null}
    {query.data?.items.map(item => <View key={item.user_id} style={styles.card}>
      <View style={styles.person}><Ionicons name="person-circle-outline" size={34} color={datingColors.textSecondary} /><View style={styles.personCopy}><Text style={styles.name}>{item.display_name || 'Nexora member'}</Text><Text style={styles.date}>Blocked {new Date(item.blocked_at).toLocaleDateString()}</Text></View></View>
      <Pressable disabled={unblock.isPending} onPress={() => Alert.alert('Unblock account?', `Allow ${item.display_name || 'this account'} to interact with you again?`, [{ text: 'Cancel', style: 'cancel' }, { text: 'Unblock', onPress: () => unblock.mutate(item.user_id) }])} style={styles.button}><Text style={styles.buttonText}>Unblock</Text></Pressable>
    </View>)}
    {!query.isLoading && !query.isError && !query.data?.items.length ? <View style={styles.state}><Ionicons name="shield-checkmark-outline" size={28} color={datingColors.success} /><Text style={styles.name}>No blocked accounts</Text><Text style={styles.muted}>Accounts you block will appear here.</Text></View> : null}
  </ScrollView>;
}
const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: datingColors.background },
  content: { padding: datingSpacing.lg, gap: 12 },
  title: { color: datingColors.text, fontSize: 28, fontWeight: '900' },
  subtitle: { color: datingColors.textSecondary, fontSize: 13, lineHeight: 19, marginBottom: 6 },
  card: { backgroundColor: datingColors.surface, borderWidth: 1, borderColor: datingColors.border, borderRadius: datingRadii.lg, padding: 14, gap: 12 },
  person: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  personCopy: { flex: 1, gap: 3 },
  name: { color: datingColors.text, fontWeight: '800', fontSize: 14 },
  date: { color: datingColors.textSecondary, fontSize: 11 },
  button: { alignSelf: 'flex-start', borderWidth: 1, borderColor: datingColors.border, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 9 },
  buttonText: { color: datingColors.primary, fontWeight: '800', fontSize: 12 },
  state: { alignItems: 'center', justifyContent: 'center', gap: 10, padding: 24 },
  muted: { color: datingColors.textSecondary, fontSize: 12, textAlign: 'center' },
  link: { color: datingColors.primary, fontWeight: '800' },
});