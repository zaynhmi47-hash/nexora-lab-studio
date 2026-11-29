import { StatusBar } from 'react-native';
import { Stack } from 'expo-router';
import { colors } from '@/constants/theme';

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
      </Stack>
    </>
  );
}
