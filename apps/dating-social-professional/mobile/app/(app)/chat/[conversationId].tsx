import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, AppState, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useDatingApi } from '@/src/api/provider';
import { clearMessageDraft, loadMessageDraft, saveMessageDraft } from '@/src/chat/message-outbox';
import { useDatingRealtime } from '@/src/chat/realtime';
import { getPresenceSessionId } from '@/src/chat/presence-session';

function createClientMessageId() {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (character) => {
    const random = Math.floor(Math.random() * 16);
    const value = character === 'x' ? random : (random & 0x3) | 0x8;
    return value.toString(16);
  });
}

export default function ChatScreen() {
  const { conversationId } = useLocalSearchParams<{ conversationId: string }>();
  const api = useDatingApi();
  const client = useQueryClient();
  const [body, setBody] = useState('');
  const pendingSendKey = useRef<string | null>(null);
  const draftWriteQueue = useRef<Promise<void>>(Promise.resolve());
  const sendStarting = useRef(false);
  const autoRestoredAttempt = useRef<string | null>(null);
  const [draftHydrated, setDraftHydrated] = useState(false);
  const [draftStorageError, setDraftStorageError] = useState(false);
  const [pendingOutbox, setPendingOutbox] = useState(false);
  const [remoteTyping, setRemoteTyping] = useState(false);
  const [counterpartOnline, setCounterpartOnline] = useState(false);
  const counterpartPresenceTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    let active = true;
    setDraftHydrated(false);
    setDraftStorageError(false);
    setPendingOutbox(false);
    pendingSendKey.current = null;
    setBody('');
    loadMessageDraft(conversationId).then((draft) => {
      if (!active) return;
      if (draft) {
        setBody(draft.body);
        pendingSendKey.current = draft.clientMessageId;
        setPendingOutbox(Boolean(draft.clientMessageId));
      }
      setDraftHydrated(true);
    }).catch(() => {
      if (!active) return;
      setDraftStorageError(true);
      setDraftHydrated(true);
    });
    return () => { active = false; };
  }, [conversationId]);
  const persistDraft = (nextBody: string, clientMessageId: string | null) => {
    const write = draftWriteQueue.current.then(() => saveMessageDraft(conversationId, nextBody, clientMessageId));
    draftWriteQueue.current = write.catch(() => undefined);
    return write;
  };
  useEffect(() => {
    if (!draftHydrated) return;
    const timer = setTimeout(() => {
      void (body || pendingSendKey.current ? persistDraft(body, pendingSendKey.current) : clearMessageDraft(conversationId)).then(() => setDraftStorageError(false)).catch(() => setDraftStorageError(true));
    }, 350);
    return () => clearTimeout(timer);
  }, [body, conversationId, draftHydrated, pendingOutbox]);
  const [readSyncError, setReadSyncError] = useState(false);
  const [olderMessages, setOlderMessages] = useState<import('@/src/api/provider').DatingMessage[]>([]);
  const [nextBefore, setNextBefore] = useState<string | null>(null);
  const cursorInitialized = useRef(false);
  const nearBottom = useRef(true);
  const scrollRef = useRef<ScrollView>(null);
  const detail = useQuery({ queryKey: ['dating', 'conversation', conversationId], queryFn: () => api.getConversation(conversationId), enabled: Boolean(conversationId), refetchInterval: (query) => query.state.status === 'error' || query.state.data?.active === false ? false : 5000 });
  const safety = useMutation({ mutationFn: async (action: 'unmatch' | 'block' | 'report') => {
    if (action === 'unmatch') return api.unmatch(detail.data?.matchId ?? '');
    if (action === 'block') return api.blockConversation(conversationId);
    return api.reportConversation(conversationId, 'other', 'Reported from chat.');
  }, onSuccess: (_, action) => {
    client.invalidateQueries({ queryKey: ['dating', 'matches'] });
    if (action === 'report') client.invalidateQueries({ queryKey: ['dating', 'my-reports'] });
    if (action !== 'report') {
      pendingSendKey.current = null;
      setPendingOutbox(false);
      setBody('');
      void clearMessageDraft(conversationId).catch(() => setDraftStorageError(true));
      client.invalidateQueries({ queryKey: ['dating', 'conversation', conversationId] });
      Alert.alert('Chat', action === 'unmatch' ? 'The match has been removed.' : 'The conversation has been blocked.', [{ text: 'OK', onPress: () => router.back() }]);
    } else Alert.alert('Chat', 'Report submitted.');
  }, onError: (error) => Alert.alert('Chat safety', error instanceof Error ? error.message : 'Tindakan tidak dapat diproses.') });
  const openSafety = () => Alert.alert('Chat safety', 'Choose an action', [
    { text: 'Cancel', style: 'cancel' },
    { text: 'Report', onPress: () => safety.mutate('report') },
    { text: 'Block', style: 'destructive', onPress: () => safety.mutate('block') },
    { text: 'Unmatch', style: 'destructive', onPress: () => safety.mutate('unmatch') },
  ]);
  const realtime = useDatingRealtime(conversationId, useCallback((event) => {
    if (event.type === 'message.created') {
      client.setQueryData<{ items: import('@/src/api/provider').DatingMessage[]; next_before: string | null }>(
        ['dating', 'messages', conversationId],
        (current) => {
          if (!current) return current;
          const byId = new Map(current.items.map((item) => [item.id, item]));
          byId.set(event.message.id, event.message);
          return { ...current, items: Array.from(byId.values()).sort((a, b) => a.createdAt.localeCompare(b.createdAt)) };
        },
      );
      void client.invalidateQueries({ queryKey: ['dating', 'conversation-inbox'] });
      void client.invalidateQueries({ queryKey: ['dating', 'matches'] });
    } else if (event.type === 'receipt.read' && event.readerId === detail.data?.counterpartUserId) {
      const readAt = new Date().toISOString();
      client.setQueryData<{ items: import('@/src/api/provider').DatingMessage[]; next_before: string | null }>(
        ['dating', 'messages', conversationId],
        (current) => current ? { ...current, items: current.items.map((message) => message.senderId !== detail.data?.counterpartUserId ? { ...message, readAt: message.readAt ?? readAt } : message) } : current,
      );
    } else if (event.type === 'typing' && event.userId === detail.data?.counterpartUserId) {
      setRemoteTyping(event.active);
    } else if (event.type === 'presence' && event.userId === detail.data?.counterpartUserId) {
      if (counterpartPresenceTimer.current) clearTimeout(counterpartPresenceTimer.current);
      setCounterpartOnline(event.online);
      if (event.online) {
        counterpartPresenceTimer.current = setTimeout(() => setCounterpartOnline(false), 55_000);
      }
    }
  }, [client, conversationId, detail.data?.counterpartUserId]));
  useEffect(() => () => {
    if (counterpartPresenceTimer.current) clearTimeout(counterpartPresenceTimer.current);
  }, [conversationId]);
  useEffect(() => {
    if (!realtime.connected) return;
    void client.invalidateQueries({ queryKey: ['dating', 'messages', conversationId] });
    void client.invalidateQueries({ queryKey: ['dating', 'conversation-inbox'] });
    void client.invalidateQueries({ queryKey: ['dating', 'matches'] });
  }, [realtime.connected, client, conversationId]);
  const query = useQuery({ queryKey: ['dating', 'messages', conversationId], queryFn: () => api.getMessages(conversationId, { limit: 50 }), enabled: Boolean(conversationId) && detail.isSuccess && detail.data.active, refetchInterval: () => detail.isSuccess && detail.data.active && !realtime.connected ? 5000 : false });
  useEffect(() => {
    if (!conversationId) return;
    setOlderMessages([]);
    setNextBefore(null);
    cursorInitialized.current = false;
    nearBottom.current = true;
  }, [conversationId]);
  useEffect(() => {
    // Initialize once: polling refreshes the newest page but must not rewind
    // the cursor after the user has loaded older history pages.
    if (!query.data || cursorInitialized.current) return;
    setNextBefore(query.data.next_before);
    cursorInitialized.current = true;
  }, [query.data]);
  const loadOlder = useMutation({
    mutationFn: () => api.getMessages(conversationId, { before: nextBefore ?? undefined, limit: 50 }),
    onSuccess: (result) => {
      setOlderMessages((current) => {
        const byId = new Map([...result.items, ...current].map((message) => [message.id, message]));
        return Array.from(byId.values()).sort((a, b) => a.createdAt.localeCompare(b.createdAt));
      });
      setNextBefore(result.next_before);
    },
  });
  useEffect(() => {
    const hasUnreadIncoming = query.data?.items.some((message) => message.senderId !== detail.data?.counterpartUserId && !message.readAt);
    if (!conversationId || !detail.isSuccess || !detail.data.active || !query.data || !hasUnreadIncoming) return;
    let cancelled = false;
    void api.markConversationRead(conversationId).then(() => {
      if (cancelled) return;
      setReadSyncError(false);
      const readAt = new Date().toISOString();
      client.setQueryData<{ items: import('@/src/api/provider').DatingMessage[]; next_before: string | null }>(
        ['dating', 'messages', conversationId],
        (current) => current ? { ...current, items: current.items.map((message) => message.senderId === detail.data.counterpartUserId ? { ...message, readAt: message.readAt ?? readAt } : message) } : current,
      );
      client.setQueryData<{ items: Array<{ conversationId: string; unreadCount: number }> }>(
        ['dating', 'conversation-inbox'],
        (current) => current ? {
          ...current,
          items: current.items.map((item) => item.conversationId === conversationId ? { ...item, unreadCount: 0 } : item),
        } : current,
      );
      void client.invalidateQueries({ queryKey: ['dating', 'conversation-inbox'] });
      void client.invalidateQueries({ queryKey: ['dating', 'matches'] });
    }).catch(() => {
      if (!cancelled) setReadSyncError(true);
    });
    return () => { cancelled = true; };
  }, [conversationId, api, client, query.dataUpdatedAt, detail.data?.counterpartUserId]);
  useFocusEffect(
    useCallback(() => {
      if (!conversationId || !detail.isSuccess || !detail.data.active) return undefined;
      let cancelled = false;
      let sessionId: string | null = null;
      const sessionPromise = getPresenceSessionId(conversationId);
      const refreshPresence = async () => {
        try {
          const resolvedSessionId = await sessionPromise;
          if (cancelled) return;
          sessionId = resolvedSessionId;
          await api.setConversationPresence(conversationId, resolvedSessionId);
        } catch {
          // Presence is best-effort; message delivery remains independent.
        }
      };
      void refreshPresence();
      const heartbeat = setInterval(() => { void refreshPresence(); }, 25_000);
      return () => {
        cancelled = true;
        clearInterval(heartbeat);
        const clear = (resolvedSessionId: string) => {
          void api.clearConversationPresence(conversationId, resolvedSessionId).catch(() => undefined);
        };
        if (sessionId) clear(sessionId);
        else void sessionPromise.then(clear).catch(() => undefined);
      };
    }, [api, conversationId, detail.isSuccess, detail.data?.active]),
  );
  const send = useMutation({
    mutationFn: (payload: { body: string; clientMessageId: string }) => api.sendMessage(conversationId, payload.body, payload.clientMessageId),
    onSuccess: () => {
      pendingSendKey.current = null;
      setPendingOutbox(false);
      setBody('');
      void clearMessageDraft(conversationId).catch(() => setDraftStorageError(true));
      client.invalidateQueries({ queryKey: ['dating', 'messages', conversationId] });
      client.invalidateQueries({ queryKey: ['dating', 'conversation-inbox'] });
      client.invalidateQueries({ queryKey: ['dating', 'matches'] });
      requestAnimationFrame(() => scrollRef.current?.scrollToEnd({ animated: true }));
    },
  });
  const submitMessage = async () => {
    const normalized = body.trim();
    if (!normalized || send.isPending || sendStarting.current || !draftHydrated) return;
    const clientMessageId = pendingSendKey.current ?? createClientMessageId();
    pendingSendKey.current = clientMessageId;
    autoRestoredAttempt.current = clientMessageId;
    sendStarting.current = true;
    setDraftStorageError(false);
    try {
      await persistDraft(normalized, clientMessageId);
      setPendingOutbox(true);
      send.mutate({ body: normalized, clientMessageId });
    } catch {
      setDraftStorageError(true);
    } finally {
      sendStarting.current = false;
    }
  };
  useEffect(() => {
    const clientMessageId = pendingSendKey.current;
    if (!pendingOutbox || !draftHydrated || !detail.isSuccess || !detail.data.active || !body.trim() || !clientMessageId || send.isPending || autoRestoredAttempt.current === clientMessageId) return;
    autoRestoredAttempt.current = clientMessageId;
    send.mutate({ body: body.trim(), clientMessageId });
  }, [pendingOutbox, draftHydrated, detail.isSuccess, detail.data?.active, body, send.isPending]);
  useEffect(() => {
    if (!pendingOutbox || !draftHydrated || !detail.isSuccess || !detail.data.active || !body.trim() || !pendingSendKey.current) return;
    const subscription = AppState.addEventListener('change', (state) => {
      if (state !== 'active' || send.isPending || sendStarting.current) return;
      sendStarting.current = true;
      send.mutate({ body: body.trim(), clientMessageId: pendingSendKey.current! });
      sendStarting.current = false;
    });
    return () => subscription.remove();
  }, [pendingOutbox, draftHydrated, detail.isSuccess, detail.data?.active, body, send.isPending]);
  const retryMessages = () => { void query.refetch(); };
  const retryConversation = () => { void detail.refetch(); };
  const canSend = Boolean(body.trim()) && body.trim().length <= 4000 && !send.isPending && !sendStarting.current && draftHydrated && !pendingOutbox && detail.isSuccess && detail.data.active;

  return <KeyboardAvoidingView style={styles.container} behavior={Platform.OS === 'ios' ? 'padding' : undefined} keyboardVerticalOffset={Platform.OS === 'ios' ? 12 : 0}>
    <View style={styles.header}>
      <View>
        <Text style={styles.title}>{detail.data?.counterpart.displayName ?? "Chat"}</Text>
        <Text style={styles.subtitle}>{counterpartOnline ? 'Online' : detail.data?.counterpart.age ? `${detail.data.counterpart.age} years old` : "Nexora Dating"}{realtime.connected ? ' · Realtime' : ' · Reconnecting'}</Text>
      </View>
      <Pressable onPress={openSafety} disabled={safety.isPending || !detail.data} style={styles.safety}><Text>•••</Text></Pressable>
    </View>
    {detail.isLoading ? <View style={styles.state}><Text>Loading conversation…</Text></View> :
      detail.isError || !detail.data ? <View style={styles.state}><Text>Could not load this conversation.</Text><Pressable onPress={retryConversation} style={styles.retry}><Text>Retry</Text></Pressable></View> :
      <ScrollView
        ref={scrollRef}
        style={styles.messages}
        contentContainerStyle={styles.messageList}
        maintainVisibleContentPosition={{ minIndexForVisible: 1 }}
        onScroll={(event) => {
          const { contentOffset, contentSize, layoutMeasurement } = event.nativeEvent;
          nearBottom.current = contentSize.height - layoutMeasurement.height - contentOffset.y < 100;
        }}
        scrollEventThrottle={100}
        onContentSizeChange={() => {
          if (nearBottom.current) scrollRef.current?.scrollToEnd({ animated: true });
        }}
      >
        {query.isLoading ? <View style={styles.state}><Text>Loading messages…</Text></View> :
          query.isError ? <View style={styles.state}><Text>Could not load messages.</Text><Pressable onPress={retryMessages} style={styles.retry}><Text>Retry</Text></Pressable></View> :
          <>
            {nextBefore && <Pressable disabled={loadOlder.isPending} onPress={() => loadOlder.mutate()} style={styles.loadOlder}><Text>{loadOlder.isPending ? 'Loading…' : 'Load older messages'}</Text></Pressable>}
            {[...olderMessages, ...(query.data?.items ?? [])].map((message) => <View key={message.id} style={[styles.message, message.senderId === detail.data.counterpartUserId ? styles.received : styles.sent]}><Text>{message.body}</Text><Text style={styles.meta}>{new Date(message.createdAt).toLocaleTimeString()}</Text></View>)}
            {!olderMessages.length && !query.data?.items.length && <View style={styles.state}><Text>No messages yet. Start the conversation.</Text></View>}
            {loadOlder.isError && <View style={styles.errorBanner}><Text>Could not load older messages.</Text></View>}
          </>}
      </ScrollView>}
    {remoteTyping && <View style={styles.errorBanner}><Text>{detail.data?.counterpart.displayName ?? 'They'} are typing…</Text></View>}
    {readSyncError && <View style={styles.errorBanner}><Text>Read status could not be synchronized. It will retry when new messages arrive.</Text><Pressable onPress={() => void api.markConversationRead(conversationId).then(() => { setReadSyncError(false); void client.invalidateQueries({ queryKey: ['dating', 'messages', conversationId] }); void client.invalidateQueries({ queryKey: ['dating', 'matches'] }); }).catch(() => setReadSyncError(true))}><Text>Retry read status</Text></Pressable></View>}
    {draftStorageError && <View style={styles.errorBanner}><Text>Secure local draft storage is unavailable. Try again before sending so retry safety is preserved.</Text><Pressable onPress={() => { void persistDraft(body, pendingSendKey.current).then(() => setDraftStorageError(false)).catch(() => setDraftStorageError(true)); }}><Text>Retry saving draft</Text></Pressable></View>}
    {!draftHydrated && <View style={styles.errorBanner}><Text>Restoring your saved draft…</Text></View>}
    {pendingOutbox && !send.isPending && !send.isError && <View style={styles.errorBanner}><Text>Unsent message saved on this device. It will be retried when the app returns to the foreground.</Text><Pressable onPress={submitMessage}><Text>Send pending message</Text></Pressable></View>}
    {send.isError && <View style={styles.errorBanner}><Text>Message failed to send. Check your connection and try again.</Text><Pressable disabled={send.isPending} onPress={submitMessage}><Text>Retry sending</Text></Pressable><Pressable onPress={() => { pendingSendKey.current = null; autoRestoredAttempt.current = null; setPendingOutbox(false); send.reset(); void persistDraft(body, null).catch(() => setDraftStorageError(true)); }}><Text>Edit message</Text></Pressable></View>}
    <View style={styles.composer}>
      <View style={styles.inputWrap}>
        <TextInput style={styles.input} value={body} onChangeText={(value) => { setBody(value); realtime.sendTyping(Boolean(value.trim())); }} placeholder="Write a message…" multiline maxLength={4000} editable={draftHydrated && !pendingOutbox && !send.isPending && !send.isError && detail.isSuccess && detail.data.active} />
        <Text style={styles.counter}>{body.length}/4000</Text>
      </View>
      <Pressable disabled={!canSend} onPress={submitMessage} style={[styles.send, !canSend && styles.sendDisabled]}><Text>{send.isPending ? "Sending…" : "Send"}</Text></Pressable>
    </View>
  </KeyboardAvoidingView>;
}
const styles = StyleSheet.create({ loadOlder: { alignSelf: 'center', borderWidth: 1, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 9 }, container: { flex: 1, padding: 18, gap: 12 }, header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }, title: { fontSize: 24, fontWeight: '800' }, subtitle: { opacity: 0.55, marginTop: 2 }, safety: { borderWidth: 1, borderRadius: 14, paddingHorizontal: 14, paddingVertical: 10 }, messages: { flex: 1 }, messageList: { gap: 10, paddingVertical: 8 }, message: { borderWidth: 1, borderRadius: 14, padding: 12, maxWidth: '88%' }, received: { alignSelf: 'flex-start' }, sent: { alignSelf: 'flex-end' }, meta: { marginTop: 5, opacity: 0.55, fontSize: 11 }, composer: { flexDirection: 'row', gap: 8, alignItems: 'flex-end' }, inputWrap: { flex: 1 }, input: { borderWidth: 1, borderRadius: 14, padding: 12, maxHeight: 110 }, counter: { textAlign: 'right', opacity: 0.5, fontSize: 10, marginTop: 3 }, send: { borderWidth: 1, borderRadius: 14, padding: 14 }, sendDisabled: { opacity: 0.45 }, state: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10, padding: 24 }, retry: { borderWidth: 1, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 9 }, errorBanner: { borderWidth: 1, borderRadius: 10, padding: 9 } });
