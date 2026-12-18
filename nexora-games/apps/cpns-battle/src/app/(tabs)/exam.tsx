import { useRouter } from "expo-router";
import { FeatureScreen } from "@/components/feature-screen";

export default function ExamScreen() {
  const router = useRouter();

  return (
    <FeatureScreen
      eyebrow="Computer Assisted Test"
      title="Simulasi CAT"
      description="Latihan ujian dengan batas waktu, navigasi soal, penanda soal, dan evaluasi hasil."
      icon="◷"
      status="Mesin simulasi CAT sedang disiapkan"
      actionLabel="Kembali ke Home"
      onAction={() => router.push("/(tabs)")}
    />
  );
}