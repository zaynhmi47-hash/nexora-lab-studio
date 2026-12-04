import { useMemo } from 'react';
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router, Stack } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useDatingApi, type DatingNotification } from '@/src/api/provider';
import { datingColors, datingRadii, datingSpacing } from '@/src/ui/tokens';

function notificationDestination(item: DatingNotification): string | null {
  const data = item.data ?? {};
  const conversationId = typeof data.conversationId === 'string' ? data.conversationId
    : typeof data.conversation_id === 'string' ? data.conversation_id : null;
  if (item.type === 'message' && conversationId) return `/(app)/chat/${conversationId}`;
  if (item.type === 'match') return '/(app)/matches';
  if (item.type === 'social' || typeof data.momentId === 'string' || typeof data.moment_id === 'string') return '/(app)/moments';
  if (item.type === 'date_plan' || typeof data.date_plan_id === 'string' || typeof data.datePlanId === 'string') return '/(app)/date-planner';
  if (item.type === 'safety') return '/(app)/account-security';
  return null;
}

export default function NotificationsScreen() {
  const api = useDatingApi();
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['dating', 'notifications'], queryFn: () => api.getNotifications() });
  const markRead = useMutation({
    mutationFn: (notificationId: string) => api.markNotificationsRead(notificationId),
    onMutate: async (notificationId) => {
      await client.cancelQueries({ queryKey: ['dating', 'notifications'] });
      const previous = client.getQueryData<{ items: DatingNotification[]; unreadCount: number }>(['dating', 'notifications']);
      if (previous) client.setQueryData(['dating', 'notifications'], {
        ...previous,
        unreadCount: Math.max(0, previous.unreadCount - (previous.items.some(item => item.id === notificationId && !item.readAt) ? 1 : 0)),
        items: previous.items.map(item => item.id === notificationId && !item.readAt ? { ...item, readAt: new Date().toISOString() } : item),
      });
      return { previous };
    },
    onError: (_error, _id, context) => {
      if (context?.previous) client.setQueryData(['dating', 'notifications'], context.previous);
    },
    onSettled: () => client.invalidateQueries({ queryKey: ['dating', 'notifications'] }),
  });

  const openNotification = (item: DatingNotification) => {
    if (!item.readAt) markRead.mutate(item.id);
    const destination = notificationDestination(item);
    if (destination) router.push(destination as never);
  };

  const unreadCount = query.data?.unreadCount ?? 0;
  const ordered = useMemo(() => query.data?.items ?? [], [query.data?.items]);

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.container}
      refreshControl={<RefreshControl refreshing={query.isRefetching} onRefresh={() => void query.refetch()} tintColor={datingColors.primary} />}>
      <Stack.Screen options={{ title: 'Notifications' }} />
      <View style={styles.header}>
        <View><Text style={styles.title}>Notifications</Text><Text style={styles.subtitle}>{unreadCount} unread</Text></View>
        {unreadCount > 0 ? <Pressable accessibilityRole="button" accessibilityLabel="Mark all notifications as read" onPress={() => api.markNotificationsRead().then(() => client.invalidateQueries({ queryKey: ['dating', 'notifications'] }))} style={styles.markAll}><Text style={styles.markAllText}>Mark all read</Text></Pressable> : null}
      </View>
      {query.isLoading ? <View style={styles.state}><ActivityIndicator color={datingColors.primary} /><Text style={styles.muted}>Loading notifications…</Text></View> : null}
      {query.isError ? <View style={styles.state}><Text style={styles.muted}>Notifications could not be loaded.</Text><Pressable onPress={() => void query.refetch()}><Text style={styles.link}>Try again</Text></Pressable></View> : null}
      {ordered.map(item => {
        const destination = notificationDestination(item);
        return <Pressable key={item.id} accessibilityRole="button" accessibilityLabel={`${item.title}. ${item.readAt ? 'Read' : 'Unread'}`}
          onPress={() => openNotification(item)} style={[styles.card, !item.readAt && styles.unread]}>
          <View style={styles.row}><Text style={styles.itemTitle}>{item.title}</Text>{!item.readAt ? <Text style={styles.badge}>NEW</Text> : null}</View>
          <Text style={styles.body}>{item.body}</Text>
          <View style={styles.footer}><Text style={styles.meta}>{new Date(item.createdAt).toLocaleString()}</Text><Text style={styles.link}>{destination ? 'Open' : item.readAt ? 'Read' : 'Mark read'}</Text></View>
        </Pressable>;
      })}
      {!query.isLoading && !query.isError && !ordered.length ? <View style={styles.state}><Ionicons name="notifications-off-outline" size={26} color={datingColors.textSecondary} /><Text style={styles.muted}>No notifications yet.</Text></View> : null}
    </ScrollView>
  );
}
const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: datingColors.background },
  container: { flexGrow: 1, padding: datingSpacing.lg, gap: 12 },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginBottom: 8 },
  title: { color: datingColors.text, fontSize: 30, fontWeight: '900' },
  subtitle: { color: datingColors.textSecondary, marginTop: 3 },
  markAll: { borderWidth: 1, borderColor: datingColors.border, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 9 },
  markAllText: { color: datingColors.primary, fontWeight: '800', fontSize: 12 },
  card: { borderWidth: 1, borderColor: datingColors.border, borderRadius: datingRadii.lg, padding: 16, gap: 8, backgroundColor: datingColors.surface },
  unread: { borderColor: datingColors.primary, backgroundColor: datingColors.surfaceMuted },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  itemTitle: { color: datingColors.text, fontWeight: '800', flex: 1 },
  badge: { color: datingColors.primary, fontSize: 10, fontWeight: '900' },
  body: { color: datingColors.textSecondary, lineHeight: 19, fontSize: 13 },
  footer: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  meta: { color: datingColors.textSecondary, fontSize: 10, flex: 1 },
  link: { color: datingColors.primary, fontWeight: '800', fontSize: 12 },
  state: { alignItems: 'center', justifyContent: 'center', gap: 10, padding: 24 },
  muted: { color: datingColors.textSecondary, fontSize: 13 },
});