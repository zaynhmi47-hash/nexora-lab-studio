import { useRouter } from "expo-router";
import { FeatureScreen } from "@/components/feature-screen";

export default function PracticeScreen() {
  const router = useRouter();

  return (
    <FeatureScreen
      eyebrow="Question Bank"
      title="Pusat Latihan"
      description="Asah kemampuan melalui latihan soal yang disusun berdasarkan kategori dan tingkat kesulitan."
      icon="▤"
      status="Bank soal sedang disiapkan"
      actionLabel="Kembali ke Home"
      onAction={() => router.push("/(tabs)")}
    />
  );
}