import { StatusBar } from 'react-native';
import { Stack } from 'expo-router';
import { colors } from '@/constants/theme';
import { getNexoraHealthAccessToken } from '@/services/firebaseAuth';
import { configureHealthSession } from '@/lib/health-api';
import '@/services/medication-reminders';

// Resolve the live shared Nexora Core session for every protected Health request.
configureHealthSession(getNexoraHealthAccessToken);

export default function RootLayout() {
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
        <Stack.Screen name="access/[profileId]" options={{ title: 'Akses Keluarga' }} />
      </Stack>
    </>
  );
}
