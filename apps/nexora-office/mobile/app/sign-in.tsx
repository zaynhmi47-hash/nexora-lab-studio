import { useState } from "react";
import { Alert, KeyboardAvoidingView, Platform, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { Redirect } from "expo-router";
import { useAuth } from "@/lib/auth/AuthProvider";
import { theme } from "@/constants/theme";

export default function SignInScreen() {
  const { user, signIn, configured } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Redirect href="/(tabs)" />;

  async function submit() {
    if (!email.trim() || !password) return Alert.alert("Data belum lengkap", "Masukkan email dan password.");
    setBusy(true);
    try { await signIn(email, password); }
    catch (error) { Alert.alert("Login gagal", error instanceof Error ? error.message : "Periksa koneksi dan kredensial."); }
    finally { setBusy(false); }
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={styles.page}>
      <View style={styles.brand}><View style={styles.mark}><Text style={styles.markText}>N</Text></View><Text style={styles.brandTitle}>Nexora Office</Text><Text style={styles.subtitle}>Internal operations workspace</Text></View>
      <View style={styles.card}>
        <Text style={styles.heading}>Masuk ke Control Center</Text>
        <Text style={styles.description}>Gunakan akun Nexora yang telah diberi akses oleh administrator.</Text>
        {!configured && <Text style={styles.warning}>Firebase belum dikonfigurasi. Isi EXPO_PUBLIC_FIREBASE_API_KEY, AUTH_DOMAIN, PROJECT_ID, dan APP_ID.</Text>}
        <TextInput value={email} onChangeText={setEmail} placeholder="Email" autoCapitalize="none" keyboardType="email-address" autoComplete="email" style={styles.input} />
        <TextInput value={password} onChangeText={setPassword} placeholder="Password" secureTextEntry autoComplete="password" style={styles.input} />
        <Pressable disabled={!configured || busy} onPress={submit} style={[styles.button, (!configured || busy) && styles.disabled]}><Text style={styles.buttonText}>{busy ? "Memproses..." : "Masuk"}</Text></Pressable>
      </View>
      <Text style={styles.footer}>Akses dibatasi berdasarkan identitas dan permission yang diverifikasi backend.</Text>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  page: { flex: 1, justifyContent: "center", padding: 24, backgroundColor: theme.colors.background },
  brand: { alignItems: "center", marginBottom: 30 },
  mark: { width: 54, height: 54, borderRadius: 17, backgroundColor: theme.colors.primary, alignItems: "center", justifyContent: "center", marginBottom: 12 },
  markText: { color: "#fff", fontSize: 28, fontWeight: "800" },
  brandTitle: { color: theme.colors.text, fontSize: 25, fontWeight: "800" },
  subtitle: { color: theme.colors.muted, marginTop: 4 },
  card: { backgroundColor: theme.colors.surface, borderRadius: 20, padding: 22, borderWidth: 1, borderColor: theme.colors.border },
  heading: { color: theme.colors.text, fontSize: 20, fontWeight: "700" },
  description: { color: theme.colors.muted, lineHeight: 21, marginTop: 8, marginBottom: 18 },
  warning: { color: theme.colors.warning, backgroundColor: "#FFF6E6", padding: 10, borderRadius: 10, marginBottom: 12, lineHeight: 19 },
  input: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: 12, padding: 14, marginBottom: 12, color: theme.colors.text, backgroundColor: "#fff" },
  button: { backgroundColor: theme.colors.primary, borderRadius: 12, padding: 15, alignItems: "center", marginTop: 4 },
  disabled: { opacity: 0.45 },
  buttonText: { color: "#fff", fontWeight: "700" },
  footer: { color: theme.colors.muted, fontSize: 12, textAlign: "center", marginTop: 22, lineHeight: 18 },
});
