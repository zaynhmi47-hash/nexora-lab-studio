import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useMemo } from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { NexoraApiProvider } from '@/lib/api/NexoraApiProvider';
import { AuthProvider } from '@/lib/auth';
import { createFirebaseAuthPort } from '@/lib/auth/firebase/authPort';
import { createFirebaseTokenPort } from '@/lib/auth/firebase/tokenPort';
import { OrganizationProvider } from '@/lib/organization/OrganizationProvider';
import { DignityProfileProvider } from '@/lib/profile/DignityProfileProvider';

export default function RootLayout() {
  const apiUrl = process.env.EXPO_PUBLIC_NEXORA_API_URL ?? 'http://localhost:8000';
  const authPort = useMemo(() => createFirebaseAuthPort(apiUrl), [apiUrl]);
  const tokenPort = useMemo(() => createFirebaseTokenPort(), []);

  return (
    <SafeAreaProvider>
      <NexoraApiProvider tokenPort={tokenPort}>
        <AuthProvider port={authPort}>
          <DignityProfileProvider>
            <OrganizationProvider>
              <StatusBar style="auto" />
              <Stack>
              <Stack.Screen name="index" options={{ headerShown: false }} />
              <Stack.Screen name="sign-in" options={{ headerShown: false }} />
              <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
              <Stack.Screen name="lesson/[lessonKey]" options={{ title: "Learning reader", headerBackTitle: "Learn" }} />
              <Stack.Screen name="quiz/[lessonKey]" options={{ title: "Knowledge check", headerBackTitle: "Lesson" }} />
              <Stack.Screen name="skills" options={{ title: "Skill profile", headerShown: false }} />
              <Stack.Screen name="journey" options={{ title: "Development journey", headerShown: false }} />
              <Stack.Screen name="evidence-review" options={{ title: "Evidence review", headerShown: false }} />
              <Stack.Screen name="consent-center" options={{ title: "Consent & privacy", headerShown: false }} />
              <Stack.Screen name="research-review" options={{ title: "Research verification", headerShown: false }} />
              </Stack>
            </OrganizationProvider>
          </DignityProfileProvider>
        </AuthProvider>
      </NexoraApiProvider>
    </SafeAreaProvider>
  );
}
