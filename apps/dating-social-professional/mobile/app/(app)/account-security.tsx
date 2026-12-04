import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Stack, router } from 'expo-router';
import { useQuery } from '@tanstack/react-query';
import { Ionicons } from '@expo/vector-icons';

import { useDatingApi } from '@/src/api/provider';
import { datingColors, datingRadii, datingSpacing } from '@/src/ui/tokens';

const riskLabels: Record<string, string> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
  critical: 'Critical',
};

const eventLabels: Record<string, string> = {
  risk_recalculated: 'Account risk reviewed',
  warning_issued: 'Warning issued',
  account_reviewed: 'Account reviewed',
  status_changed: 'Account status changed',
};

export default function AccountSecurityScreen() {
  const api = useDatingApi();
  const security = useQuery({
    queryKey: ['dating', 'account-security'],
    queryFn: () => api.getAccountSecurity(),
  });

  const updatedAt = security.data?.risk_profile_updated_at
    ? new Date(security.data.risk_profile_updated_at)
    : null;

  return (
    <ScrollView
      style={styles.screen}
      contentContainerStyle={styles.content}
      refreshControl={
        <RefreshControl
          refreshing={security.isRefetching}
          onRefresh={() => void security.refetch()}
          tintColor={datingColors.primary}
        />
      }
    >
      <Stack.Screen options={{ title: 'Account security' }} />
      <View style={styles.header}>
        <Pressable accessibilityRole="button" accessibilityLabel="Go back" onPress={() => router.back()} style={styles.back}>
          <Ionicons name="arrow-back" size={20} color={datingColors.text} />
        </Pressable>
        <View style={styles.headerCopy}>
          <Text style={styles.eyebrow}>PRIVACY & SAFETY</Text>
          <Text style={styles.title}>Account security</Text>
          <Text style={styles.subtitle}>A summary of security activity associated with your Nexora Dating account.</Text>
        </View>
      </View>

      {security.isLoading ? (
        <View style={styles.stateCard}>
          <ActivityIndicator color={datingColors.primary} />
          <Text style={styles.muted}>Loading account security…</Text>
        </View>
      ) : null}

      {security.isError ? (
        <View style={styles.stateCard}>
          <Ionicons name="cloud-offline-outline" size={26} color={datingColors.textSecondary} />
          <Text style={styles.cardTitle}>Security information unavailable</Text>
          <Text style={styles.muted}>Your account security summary could not be loaded. No account changes have been made.</Text>
          <Pressable accessibilityRole="button" onPress={() => void security.refetch()} disabled={security.isFetching} style={styles.retry}>
            <Text style={styles.retryText}>{security.isFetching ? 'Retrying…' : 'Try again'}</Text>
          </Pressable>
        </View>
      ) : null}

      {security.data ? (
        <>
          <View style={styles.statusCard}>
            <View style={styles.statusIcon}>
              <Ionicons name="shield-checkmark-outline" size={25} color={datingColors.primary} />
            </View>
            <View style={styles.statusCopy}>
              <Text style={styles.cardTitle}>Account status</Text>
              <Text style={styles.statusValue}>{security.data.account_status.replaceAll('_', ' ')}</Text>
            </View>
          </View>

          <View style={styles.riskCard}>
            <Text style={styles.sectionTitle}>Account risk indicator</Text>
            <View style={styles.riskRow}>
              <Text style={styles.riskValue}>{riskLabels[security.data.risk_level] ?? 'Unavailable'}</Text>
              <View style={styles.riskPill}>
                <Text style={styles.riskPillText}>Informational</Text>
              </View>
            </View>
            <Text style={styles.muted}>
              This is an internal account-risk summary, not a finding that you have violated a rule and not an automatic restriction.
            </Text>
            {updatedAt && !Number.isNaN(updatedAt.getTime()) ? (
              <Text style={styles.timestamp}>Last calculated {updatedAt.toLocaleString()}</Text>
            ) : (
              <Text style={styles.timestamp}>No risk review has been recorded.</Text>
            )}
          </View>

          <View style={styles.eventsHeader}>
            <Text style={styles.sectionTitle}>Recent security activity</Text>
            <Text style={styles.count}>{security.data.security_events.length} / 10</Text>
          </View>
          {security.data.security_events.length ? security.data.security_events.map((event, index) => {
            const createdAt = new Date(event.created_at);
            return (
              <View key={event.type + event.created_at + index} style={styles.eventCard}>
                <View style={styles.eventIcon}>
                  <Ionicons name="time-outline" size={18} color={datingColors.textSecondary} />
                </View>
                <View style={styles.eventCopy}>
                  <Text style={styles.eventTitle}>{eventLabels[event.type] ?? 'Security activity'}</Text>
                  <Text style={styles.timestamp}>
                    {Number.isNaN(createdAt.getTime()) ? 'Date unavailable' : createdAt.toLocaleString()}
                  </Text>
                </View>
              </View>
            );
          }) : (
            <View style={styles.stateCard}>
              <Ionicons name="checkmark-circle-outline" size={25} color={datingColors.success} />
              <Text style={styles.cardTitle}>No recent security events</Text>
              <Text style={styles.muted}>There are no account-security events to display.</Text>
            </View>
          )}
          <Text style={styles.footer}>
            This screen shows a limited activity summary. It does not display private investigation notes, internal risk signals, or another person's account information.
          </Text>
          <View style={styles.actions}>
            <Pressable accessibilityRole="button" onPress={() => router.push('/(app)/blocked-users' as never)} style={styles.actionCard}>
              <Ionicons name="ban-outline" size={20} color={datingColors.primary} />
              <View style={styles.actionCopy}><Text style={styles.actionTitle}>Blocked accounts</Text><Text style={styles.mutedLeft}>Review or unblock accounts.</Text></View>
              <Ionicons name="chevron-forward" size={18} color={datingColors.textSecondary} />
            </Pressable>
            <Pressable accessibilityRole="button" onPress={() => router.push('/(app)/my-reports' as never)} style={styles.actionCard}>
              <Ionicons name="flag-outline" size={20} color={datingColors.primary} />
              <View style={styles.actionCopy}><Text style={styles.actionTitle}>My reports</Text><Text style={styles.mutedLeft}>View report status and submission dates.</Text></View>
              <Ionicons name="chevron-forward" size={18} color={datingColors.textSecondary} />
            </Pressable>
          </View>
        </>
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: datingColors.background },
  content: { padding: datingSpacing.lg, gap: datingSpacing.md, paddingBottom: 40 },
  header: { flexDirection: 'row', alignItems: 'flex-start', gap: 12, marginBottom: 6 },
  back: { width: 40, height: 40, borderRadius: datingRadii.md, borderWidth: 1, borderColor: datingColors.border, alignItems: 'center', justifyContent: 'center' },
  headerCopy: { flex: 1, gap: 5 },
  eyebrow: { color: datingColors.primary, fontSize: 10, fontWeight: '900', letterSpacing: 1.2 },
  title: { color: datingColors.text, fontSize: 27, fontWeight: '900' },
  subtitle: { color: datingColors.textSecondary, fontSize: 13, lineHeight: 19 },
  stateCard: { borderWidth: 1, borderColor: datingColors.border, borderRadius: datingRadii.lg, padding: 18, alignItems: 'center', gap: 10, backgroundColor: datingColors.surface },
  statusCard: { borderWidth: 1, borderColor: datingColors.border, borderRadius: datingRadii.lg, padding: 18, flexDirection: 'row', alignItems: 'center', gap: 13, backgroundColor: datingColors.surface },
  statusIcon: { width: 46, height: 46, borderRadius: 23, backgroundColor: datingColors.surfaceMuted, alignItems: 'center', justifyContent: 'center' },
  statusCopy: { flex: 1, gap: 4 },
  cardTitle: { color: datingColors.text, fontSize: 15, fontWeight: '800', textTransform: 'capitalize' },
  statusValue: { color: datingColors.textSecondary, fontSize: 14, textTransform: 'capitalize' },
  riskCard: { borderWidth: 1, borderColor: datingColors.border, borderRadius: datingRadii.lg, padding: 18, gap: 9, backgroundColor: datingColors.surface },
  sectionTitle: { color: datingColors.text, fontSize: 16, fontWeight: '900' },
  riskRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  riskValue: { color: datingColors.text, fontSize: 24, fontWeight: '900', textTransform: 'capitalize' },
  riskPill: { borderRadius: 20, borderWidth: 1, borderColor: datingColors.border, paddingHorizontal: 10, paddingVertical: 5 },
  riskPillText: { color: datingColors.textSecondary, fontSize: 10, fontWeight: '800' },
  muted: { color: datingColors.textSecondary, fontSize: 12, lineHeight: 18, textAlign: 'center' },
  timestamp: { color: datingColors.textSecondary, fontSize: 11 },
  eventsHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 5 },
  count: { color: datingColors.textSecondary, fontSize: 11, fontWeight: '700' },
  eventCard: { borderWidth: 1, borderColor: datingColors.border, borderRadius: datingRadii.md, padding: 14, flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: datingColors.surface },
  eventIcon: { width: 34, height: 34, borderRadius: 17, backgroundColor: datingColors.surfaceMuted, alignItems: 'center', justifyContent: 'center' },
  eventCopy: { flex: 1, gap: 4 },
  eventTitle: { color: datingColors.text, fontSize: 13, fontWeight: '700' },
  retry: { borderRadius: datingRadii.md, backgroundColor: datingColors.primary, paddingHorizontal: 18, paddingVertical: 10 },
  retryText: { color: datingColors.white, fontSize: 12, fontWeight: '800' },
  footer: { color: datingColors.textSecondary, fontSize: 11, lineHeight: 17, marginTop: 6 },\n  actions: { gap: 10, marginTop: 4 },\n  actionCard: { flexDirection: 'row', alignItems: 'center', gap: 12, borderWidth: 1, borderColor: datingColors.border, borderRadius: datingRadii.lg, padding: 15, backgroundColor: datingColors.surface },\n  actionCopy: { flex: 1, gap: 4 },\n  actionTitle: { color: datingColors.text, fontSize: 14, fontWeight: '800' },\n  mutedLeft: { color: datingColors.textSecondary, fontSize: 11 },
});
