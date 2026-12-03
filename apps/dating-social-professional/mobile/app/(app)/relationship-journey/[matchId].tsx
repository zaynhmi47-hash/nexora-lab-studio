import { useLocalSearchParams } from 'expo-router';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';

import { useDatingApi } from '@/src/api/provider';
import { datingColors, datingRadii, datingSpacing } from '@/src/ui/tokens';

export default function RelationshipJourneyScreen() {
  const params = useLocalSearchParams<{ matchId?: string }>();
  const matchId = typeof params.matchId === 'string' ? params.matchId : '';
  const api = useDatingApi();
  const queryClient = useQueryClient();
  const queryKey = ['dating', 'relationship-milestones', matchId] as const;

  const milestones = useQuery({
    queryKey,
    queryFn: () => api.getRelationshipMilestones(matchId),
    enabled: !!matchId,
  });

  const acknowledge = useMutation({
    mutationFn: (stage: string) => api.acknowledgeRelationshipMilestone(matchId, stage),
    onSuccess: (result) => queryClient.setQueryData(queryKey, result),
  });

  const retry = () => void milestones.refetch();

  return (
    <ScrollView
      style={styles.screen}
      contentContainerStyle={styles.content}
      refreshControl={<RefreshControl refreshing={milestones.isRefetching} onRefresh={retry} tintColor={datingColors.primary} />}
    >
      <View style={styles.header}>
        <Text style={styles.eyebrow}>YOUR CONNECTION, YOUR PACE</Text>
        <Text style={styles.title}>Relationship Journey</Text>
        <Text style={styles.subtitle}>Tandai tahap yang memang sudah kalian alami. Setiap tahap membutuhkan persetujuan masing-masing.</Text>
      </View>

      {milestones.isLoading ? (
        <View style={styles.stateCard}>
          <ActivityIndicator color={datingColors.primary} />
          <Text style={styles.stateText}>Memuat perjalanan hubungan…</Text>
        </View>
      ) : null}

      {milestones.isError ? (
        <View style={styles.stateCard}>
          <Text style={styles.stateTitle}>Perjalanan belum dapat dimuat</Text>
          <Text style={styles.stateText}>{milestones.error instanceof Error ? milestones.error.message : 'Terjadi gangguan saat memuat data.'}</Text>
          <Pressable accessibilityRole="button" onPress={retry} style={styles.retryButton}>
            <Text style={styles.retryButtonText}>Coba lagi</Text>
          </Pressable>
        </View>
      ) : null}

      {milestones.data?.items.map((item, index) => {
        const status = item.mutually_acknowledged
          ? 'Disepakati bersama'
          : item.acknowledged_by_me
            ? 'Menunggu konfirmasi pasangan'
            : item.acknowledged_by_partner
              ? 'Pasangan sudah mengonfirmasi'
              : 'Belum dikonfirmasi';

        return (
          <View key={item.stage} style={styles.milestoneCard}>
            <View style={styles.stageRow}>
              <View style={[styles.step, item.mutually_acknowledged && styles.stepComplete]}>
                <Text style={[styles.stepText, item.mutually_acknowledged && styles.stepTextComplete]}>{index + 1}</Text>
              </View>
              <View style={styles.stageCopy}>
                <Text style={styles.stageTitle}>{item.label}</Text>
                <Text style={styles.stageStatus}>{status}</Text>
              </View>
              {item.mutually_acknowledged ? <Text accessibilityLabel="Disepakati bersama" style={styles.check}>✓</Text> : null}
            </View>

            {!item.acknowledged_by_me ? (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`Konfirmasi tahap ${item.label}`}
                disabled={acknowledge.isPending}
                onPress={() => acknowledge.mutate(item.stage)}
                style={[styles.confirmButton, acknowledge.isPending && styles.disabled]}
              >
                {acknowledge.isPending && acknowledge.variables === item.stage
                  ? <ActivityIndicator color={datingColors.white} />
                  : <Text style={styles.confirmText}>Konfirmasi tahap ini</Text>}
              </Pressable>
            ) : (
              <Text style={styles.confirmedHint}>Kamu sudah mengonfirmasi tahap ini.</Text>
            )}
          </View>
        );
      })}

      {acknowledge.isError ? (
        <View style={styles.errorCard}>
          <Text style={styles.errorText}>{acknowledge.error instanceof Error ? acknowledge.error.message : 'Konfirmasi belum berhasil. Coba lagi.'}</Text>
          <Pressable accessibilityRole="button" onPress={() => acknowledge.reset()}><Text style={styles.retryText}>Tutup pesan</Text></Pressable>
        </View>
      ) : null}

      <Text style={styles.footer}>Day-Date tidak menetapkan status hubungan secara otomatis. Tahap baru dianggap disepakati setelah kamu dan pasangan mengonfirmasinya.</Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: datingColors.background },
  content: { padding: datingSpacing.lg, paddingBottom: 40, gap: datingSpacing.md },
  header: { gap: 6, paddingTop: 8, paddingBottom: 6 },
  eyebrow: { color: datingColors.primary, fontSize: 9, fontWeight: '900', letterSpacing: 1.4 },
  title: { color: datingColors.text, fontSize: 28, fontWeight: '900', letterSpacing: -0.7 },
  subtitle: { color: datingColors.textSecondary, fontSize: 13, lineHeight: 20 },
  milestoneCard: { padding: 16, gap: 14, borderRadius: datingRadii.lg, backgroundColor: datingColors.surface, borderWidth: 1, borderColor: datingColors.border },
  stageRow: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  step: { width: 36, height: 36, borderRadius: 18, backgroundColor: datingColors.surfaceMuted, alignItems: 'center', justifyContent: 'center' },
  stepComplete: { backgroundColor: datingColors.primary },
  stepText: { color: datingColors.textSecondary, fontSize: 13, fontWeight: '900' },
  stepTextComplete: { color: datingColors.white },
  stageCopy: { flex: 1, gap: 4 },
  stageTitle: { color: datingColors.text, fontSize: 15, fontWeight: '900' },
  stageStatus: { color: datingColors.textSecondary, fontSize: 11 },
  check: { color: datingColors.primary, fontSize: 22, fontWeight: '900' },
  confirmButton: { minHeight: 42, borderRadius: datingRadii.pill, backgroundColor: datingColors.primary, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16 },
  confirmText: { color: datingColors.white, fontSize: 12, fontWeight: '800' },
  disabled: { opacity: 0.55 },
  confirmedHint: { color: datingColors.textSecondary, fontSize: 11 },
  stateCard: { padding: 20, borderRadius: datingRadii.lg, backgroundColor: datingColors.surface, alignItems: 'center', gap: 10 },
  stateTitle: { color: datingColors.text, fontWeight: '900', fontSize: 15 },
  stateText: { color: datingColors.textSecondary, textAlign: 'center', fontSize: 12, lineHeight: 18 },
  retryButton: { paddingHorizontal: 18, paddingVertical: 10, borderRadius: datingRadii.pill, backgroundColor: datingColors.primary },
  retryText: { color: datingColors.primary, fontWeight: '800', fontSize: 12 },
  retryButtonText: { color: datingColors.white, fontWeight: '800', fontSize: 12 },
  errorCard: { padding: 14, borderRadius: datingRadii.md, backgroundColor: datingColors.surface, borderWidth: 1, borderColor: datingColors.border, gap: 8 },
  errorText: { color: datingColors.danger, fontSize: 12 },
  footer: { color: datingColors.textSecondary, fontSize: 11, lineHeight: 17, paddingHorizontal: 3 },
});
