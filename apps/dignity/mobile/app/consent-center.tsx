import { useCallback, useEffect, useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/dignity/Screen';
import { SurfaceCard } from '@/components/dignity/SurfaceCard';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import { colors, radius, spacing } from '@/theme/tokens';

type ConsentEvent = { action: 'shared' | 'revoked'; actorId: string; occurredAt: string };
type ConsentShare = {
  shareId: string; evidenceId: string; evidenceTitle: string; outcomeTitle: string;
  organizationId: string; organizationName: string; status: 'active' | 'revoked';
  sharedAt: string; revokedAt: string | null; events: ConsentEvent[];
};
function payload<T>(response: unknown): T {
  if (response && typeof response === 'object' && 'data' in response) return (response as { data: T }).data;
  return response as T;
}

export default function ConsentCenterScreen() {
  const api = useNexoraApi();
  const [shares, setShares] = useState<ConsentShare[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const response = await api.request<ConsentShare[]>('/api/v1/learning/evidence/shares/');
      const rows = payload<ConsentShare[]>(response);
      setShares(Array.isArray(rows) ? rows : []);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load consent history.');
    } finally { setLoading(false); }
  }, [api]);

  useEffect(() => { void load(); }, [load]);

  const revoke = useCallback((share: ConsentShare) => {
    Alert.alert(
      'Revoke organization access?',
      'The organization will no longer be able to open this evidence through Dignity. Past assessment records remain available for audit.',
      [
        { text: 'Keep access', style: 'cancel' },
        {
          text: 'Revoke access', style: 'destructive',
          onPress: () => {
            void (async () => {
              setBusyId(share.shareId); setError(null); setNotice(null);
              try {
                await api.request('/api/v1/learning/evidence/shares/', {
                  method: 'DELETE', headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ evidenceId: share.evidenceId, organizationId: share.organizationId }),
                });
                setNotice('Organization access revoked. Your assessment history has not been deleted.');
                await load();
              } catch (cause) {
                setError(cause instanceof Error ? cause.message : 'Unable to revoke access.');
              } finally { setBusyId(null); }
            })();
          },
        },
      ],
    );
  }, [api, load]);

  return <Screen>
    <ScrollView contentContainerStyle={styles.content}>
      <Pressable onPress={() => router.back()} style={styles.back}>
        <Ionicons name="chevron-back" size={18} color={colors.primary} />
        <Text style={styles.backText}>Profile</Text>
      </Pressable>
      <Text style={styles.eyebrow}>PRIVACY & PERMISSIONS</Text>
      <Text style={styles.title}>Consent center</Text>
      <Text style={styles.subtitle}>Control which organizations can review evidence you have explicitly shared. Your personal reflections and private growth data remain private.</Text>
      <SurfaceCard style={styles.noticeCard}>
        <Ionicons name="shield-checkmark-outline" size={20} color={colors.primary} />
        <View style={styles.flex}>
          <Text style={styles.cardTitle}>You remain in control</Text>
          <Text style={styles.detail}>Revoking access blocks future evidence review. It does not erase historical assessment decisions or their audit references.</Text>
        </View>
      </SurfaceCard>
      {loading ? <SurfaceCard><Text style={styles.detail}>Loading consent history…</Text></SurfaceCard> : null}
      {!loading && !error && shares.length === 0 ? (
        <SurfaceCard style={styles.empty}>
          <Ionicons name="lock-closed-outline" size={28} color={colors.primary} />
          <Text style={styles.cardTitle}>No shared evidence</Text>
          <Text style={styles.detail}>Evidence remains private until you explicitly share it with an organization.</Text>
        </SurfaceCard>
      ) : null}
      {shares.map((share) => (
        <SurfaceCard key={share.shareId} style={styles.item}>
          <View style={styles.header}>
            <View style={styles.flex}>
              <Text style={styles.organization}>{share.organizationName}</Text>
              <Text style={styles.cardTitle}>{share.evidenceTitle}</Text>
              <Text style={styles.detail}>{share.outcomeTitle}</Text>
            </View>
            <Text style={[styles.status, share.status === 'active' ? styles.active : styles.revoked]}>{share.status === 'active' ? 'Access active' : 'Revoked'}</Text>
          </View>
          <Text style={styles.meta}>Shared {new Date(share.sharedAt).toLocaleString()}</Text>
          {share.revokedAt ? <Text style={styles.meta}>Revoked {new Date(share.revokedAt).toLocaleString()}</Text> : null}
          <View style={styles.timeline}>
            {share.events.map((event, index) => (
              <View key={`${share.shareId}-${event.action}-${index}`} style={styles.event}>
                <Ionicons name={event.action === 'shared' ? 'share-outline' : 'lock-closed-outline'} size={14} color={colors.muted} />
                <Text style={styles.meta}>{event.action === 'shared' ? 'Access granted' : 'Access revoked'} · {new Date(event.occurredAt).toLocaleString()}</Text>
              </View>
            ))}
          </View>
          {share.status === 'active' ? (
            <Pressable disabled={busyId === share.shareId} onPress={() => revoke(share)} style={[styles.revokeButton, busyId === share.shareId && styles.disabled]}>
              <Text style={styles.revokeText}>{busyId === share.shareId ? 'Revoking…' : 'Revoke organization access'}</Text>
            </Pressable>
          ) : null}
        </SurfaceCard>
      ))}
      {error ? <Pressable onPress={() => void load()} style={styles.error}><Text style={styles.errorText}>{error} · Tap to retry</Text></Pressable> : null}
      {notice ? <Text accessibilityLiveRegion="polite" style={styles.success}>{notice}</Text> : null}
    </ScrollView>
  </Screen>;
}

const styles = StyleSheet.create({
  content: { padding: spacing.lg, paddingBottom: spacing.xxl, gap: spacing.md },
  back: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingVertical: spacing.xs },
  backText: { color: colors.primary, fontSize: 12, fontWeight: '800' },
  eyebrow: { color: colors.primary, fontSize: 10, fontWeight: '900', letterSpacing: 1.2 },
  title: { color: colors.ink, fontSize: 28, lineHeight: 34, fontWeight: '900' },
  subtitle: { color: colors.muted, fontSize: 12, lineHeight: 19 },
  noticeCard: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.sm, backgroundColor: colors.primarySoft },
  flex: { flex: 1 },
  cardTitle: { color: colors.ink, fontSize: 14, lineHeight: 19, fontWeight: '900' },
  detail: { color: colors.muted, fontSize: 10, lineHeight: 16, marginTop: 4 },
  empty: { alignItems: 'center', gap: 8, paddingVertical: spacing.xl },
  item: { gap: spacing.sm },
  header: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.sm },
  organization: { color: colors.primary, fontSize: 10, fontWeight: '900' },
  status: { fontSize: 9, fontWeight: '900', paddingHorizontal: 8, paddingVertical: 5, borderRadius: radius.pill, overflow: 'hidden' },
  active: { color: colors.success, backgroundColor: colors.primarySoft },
  revoked: { color: colors.muted, backgroundColor: colors.surfaceMuted },
  meta: { color: colors.muted, fontSize: 9, lineHeight: 14 },
  timeline: { borderLeftWidth: 1, borderLeftColor: colors.line, marginLeft: 6, paddingLeft: spacing.sm, gap: 7 },
  event: { flexDirection: 'row', alignItems: 'center', gap: 7 },
  revokeButton: { alignItems: 'center', padding: spacing.md, borderRadius: radius.medium, backgroundColor: colors.roseSoft },
  revokeText: { color: colors.danger, fontSize: 10, fontWeight: '900' },
  disabled: { opacity: 0.45 },
  error: { backgroundColor: colors.roseSoft, borderRadius: radius.medium, padding: spacing.md },
  errorText: { color: colors.danger, fontSize: 10, fontWeight: '700' },
  success: { color: colors.success, fontSize: 11, lineHeight: 16 },
});
