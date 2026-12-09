import { Ionicons } from "@expo/vector-icons";
import { Tabs } from "expo-router";
import { theme } from "@/constants/theme";

export default function TabLayout() {
  return <Tabs screenOptions={{
    headerStyle: { backgroundColor: theme.colors.surface },
    headerTitleStyle: { color: theme.colors.text, fontWeight: "700" },
    tabBarActiveTintColor: theme.colors.primary,
    tabBarInactiveTintColor: theme.colors.muted,
    tabBarStyle: { backgroundColor: theme.colors.surface, borderTopColor: theme.colors.border },
  }}>
    <Tabs.Screen name="index" options={{ title: "Overview", tabBarIcon: ({ color, size }) => <Ionicons name="grid-outline" color={color} size={size} /> }} />
    <Tabs.Screen name="applications" options={{ title: "Apps", tabBarIcon: ({ color, size }) => <Ionicons name="apps-outline" color={color} size={size} /> }} />
    <Tabs.Screen name="operators" options={{ title: "Operators", tabBarIcon: ({ color, size }) => <Ionicons name="people-outline" color={color} size={size} /> }} />
    <Tabs.Screen name="security" options={{ title: "Security", tabBarIcon: ({ color, size }) => <Ionicons name="shield-checkmark-outline" color={color} size={size} /> }} />
    <Tabs.Screen name="audit" options={{ title: "Audit", tabBarIcon: ({ color, size }) => <Ionicons name="document-text-outline" color={color} size={size} /> }} />
    <Tabs.Screen name="operations" options={{ title: "Operations", tabBarIcon: ({ color, size }) => <Ionicons name="pulse-outline" color={color} size={size} /> }} />
    <Tabs.Screen name="integrations" options={{ title: "Integrations", tabBarIcon: ({ color, size }) => <Ionicons name="git-network-outline" color={color} size={size} /> }} />
    <Tabs.Screen name="jobs" options={{ title: "Jobs", tabBarIcon: ({ color, size }) => <Ionicons name="layers-outline" color={color} size={size} /> }} />
    <Tabs.Screen name="uploads" options={{ title: "Uploads", tabBarIcon: ({ color, size }) => <Ionicons name="cloud-upload-outline" color={color} size={size} /> }} />\n    <Tabs.Screen name="incidents" options={{ title: "Incidents", tabBarIcon: ({ color, size }) => <Ionicons name="alert-circle-outline" color={color} size={size} /> }} />
    <Tabs.Screen name="account" options={{ title: "Account", tabBarIcon: ({ color, size }) => <Ionicons name="person-circle-outline" color={color} size={size} /> }} />
  </Tabs>;
}
