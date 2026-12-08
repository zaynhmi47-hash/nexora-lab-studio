import { Pressable, StyleSheet, Text, View } from "react-native";
import { useAuth } from "@/lib/auth/AuthProvider";
import { theme } from "@/constants/theme";

export default function AccountScreen() {
  const { user, logout } = useAuth();
  return <View style={styles.page}>
    <Text style={styles.title}>Operator account</Text>
    <View style={styles.card}><Text style={styles.label}>Signed in as</Text><Text style={styles.email}>{user?.email ?? "Unknown"}</Text><Text style={styles.note}>Role dan permission selalu diperiksa oleh backend pada setiap endpoint yang dilindungi.</Text></View>
    <Pressable onPress={() => void logout()} style={styles.button}><Text style={styles.buttonText}>Sign out</Text></Pressable>
  </View>;
}
const styles = StyleSheet.create({ page: { padding: 20 }, title: { color: theme.colors.text, fontSize: 24, fontWeight: "800", marginBottom: 18 }, card: { backgroundColor: theme.colors.surface, borderColor: theme.colors.border, borderWidth: 1, borderRadius: 15, padding: 17 }, label: { color: theme.colors.muted, fontSize: 12 }, email: { color: theme.colors.text, fontWeight: "700", fontSize: 17, marginTop: 5 }, note: { color: theme.colors.muted, lineHeight: 20, marginTop: 12 }, button: { backgroundColor: theme.colors.primary, padding: 15, borderRadius: 12, alignItems: "center", marginTop: 20 }, buttonText: { color: "#fff", fontWeight: "700" } });
