import { Tabs } from "expo-router";
import { Text } from "react-native";

const COLORS = {
  background: "#0B1220",
  surface: "#111C2E",
  active: "#38BDF8",
  inactive: "#718096",
  border: "#1E2B40",
};

const tabIcons: Record<string, string> = {
  index: "⌂",
  practice: "▤",
  exam: "◷",
  progress: "▥",
  profile: "◎",
};

export default function TabLayout() {
  return (
    <Tabs
      screenOptions={({ route }) => ({
        headerShown: false,
        tabBarActiveTintColor: COLORS.active,
        tabBarInactiveTintColor: COLORS.inactive,
        tabBarStyle: {
          height: 68,
          paddingTop: 8,
          paddingBottom: 9,
          backgroundColor: COLORS.surface,
          borderTopColor: COLORS.border,
          elevation: 0,
        },
        tabBarLabelStyle: {
          fontSize: 11,
          fontWeight: "600",
        },
        tabBarIcon: ({ color }) => (
          <Text
            style={{
              color,
              fontSize: 23,
              fontWeight: "600",
            }}
          >
            {tabIcons[route.name] ?? "•"}
          </Text>
        ),
      })}
    >
      <Tabs.Screen name="index" options={{ title: "Home" }} />
      <Tabs.Screen name="practice" options={{ title: "Latihan" }} />
      <Tabs.Screen name="exam" options={{ title: "CAT" }} />
      <Tabs.Screen name="progress" options={{ title: "Progress" }} />
      <Tabs.Screen name="profile" options={{ title: "Profil" }} />
    </Tabs>
  );
}