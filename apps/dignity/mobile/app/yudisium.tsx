import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { Stack } from 'expo-router';
import { Screen } from '@/components/dignity/Screen';
import { SectionHeading } from '@/components/dignity/SectionHeading';
import { SurfaceCard } from '@/components/dignity/SurfaceCard';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import { useOrganization } from '@/lib/organization/OrganizationProvider';
import { colors, spacing } from '@/theme/tokens';

type Cohort = { id: string; code: string; admission_year: number; program_name: string };
type Requirement = { id: string; key: string; label: string; requirement_type: string; is_mandatory: boolean };
type Evidence = { id: string; requirement_id: string; requirement_label: string; version: number; status: 'pending' | 'verified' | 'rejected'; filename: string; size_bytes: number | null; submitted_at: string; reviewer_note: string; download_path: string | null };
type Student = { membership_id: string; email: string; requirements_total: number; evidence_submitted: number; verified_count: number; pending_count: number; rejected_count: number; missing_count: number; evidence: Evidence[] };
type Dashboard = { cohort: Cohort; requirements: Requirement[]; summary: { student_count: number; requirements_count: number; pending_reviews: number; missing_submissions: number }; students: Student[] };
function unwrap<T>(response: unknown): T {
  if (response && typeof response === 'object' && 'data' in response) return (response as { data: T }).data;
  return response as T;
}
export default function YudisiumDashboardScreen() {
  const api = useNexoraApi();
  const { organization } = useOrganization();
  const [cohorts, setCohorts] = useState<Cohort[]>([]);
  const [cohortId, setCohortId] = useState<string | null>(null);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [loading, setLoading] = useState(false);
  const [busyEvidence, setBusyEvidence] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadCohorts = useCallback(async () => {
    if (!organization) { setCohorts([]); setCohortId(null); return; }
    try {
      const response = await api.request<Cohort[]>(`/api/v1/organizations/${organization.id}/academic/cohorts/`);
      const items = unwrap<Cohort[]>(response);
      setCohorts(Array.isArray(items) ? items : []);
      setCohortId(current => current && items.some(item => item.id === current) ? current : items[0]?.id ?? null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Daftar angkatan tidak dapat dimuat.');
    }
  }, [api, organization]);

  const loadDashboard = useCallback(async () => {
    if (!organization || !cohortId) { setDashboard(null); return; }
    setLoading(true); setError(null);
    try {
      const response = await api.request<Dashboard>(
        `/api/v1/organizations/${organization.id}/academic/cohorts/${cohortId}/graduation-evidence-dashboard/`,
      );
      setDashboard(unwrap<Dashboard>(response));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Dashboard yudisium tidak dapat dimuat.');
      setDashboard(null);
    } finally { setLoading(false); }
  }, [api, cohortId, organization]);

  useEffect(() => { void loadCohorts(); }, [loadCohorts]);
  useEffect(() => { void loadDashboard(); }, [loadDashboard]);

  const openEvidence = async (evidence: Evidence) => {
    if (!organization) return;
    try {
      const response = await api.request<{ url: string; expires_at: string }>(
        `/api/v1/organizations/${organization.id}/academic/graduation-evidence/${evidence.id}/access/`,
      );
      const access = unwrap<{ url: string; expires_at: string }>(response);
      await Linking.openURL(access.url);
    } catch (cause) {
      Alert.alert('File tidak dapat dibuka', cause instanceof Error ? cause.message : 'Tautan bukti tidak tersedia.');
    }
  };

  const reviewEvidence = async (evidence: Evidence, decision: 'verified' | 'rejected') => {
    if (!organization) return;
    setBusyEvidence(evidence.id);
    try {
      await api.request(
        `/api/v1/organizations/${organization.id}/academic/graduation-evidence/${evidence.id}/review/`,
        { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ decision, reviewer_note: '' }) },
      );
      await loadDashboard();
    } catch (cause) {
      Alert.alert('Review gagal', cause instanceof Error ? cause.message : 'Bukti belum dapat ditinjau.');
    } finally { setBusyEvidence(null); }
  };

  return <Screen>
    <Stack.Screen options={{ title: 'Yudisium · Verifikasi' }} />
    <Text style={styles.eyebrow}>DIGNITY · PANEL INSTITUSI</Text>
    <Text style={styles.title}>Verifikasi bukti yudisium</Text>
    <Text style={styles.subtitle}>Petugas memeriksa bukti yang diajukan mahasiswa. Setiap keputusan review membentuk versi audit baru.</Text>

    <SurfaceCard>
      <SectionHeading title="Pilih angkatan" subtitle="Dashboard hanya menampilkan mahasiswa dengan pendaftaran aktif pada angkatan tersebut." />
      {cohorts.map(item => <Pressable key={item.id} onPress={() => setCohortId(item.id)} style={[styles.cohort, cohortId === item.id && styles.cohortSelected]}>
        <Text style={styles.cohortTitle}>{item.code} · {item.program_name}</Text>
        <Text style={styles.muted}>Angkatan {item.admission_year}</Text>
      </Pressable>)}
      {cohorts.length === 0 && <Text style={styles.muted}>Belum ada angkatan aktif untuk ditinjau.</Text>}
    </SurfaceCard>

    {loading && <ActivityIndicator color={colors.primary} />}
    {error && <SurfaceCard><Text style={styles.error}>{error}</Text></SurfaceCard>}
    {dashboard && <>
      <SurfaceCard>
        <SectionHeading title={dashboard.cohort.code} subtitle={dashboard.cohort.program_name + ' · Angkatan ' + dashboard.cohort.admission_year} />
        <View style={styles.metrics}>
          <View><Text style={styles.metric}>{dashboard.summary.student_count}</Text><Text style={styles.label}>MAHASISWA</Text></View>
          <View><Text style={styles.metric}>{dashboard.summary.pending_reviews}</Text><Text style={styles.label}>MENUNGGU REVIEW</Text></View>
          <View><Text style={styles.metric}>{dashboard.summary.missing_submissions}</Text><Text style={styles.label}>BELUM ADA BUKTI</Text></View>
        </View>
      </SurfaceCard>

      {dashboard.students.map(student => <SurfaceCard key={student.membership_id}>
        <SectionHeading title={student.email} subtitle={`${student.verified_count} terverifikasi · ${student.pending_count} menunggu · ${student.rejected_count} ditolak · ${student.missing_count} belum diajukan`} />
        {dashboard.requirements.map(requirement => {
          const evidence = student.evidence.find(item => item.requirement_id === requirement.id);
          return <View key={requirement.id} style={styles.evidence}>
            <View style={styles.evidenceHeader}>
              <View style={{ flex: 1, gap: 3 }}>
                <Text style={styles.evidenceTitle}>{requirement.label}{requirement.is_mandatory ? ' · Wajib' : ' · Opsional'}</Text>
                <Text style={styles.muted}>{evidence ? `${evidence.filename || 'Referensi bukti'} · v${evidence.version} · ${evidence.status.toUpperCase()}` : 'Belum ada pengajuan'}</Text>
                {evidence?.reviewer_note ? <Text style={styles.reviewNote}>Catatan: {evidence.reviewer_note}</Text> : null}
              </View>
              {evidence && <View style={styles.actions}>
                {evidence.download_path && <Pressable onPress={() => void openEvidence(evidence)} style={styles.openButton}><Text style={styles.actionText}>Buka</Text></Pressable>}
                {evidence.status === 'pending' && <>
                  <Pressable disabled={busyEvidence === evidence.id} onPress={() => Alert.alert('Verifikasi bukti', 'Tandai bukti ini sebagai terverifikasi?', [{ text: 'Batal', style: 'cancel' }, { text: 'Verifikasi', onPress: () => void reviewEvidence(evidence, 'verified') }])} style={styles.verifyButton}>
                    <Text style={styles.actionText}>{busyEvidence === evidence.id ? '...' : 'Verifikasi'}</Text>
                  </Pressable>
                  <Pressable disabled={busyEvidence === evidence.id} onPress={() => Alert.alert('Tolak bukti', 'Tolak bukti ini? Mahasiswa perlu mengajukan versi bukti baru.', [{ text: 'Batal', style: 'cancel' }, { text: 'Tolak', style: 'destructive', onPress: () => void reviewEvidence(evidence, 'rejected') }])} style={styles.rejectButton}>
                    <Text style={styles.actionText}>Tolak</Text>
                  </Pressable>
                </>}
              </View>}
            </View>
          </View>;
        })}
      </SurfaceCard>)}
      {dashboard.students.length === 0 && <SurfaceCard><Text style={styles.muted}>Belum ada mahasiswa aktif pada angkatan ini.</Text></SurfaceCard>}
    </>}
    {!organization && <Text style={styles.muted}>Pilih institusi untuk membuka dashboard yudisium.</Text>}
  </Screen>;
}
const styles = StyleSheet.create({
  eyebrow: { color: colors.primary, fontSize: 10, fontWeight: '900', letterSpacing: 1.4 },
  title: { color: colors.ink, fontSize: 24, fontWeight: '900' },
  subtitle: { color: colors.muted, fontSize: 12, lineHeight: 18 },
  cohort: { paddingVertical: 10, borderTopWidth: 1, borderColor: colors.line, gap: 3 },
  cohortSelected: { backgroundColor: colors.surfaceMuted, borderRadius: 10, paddingHorizontal: 10 },
  cohortTitle: { color: colors.ink, fontSize: 12, fontWeight: '800' },
  muted: { color: colors.muted, fontSize: 10, lineHeight: 16 },
  metrics: { flexDirection: 'row', justifyContent: 'space-between', borderTopWidth: 1, borderColor: colors.line, paddingTop: spacing.md, marginTop: spacing.md },
  metric: { color: colors.ink, fontSize: 21, fontWeight: '900' },
  label: { color: colors.muted, fontSize: 8, fontWeight: '800', marginTop: 3 },
  evidence: { borderTopWidth: 1, borderColor: colors.line, paddingVertical: spacing.sm },
  evidenceHeader: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  evidenceTitle: { color: colors.ink, fontSize: 11, fontWeight: '800' },
  actions: { gap: 6 },
  openButton: { backgroundColor: colors.ink, paddingHorizontal: 9, paddingVertical: 7, borderRadius: 8 },
  verifyButton: { backgroundColor: colors.primary, paddingHorizontal: 9, paddingVertical: 7, borderRadius: 8 },
  rejectButton: { backgroundColor: colors.danger, paddingHorizontal: 9, paddingVertical: 7, borderRadius: 8 },
  actionText: { color: '#FFFFFF', fontSize: 9, fontWeight: '900' },
  reviewNote: { color: colors.danger, fontSize: 10, lineHeight: 15 },
  error: { color: colors.danger, fontSize: 12 },
});
