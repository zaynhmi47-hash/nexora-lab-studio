import { ActivityIndicator, Alert, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Stack, router } from 'expo-router';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Ionicons } from '@expo/vector-icons';

import { useDatingApi } from '@/src/api/provider';
import { useDatingSession } from '@/src/auth/session';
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
  const client = useQueryClient();
  const session = useDatingSession();
  const devices = useQuery({ queryKey: ['identity', 'devices'], queryFn: () => api.getIdentityDevices() });
  const loginHistory = useQuery({ queryKey: ['identity', 'login-history'], queryFn: () => api.getIdentityLoginHistory(30) });
  const registerDevice = useMutation({ mutationFn: () => api.registerCurrentIdentityDevice(), onSuccess: async () => { await Promise.all([client.invalidateQueries({ queryKey: ['identity', 'devices'] }), client.invalidateQueries({ queryKey: ['identity', 'login-history'] })]); } });
  const revokeSessions = useMutation({
    mutationFn: () => api.revokeAllIdentitySessions(),
    onSuccess: async () => {
      await client.clear();
      await session.setToken(null);
      router.replace('/');
    },
  });
  const security = useQuery({
    queryKey: ['dating', 'account-security'],
    queryFn: () => api.getAccountSecurity(),
  });

  const refreshSecurityData = () => { void security.refetch(); void devices.refetch(); void loginHistory.refetch(); };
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
          onRefresh={refreshSecurityData}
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
        </>
      ) : null}
      <View style={styles.eventsHeader}>
            <Text style={styles.sectionTitle}>Nexora devices</Text>
            <Text style={styles.count}>{devices.data?.items.length ?? 0}</Text>
          </View>
          <View style={styles.stateCard}>
            {devices.isLoading ? <ActivityIndicator color={datingColors.primary} /> : null}
            {devices.isError ? <Text accessibilityRole="alert" style={styles.muted}>Device registry is unavailable. Pull to refresh or try again.</Text> : null}
            {devices.data?.items.length === 0 ? <Text style={styles.muted}>No device is registered yet. Register this device to add it to your Nexora account security history.</Text> : null}
            {devices.data?.items.map((device) => (
              <View key={device.id} style={styles.eventCard}>
                <View style={styles.eventIcon}><Ionicons name={device.platform === 'ios' ? 'phone-portrait-outline' : device.platform === 'web' ? 'laptop-outline' : 'phone-portrait-outline'} size={18} color={datingColors.textSecondary} /></View>
                <View style={styles.eventCopy}>
                  <Text style={styles.eventTitle}>{device.display_name || device.platform}</Text>
                  <Text style={styles.timestamp}>Last seen {new Date(device.last_seen_at).toLocaleString()}</Text>
                  <Text style={styles.timestamp}>{device.is_currently_revoked ? 'Revoked' : device.trusted_at ? 'Trusted device' : 'Not marked as trusted'}</Text>
                </View>
              </View>
            ))}
            <Pressable accessibilityRole="button" onPress={() => registerDevice.mutate()} disabled={registerDevice.isPending} style={styles.retry}>
              {registerDevice.isPending ? <ActivityIndicator color={datingColors.white} /> : <Text style={styles.retryText}>Register this device</Text>}
            </Pressable>
            {registerDevice.isError ? <Text accessibilityRole="alert" style={styles.errorText}>Could not register this device. Try again.</Text> : null}
          </View>

          <View style={styles.eventsHeader}>
            <Text style={styles.sectionTitle}>Login history</Text>
            <Text style={styles.count}>{loginHistory.data?.items.length ?? 0} / 30</Text>
          </View>
          {loginHistory.isLoading ? <ActivityIndicator color={datingColors.primary} /> : null}
          {loginHistory.isError ? <View style={styles.stateCard}><Text style={styles.muted}>Login history is unavailable.</Text><Pressable onPress={() => void loginHistory.refetch()} style={styles.retry}><Text style={styles.retryText}>Retry</Text></Pressable></View> : null}
          {loginHistory.data?.items.map((event, index) => {
            const occurredAt = new Date(event.occurred_at);
            const label = event.event_type === 'login_verified' ? 'Successful sign-in' : event.event_type === 'device_registered' ? 'Device registered' : event.event_type === 'device_seen' ? 'Device activity' : event.event_type === 'device_trusted' ? 'Device marked trusted' : event.event_type === 'device_revoked' ? 'Device session revoked' : event.event_type === 'all_sessions_revoked' ? 'All sessions revoked' : 'Account activity';
            return <View key={event.event_type + event.occurred_at + index} style={styles.eventCard}><View style={styles.eventIcon}><Ionicons name="time-outline" size={18} color={datingColors.textSecondary} /></View><View style={styles.eventCopy}><Text style={styles.eventTitle}>{label}</Text><Text style={styles.timestamp}>{Number.isNaN(occurredAt.getTime()) ? 'Date unavailable' : occurredAt.toLocaleString()}</Text><Text style={styles.timestamp}>{event.device?.display_name ?? 'Device not identified'}</Text></View></View>;
          })}
          <Text style={styles.footer}>
            Login history records verified provider sign-ins and registered-device activity. It does not use IP geolocation or infer a physical location. Device revocation currently revokes all Firebase sessions, not one isolated device.
          </Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Sign out all devices"
            disabled={revokeSessions.isPending}
            onPress={() => Alert.alert(
              'Sign out all devices?',
              'This revokes all Firebase refresh-token sessions, including this device. You will need to sign in again.',
              [
                { text: 'Cancel', style: 'cancel' },
                { text: 'Sign out all', style: 'destructive', onPress: () => revokeSessions.mutate() },
              ],
            )}
            style={[styles.actionCard, styles.revokeCard]}
          >
            {revokeSessions.isPending
              ? <ActivityIndicator color={datingColors.danger} />
              : <Ionicons name="log-out-outline" size={20} color={datingColors.danger} />}
            <View style={styles.actionCopy}>
              <Text style={styles.revokeTitle}>Sign out all devices</Text>
              <Text style={styles.mutedLeft}>Revoke every Firebase session, including this device.</Text>
            </View>
          </Pressable>
          {revokeSessions.isError ? (
            <Text accessibilityRole="alert" style={styles.errorText}>
              {revokeSessions.error instanceof Error ? revokeSessions.error.message : 'Could not revoke sessions. You have not been signed out locally.'}
            </Text>
          ) : null}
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
  errorText: { color: datingColors.danger, fontSize: 12, lineHeight: 18 },
  footer: { color: datingColors.textSecondary, fontSize: 11, lineHeight: 17, marginTop: 6 },
  errorText: { color: datingColors.danger, fontSize: 12, lineHeight: 18 },
  revokeCard: { borderColor: datingColors.danger },
  revokeTitle: { color: datingColors.danger, fontSize: 14, fontWeight: '800' },
  actions: { gap: 10, marginTop: 4 },
  actionCard: { flexDirection: 'row', alignItems: 'center', gap: 12, borderWidth: 1, borderColor: datingColors.border, borderRadius: datingRadii.lg, padding: 15, backgroundColor: datingColors.surface },
  actionCopy: { flex: 1, gap: 4 },
  actionTitle: { color: datingColors.text, fontSize: 14, fontWeight: '800' },
  mutedLeft: { color: datingColors.textSecondary, fontSize: 11 },
});
