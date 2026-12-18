import { useRouter } from "expo-router";
import { FeatureScreen } from "@/components/feature-screen";

export default function ProfileScreen() {
  const router = useRouter();

  return (
    <FeatureScreen
      eyebrow="Account & Settings"
      title="Profil Pengguna"
      description="Kelola identitas akun, preferensi aplikasi, keamanan, dan pengaturan pengalaman belajar."
      icon="◎"
      status="Pengaturan akun sedang disiapkan"
      actionLabel="Kembali ke Home"
      onAction={() => router.push("/(tabs)")}
    />
  );
}