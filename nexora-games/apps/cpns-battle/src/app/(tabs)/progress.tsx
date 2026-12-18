import { useRouter } from "expo-router";
import { FeatureScreen } from "@/components/feature-screen";

export default function ProgressScreen() {
  const router = useRouter();

  return (
    <FeatureScreen
      eyebrow="Learning Analytics"
      title="Perkembangan Belajar"
      description="Pantau akurasi jawaban, perkembangan nilai, kategori terkuat, dan materi yang perlu ditingkatkan."
      icon="▥"
      status="Analitik belajar sedang disiapkan"
      actionLabel="Mulai dari Home"
      onAction={() => router.push("/(tabs)")}
    />
  );
}