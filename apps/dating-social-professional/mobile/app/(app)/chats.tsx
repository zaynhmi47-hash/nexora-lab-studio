import { useMemo, useState } from 'react';
import { Alert, Image, Pressable, RefreshControl, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { router } from 'expo-router';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useDatingApi } from '@/src/api/provider';
import { datingColors, datingRadii, datingShadows, datingSpacing } from '@/src/ui/tokens';

export default function ChatsScreen() {
  const api = useDatingApi();
  const [search, setSearch] = useState('');
  const [unreadOnly, setUnreadOnly] = useState(false);
  const inbox = useQuery({
    queryKey: ['dating', 'conversation-inbox'],
    queryFn: () => api.getConversationInbox(),
    refetchInterval: 5_000,
  });
  type ConversationItem = NonNullable<typeof inbox.data>['items'][number];
  const open = useMutation({
    // Resolve the active relationship cycle on the server; never reuse a cached conversation ID after rematch.
    mutationFn: (item: ConversationItem) => api.createConversation(item.id),
    onSuccess: (conversation) => router.push(`/chat/${conversation.id}`),
    onError: (error) => Alert.alert('Chat', error instanceof Error ? error.message : 'Tidak dapat membuka percakapan.'),
  });
  const items = useMemo(() => {
    const normalized = search.trim().toLocaleLowerCase();
    return (inbox.data?.items ?? []).filter((item) => {
      if (unreadOnly && item.unreadCount < 1) return false;
      if (!normalized) return true;
      const name = item.counterpart?.displayName ?? '';
      const preview = item.lastMessage?.body ?? '';
      return name.toLocaleLowerCase().includes(normalized) || preview.toLocaleLowerCase().includes(normalized);
    });
  }, [inbox.data?.items, search, unreadOnly]);

  return (
    <ScrollView
      style={styles.screen}
      contentContainerStyle={styles.content}
      keyboardShouldPersistTaps="handled"
      refreshControl={<RefreshControl refreshing={inbox.isFetching && !inbox.isLoading} onRefresh={() => void inbox.refetch()} tintColor={datingColors.primary} />}
    >
      <View style={styles.header}>
        <Text style={styles.eyebrow}>STAY CONNECTED</Text>
        <Text style={styles.title}>Chats</Text>
        <Text style={styles.subtitle}>Percakapan aktif dari koneksi yang masih terhubung.</Text>
      </View>

      <View style={styles.searchBox}>
        <Text style={styles.searchIcon}>⌕</Text>
        <TextInput
          value={search}
          onChangeText={setSearch}
          placeholder="Cari nama atau isi pesan"
          placeholderTextColor={datingColors.textSecondary}
          returnKeyType="search"
          style={styles.searchInput}
          accessibilityLabel="Cari percakapan"
        />
        {search ? <Pressable accessibilityRole="button" onPress={() => setSearch('')} hitSlop={8}><Text style={styles.clearSearch}>Hapus</Text></Pressable> : null}
      </View>

      <View style={styles.filterRow}>
        <Pressable accessibilityRole="button" accessibilityState={{ selected: !unreadOnly }} onPress={() => setUnreadOnly(false)} style={[styles.filterChip, !unreadOnly && styles.filterChipActive]}>
          <Text style={[styles.filterText, !unreadOnly && styles.filterTextActive]}>Semua</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityState={{ selected: unreadOnly }} onPress={() => setUnreadOnly((value) => !value)} style={[styles.filterChip, unreadOnly && styles.filterChipActive]}>
          <Text style={[styles.filterText, unreadOnly && styles.filterTextActive]}>Belum dibaca</Text>
        </Pressable>
        <Text style={styles.resultCount}>{items.length} percakapan</Text>
      </View>

      {inbox.isLoading ? <View style={styles.emptyCard}><Text style={styles.emptyTitle}>Memuat percakapan…</Text></View> : null}
      {inbox.isError ? <View style={styles.emptyCard}><Text style={styles.emptyTitle}>Percakapan belum dapat dimuat</Text><Text style={styles.emptyText}>Periksa koneksi lalu coba lagi.</Text><Pressable accessibilityRole="button" style={styles.primaryButton} onPress={() => void inbox.refetch()}><Text style={styles.primaryButtonText}>Coba lagi</Text></Pressable></View> : null}
      {!inbox.isLoading && !inbox.isError && items.length === 0 ? (
        <View style={styles.emptyCard}>
          <View style={styles.emptyIcon}><Text style={styles.emptyBubble}>✉</Text></View>
          <Text style={styles.emptyTitle}>{search || unreadOnly ? 'Tidak ada hasil' : 'Belum ada percakapan'}</Text>
          <Text style={styles.emptyText}>{search || unreadOnly ? 'Ubah kata pencarian atau filter untuk melihat percakapan lain.' : 'Setelah match dan percakapan dimulai, percakapan aktif akan muncul di sini.'}</Text>
          {search || unreadOnly ? <Pressable accessibilityRole="button" style={styles.primaryButton} onPress={() => { setSearch(''); setUnreadOnly(false); }}><Text style={styles.primaryButtonText}>Hapus filter</Text></Pressable> : <Pressable accessibilityRole="button" style={styles.primaryButton} onPress={() => router.push('/discover')}><Text style={styles.primaryButtonText}>Temukan koneksi</Text></Pressable>}
        </View>
      ) : null}

      {items.map((item) => (
        <Pressable
          key={item.conversationId}
          accessibilityRole="button"
          disabled={open.isPending}
          onPress={() => open.mutate(item)}
          style={styles.chatRow}
        >
          {item.counterpart?.photoUrl
            ? <Image source={{ uri: item.counterpart.photoUrl }} style={styles.avatar} />
            : <View style={styles.avatarPlaceholder}><Text style={styles.avatarInitial}>{(item.counterpart?.displayName ?? '?').slice(0, 1).toUpperCase()}</Text></View>}
          <View style={styles.chatCopy}>
            <View style={styles.nameLine}>
              <Text style={styles.name} numberOfLines={1}>{item.counterpart?.displayName ?? 'Your match'}</Text>
              {item.lastMessage ? <Text style={styles.time}>{new Date(item.lastMessage.createdAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</Text> : null}
            </View>
            <View style={styles.previewLine}>
              <Text style={styles.preview} numberOfLines={1}>{item.lastMessage?.body ?? 'Kirim sapaan pertamamu ✨'}</Text>
              {item.unreadCount > 0 ? <View style={styles.unread}><Text style={styles.unreadText}>{item.unreadCount > 99 ? '99+' : item.unreadCount}</Text></View> : null}
            </View>
          </View>
        </Pressable>
      ))}
      {open.isPending ? <Text style={styles.pending}>Membuka percakapan…</Text> : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: datingColors.background },
  content: { padding: datingSpacing.lg, paddingBottom: 36, gap: datingSpacing.md },
  header: { paddingTop: 6, gap: 4 },
  eyebrow: { color: '#8B7A98', fontSize: 9, fontWeight: '900', letterSpacing: 1.5 },
  title: { color: datingColors.text, fontSize: 30, fontWeight: '900', letterSpacing: -0.8 },
  subtitle: { color: datingColors.textSecondary, fontSize: 13, lineHeight: 19 },
  searchBox: { flexDirection: 'row', alignItems: 'center', gap: 10, borderRadius: datingRadii.pill, paddingHorizontal: 15, paddingVertical: 7, backgroundColor: datingColors.surface, borderWidth: 1, borderColor: datingColors.border },
  searchIcon: { color: datingColors.primary, fontSize: 21 },
  searchInput: { flex: 1, minHeight: 36, color: datingColors.text, fontSize: 12, paddingVertical: 4 },
  clearSearch: { color: datingColors.primary, fontSize: 11, fontWeight: '800' },
  filterRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  filterChip: { borderRadius: datingRadii.pill, paddingHorizontal: 13, paddingVertical: 8, backgroundColor: datingColors.surface, borderWidth: 1, borderColor: datingColors.border },
  filterChipActive: { backgroundColor: datingColors.primary, borderColor: datingColors.primary },
  filterText: { color: datingColors.textSecondary, fontSize: 10, fontWeight: '700' },
  filterTextActive: { color: datingColors.white },
  resultCount: { color: datingColors.textSecondary, fontSize: 10, marginLeft: 'auto' },
  chatRow: { flexDirection: 'row', alignItems: 'center', gap: 13, padding: 13, backgroundColor: datingColors.surface, borderRadius: datingRadii.lg, borderWidth: 1, borderColor: datingColors.border, ...datingShadows.card },
  avatar: { width: 58, height: 58, borderRadius: 20, backgroundColor: datingColors.surfaceMuted },
  avatarPlaceholder: { width: 58, height: 58, borderRadius: 20, backgroundColor: datingColors.accentSoft, alignItems: 'center', justifyContent: 'center' },
  avatarInitial: { color: datingColors.primary, fontSize: 21, fontWeight: '900' },
  chatCopy: { flex: 1, gap: 6 },
  nameLine: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  name: { color: datingColors.text, fontSize: 14, fontWeight: '900', flex: 1 },
  time: { color: datingColors.textSecondary, fontSize: 10 },
  previewLine: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  preview: { color: datingColors.textSecondary, fontSize: 12, flex: 1 },
  unread: { minWidth: 20, height: 20, borderRadius: 10, paddingHorizontal: 5, backgroundColor: datingColors.accent, alignItems: 'center', justifyContent: 'center' },
  unreadText: { color: datingColors.white, fontSize: 10, fontWeight: '900' },
  emptyCard: { alignItems: 'center', padding: 24, borderRadius: datingRadii.xl, backgroundColor: datingColors.surface, borderWidth: 1, borderColor: datingColors.border, gap: 12, ...datingShadows.card },
  emptyIcon: { width: 68, height: 68, borderRadius: 34, backgroundColor: datingColors.accentSoft, alignItems: 'center', justifyContent: 'center' },
  emptyBubble: { color: datingColors.primary, fontSize: 30 },
  emptyTitle: { color: datingColors.text, fontSize: 17, fontWeight: '900', textAlign: 'center' },
  emptyText: { color: datingColors.textSecondary, fontSize: 12, lineHeight: 18, textAlign: 'center' },
  primaryButton: { backgroundColor: datingColors.primary, borderRadius: datingRadii.pill, paddingHorizontal: 20, paddingVertical: 12, marginTop: 4 },
  primaryButtonText: { color: datingColors.white, fontWeight: '800', fontSize: 12 },
  pending: { color: datingColors.textSecondary, textAlign: 'center', fontSize: 11 },
});
