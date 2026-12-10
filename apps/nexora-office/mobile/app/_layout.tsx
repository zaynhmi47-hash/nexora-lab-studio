import { useEffect, useRef } from "react";
import { Stack, useRouter } from "expo-router";
import * as Notifications from "expo-notifications";
import { ActivityIndicator, View } from "react-native";
import { AuthProvider, useAuth } from "@/lib/auth/AuthProvider";
import { theme } from "@/constants/theme";

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowAlert: true,
    shouldPlaySound: true,
    shouldSetBadge: false,
    shouldShowBanner: true,
    shouldShowList: true,
  }),
});

function IncidentNotificationNavigation() {
  const router = useRouter();
  const handledResponseId = useRef<string | null>(null);

  useEffect(() => {
    const openIncident = (response: Notifications.NotificationResponse) => {
      const request = response.notification.request;
      const data = request.content.data;
      if (data?.type !== "security_incident" || handledResponseId.current === request.identifier) return;
      handledResponseId.current = request.identifier;
      void Notifications.clearLastNotificationResponseAsync().catch(() => undefined);
      router.replace("/(tabs)/incidents");
    };

    const subscription = Notifications.addNotificationResponseReceivedListener(openIncident);
    void Notifications.getLastNotificationResponseAsync().then((response) => {
      if (response) openIncident(response);
    }).catch(() => undefined);

    return () => subscription.remove();
  }, [router]);

  return null;
}

function Navigation() {
  const { user, loading } = useAuth();
  if (loading) {
    return <View style={{ flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: theme.colors.background }}><ActivityIndicator color={theme.colors.primary} /></View>;
  }
  return (
    <>
      {user ? <IncidentNotificationNavigation /> : null}
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: theme.colors.background } }}>
        <Stack.Protected guard={!user}>
          <Stack.Screen name="sign-in" />
        </Stack.Protected>
        <Stack.Protected guard={Boolean(user)}>
          <Stack.Screen name="(tabs)" />
        </Stack.Protected>
      </Stack>
    </>
  );
}

export default function RootLayout() {
  return <AuthProvider><Navigation /></AuthProvider>;
}
