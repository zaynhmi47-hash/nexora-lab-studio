import { useEffect } from 'react';
import { StatusBar } from 'react-native';
import * as Notifications from 'expo-notifications';
import { Stack, router } from 'expo-router';
import { colors } from '@/constants/theme';
import { getNexoraHealthAccessToken } from '@/services/firebaseAuth';
import { configureHealthSession } from '@/lib/health-api';
import { restoreMedicationReminders } from '@/services/medication-reminders';

// Resolve the live shared Nexora Core session for every protected Health request.
configureHealthSession(getNexoraHealthAccessToken);

export default function RootLayout() {
  useEffect(() => {
    // Rebuild OS alarms from the server after an app/device process restart.
    void restoreMedicationReminders().catch(() => {
      // Do not block app startup when signed out or temporarily offline.
    });

    const openMedicationFromReminder = (response: Notifications.NotificationResponse) => {
      const data = response.notification.request.content.data;
      if (data?.kind !== 'health-medication-reminder' || typeof data.profileId !== 'string') return;
      router.push({ pathname: '/medications/[profileId]', params: { profileId: data.profileId } });
      void Notifications.clearLastNotificationResponseAsync();
    };

    const lastResponse = Notifications.getLastNotificationResponse();
    if (lastResponse) openMedicationFromReminder(lastResponse);
    const subscription = Notifications.addNotificationResponseReceivedListener(openMedicationFromReminder);
    return () => subscription.remove();
  }, []);

  return (
    <>
      <StatusBar barStyle="dark-content" backgroundColor={colors.background} />
      <Stack screenOptions={{
        headerStyle: { backgroundColor: colors.background },
        headerTintColor: colors.text,
        headerTitleStyle: { fontWeight: '700' },
        contentStyle: { backgroundColor: colors.background },
      }}>
        <Stack.Screen name="index" options={{ title: 'Nexora Health' }} />
        <Stack.Screen name="vitals/[profileId]" options={{ title: 'Pemantauan Vital' }} />
        <Stack.Screen name="medications/[profileId]" options={{ title: 'Obat & jadwal' }} />
        <Stack.Screen name="access/[profileId]" options={{ title: 'Akses Keluarga' }} />
      </Stack>
    </>
  );
}
