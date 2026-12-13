import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import * as DocumentPicker from 'expo-document-picker';
import { Screen } from '@/components/dignity/Screen';
import { SectionHeading } from '@/components/dignity/SectionHeading';
import { SurfaceCard } from '@/components/dignity/SurfaceCard';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import { useOrganization } from '@/lib/organization/OrganizationProvider';
import { colors, spacing } from '@/theme/tokens';

type Check = { key: string; label: string; status: 'passed' | 'incomplete' | 'pending' | 'not_configured'; required?: number; completed?: number; missing_count?: number };
type EvidenceRequirement = { id: string; key: string; label: string; description: string; requirement_type: string; is_mandatory: boolean; evidence: null | { id: string; version: number; status: 'pending' | 'verified' | 'rejected'; filename: string; size_bytes: number; reviewer_note: string; download_path: string | null } };
type Readiness = {
  cohort: { code: string; admission_year: number; program_name: string; curriculum_title: string };
  summary: { completed_credit_units: number; elective_completed_credit_units: number; required_courses_completed: number; required_courses_total: number; missing_required_courses: number; policy_configured: boolean; mandatory_institutional_requirements?: number; institutional_requirements_verified?: number };
  policy: { minimum_total_credit_units: number; minimum_elective_credit_units: number; require_all_required_courses: boolean } | null;
  checks: Check[];
  missing_required_courses: { course_code: string; course_name: string; credit_units: number; recommended_term: number }[];
  blockers: string[];
  missing_institutional_requirements?: { key: string; label: string; requirement_type: string; status: string }[];
  status: 'ready_for_institutional_review' | 'policy_not_configured' | 'not_ready';
  limitations: string[];
};
function unwrap<T>(response: unknown): T {
  if (response && typeof response === 'object' && 'data' in response) return (response as { data: T }).data;
  return response as T;
}
export default function GraduationReadinessScreen() {
  const api = useNexoraApi();
  const { organization } = useOrganization();
  const [data, setData] = useState<Readiness | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [requirements, setRequirements] = useState<EvidenceRequirement[]>([]);
  const [uploading, setUploading] = useState<string | null>(null);
  const load = useCallback(async () => {
    if (!organization) { setData(null); return; }
    setLoading(true); setError(null);
    try {
      const response = await api.request<Readiness>(`/api/v1/organizations/${organization.id}/academic/student/graduation-readiness/`);
      setData(unwrap<Readiness>(response));
      const evidenceResponse = await api.request<EvidenceRequirement[]>(`/api/v1/organizations/${organization.id}/academic/student/graduation-evidence/`);
      setRequirements(unwrap<EvidenceRequirement[]>(evidenceResponse));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Pemeriksaan kesiapan kelulusan gagal dimuat.');
    } finally { setLoading(false); }
  }, [api, organization]);
  useEffect(() => { void load(); }, [load]);
  const ready = data?.status === 'ready_for_institutional_review';
  const openEvidence = async (requirement: EvidenceRequirement) => {
    if (!organization || !requirement.evidence) return;
    try {
      const response = await api.request<{ url: string }>(
        `/api/v1/organizations/${organization.id}/academic/student/graduation-evidence/${requirement.evidence.id}/access/`,
      );
      const access = unwrap<{ url: string }>(response);
      await Linking.openURL(access.url);
    } catch (cause) {
      Alert.alert('File tidak dapat dibuka', cause instanceof Error ? cause.message : 'Tautan bukti tidak tersedia.');
    }
  };

  const submitEvidence = async (requirement: EvidenceRequirement) => {
    const picked = await DocumentPicker.getDocumentAsync({
      type: ['application/pdf', 'image/jpeg', 'image/png'],
      copyToCacheDirectory: true,
      multiple: false,
    });
    if (picked.canceled || !picked.assets?.[0]) return;
    const asset = picked.assets[0];
    const form = new FormData();
    form.append('requirement_id', requirement.id);
    form.append('submission_note', '');
    form.append('file', {
      uri: asset.uri,
      name: asset.name,
      type: asset.mimeType ?? 'application/octet-stream',
    } as unknown as Blob);
    setUploading(requirement.id);
    try {
      await api.request(
        `/api/v1/organizations/${organization?.id}/academic/student/graduation-evidence/`,
        { method: 'POST', body: form },
      );
      Alert.alert('Bukti terkirim', 'Bukti disimpan secara privat dan menunggu verifikasi petugas.');
      await load();
    } catch (cause) {
      Alert.alert('Pengiriman gagal', cause instanceof Error ? cause.message : 'Bukti belum dapat dikirim.');
    } finally {
      setUploading(null);
    }
  };
  return <Screen>
    <Text style={styles.eyebrow}>DIGNITY ACADEMIC</Text>
    <Text style={styles.title}>Kesiapan kelulusan</Text>
    <Text style={styles.subtitle}>Pemeriksaan awal berdasarkan kebijakan angkatan dan bukti akademik yang telah diverifikasi.</Text>
    {loading && <ActivityIndicator color={colors.primary} />}
    {error && <SurfaceCard><Text style={styles.error}>{error}</Text></SurfaceCard>}
    {data && <>
      <SurfaceCard>
        <SectionHeading title={data.cohort.program_name} subtitle={`${data.cohort.code} · Angkatan ${data.cohort.admission_year} · ${data.cohort.curriculum_title}`} />
        <Text style={[styles.status, ready ? styles.passed : styles.failed]}>
          {ready ? 'SIAP UNTUK PENINJAUAN INSTITUSI' : data.status === 'policy_not_configured' ? 'KEBIJAKAN BELUM DIATUR' : 'BELUM MEMENUHI KRITERIA'}
        </Text>
        <View style={styles.metrics}>
          <View><Text style={styles.metric}>{data.summary.completed_credit_units}</Text><Text style={styles.label}>SKS TERVERIFIKASI</Text></View>
          <View><Text style={styles.metric}>{data.summary.required_courses_completed}/{data.summary.required_courses_total}</Text><Text style={styles.label}>MATA KULIAH WAJIB</Text></View>
          <View><Text style={styles.metric}>{data.summary.elective_completed_credit_units}</Text><Text style={styles.label}>SKS PILIHAN</Text></View>
        </View>
      </SurfaceCard>
      <SurfaceCard>
        <SectionHeading title="Pemeriksaan persyaratan" />
        {data.checks.map(check => <View key={check.key} style={styles.checkRow}>
          <View style={styles.checkText}>
            <Text style={styles.checkLabel}>{check.label}</Text>
            {check.required !== undefined && <Text style={styles.muted}>Terpenuhi {check.completed} dari {check.required} SKS</Text>}
            {check.missing_count !== undefined && <Text style={styles.muted}>{check.missing_count} mata kuliah belum selesai</Text>}
          </View>
          <Text style={[styles.checkStatus, check.status === 'passed' ? styles.passed : styles.failed]}>
            {check.status === 'passed' ? 'TERVERIFIKASI' : check.status === 'not_configured' ? 'BELUM DIATUR' : check.status === 'pending' ? 'MENUNGGU VERIFIKASI' : 'BELUM'}
          </Text>
        </View>)}
      </SurfaceCard>
      {data.missing_institutional_requirements && data.missing_institutional_requirements.length > 0 && <SurfaceCard>
        <SectionHeading title="Persyaratan institusi" subtitle="Bukti harus diperiksa dan diverifikasi oleh petugas institusi." />
        {data.missing_institutional_requirements.map(item => <View key={item.key} style={styles.courseRow}>
          <View style={{ flex: 1 }}><Text style={styles.checkLabel}>{item.label}</Text><Text style={styles.muted}>{item.requirement_type.replace(/_/g, ' ')}</Text></View>
          <Text style={[styles.checkStatus, styles.failed]}>{item.status === 'pending' ? 'MENUNGGU' : item.status === 'rejected' ? 'DITOLAK' : 'BELUM ADA'}</Text>
        </View>)}
      </SurfaceCard>}

      {requirements.length > 0 && <SurfaceCard>
        <SectionHeading title="Unggah bukti persyaratan" subtitle="PDF, JPG, atau PNG. Maksimal 15 MB. File hanya dapat diakses oleh mahasiswa pemilik dan petugas berwenang." />
        {requirements.map(item => <View key={item.id} style={styles.evidenceRow}>
          <View style={{ flex: 1, gap: 4 }}>
            <Text style={styles.checkLabel}>{item.label}{item.is_mandatory ? ' · Wajib' : ' · Opsional'}</Text>
            <Text style={styles.muted}>{item.description || item.requirement_type.replace(/_/g, ' ')}</Text>
            {item.evidence && <>
              <Text style={styles.muted}>
                {item.evidence.filename || 'Bukti'} · v{item.evidence.version} · {item.evidence.status === 'verified' ? 'Terverifikasi' : item.evidence.status === 'rejected' ? 'Ditolak, perlu unggah ulang' : 'Menunggu verifikasi'}
              </Text>
              <Pressable onPress={() => void openEvidence(item)} style={styles.openEvidenceButton}><Text style={styles.openEvidenceText}>Buka bukti</Text></Pressable>
            </>}
            {!!item.evidence?.reviewer_note && <Text style={styles.reviewNote}>Catatan petugas: {item.evidence.reviewer_note}</Text>}
          </View>
          <Pressable
            accessibilityRole="button"
            disabled={uploading === item.id || item.evidence?.status === "pending" || item.evidence?.status === "verified"}
            onPress={() => void submitEvidence(item)}
            style={({ pressed }) => [styles.uploadButton, pressed && styles.uploadPressed, uploading === item.id && styles.uploadDisabled]}
          >
            <Text style={styles.uploadText}>{uploading === item.id ? 'Mengirim…' : item.evidence?.status === 'verified' ? 'Terverifikasi' : item.evidence?.status === 'pending' ? 'Menunggu review' : item.evidence?.status === 'rejected' ? 'Unggah ulang' : 'Pilih file'}</Text>
          </Pressable>
        </View>)}
      </SurfaceCard>}
      {data.blockers.length > 0 && <SurfaceCard>
        <SectionHeading title="Hal yang masih perlu diselesaikan" />
        {data.blockers.map((item, index) => <Text key={index} style={styles.blocker}>• {item}</Text>)}
      </SurfaceCard>}
      {data.missing_required_courses.length > 0 && <SurfaceCard>
        <SectionHeading title="Mata kuliah wajib yang belum selesai" />
        {data.missing_required_courses.map(course => <View key={course.course_code} style={styles.courseRow}>
          <View style={{ flex: 1 }}><Text style={styles.checkLabel}>{course.course_code} — {course.course_name}</Text><Text style={styles.muted}>Semester rekomendasi {course.recommended_term}</Text></View>
          <Text style={styles.muted}>{course.credit_units} SKS</Text>
        </View>)}
      </SurfaceCard>}
      <SurfaceCard>
        <SectionHeading title="Batasan pemeriksaan" />
        {data.limitations.map((item, index) => <Text key={index} style={styles.muted}>• {item}</Text>)}
      </SurfaceCard>
    </>}
    {!organization && <Text style={styles.muted}>Pilih institusi untuk melihat kesiapan kelulusan.</Text>}
  </Screen>;
}
const styles = StyleSheet.create({
  eyebrow: { color: colors.primary, fontSize: 10, fontWeight: '900', letterSpacing: 1.5 },
  title: { color: colors.ink, fontSize: 25, fontWeight: '900' },
  subtitle: { color: colors.muted, fontSize: 13, lineHeight: 20 },
  status: { fontSize: 10, fontWeight: '900', marginTop: spacing.md },
  metrics: { flexDirection: 'row', justifyContent: 'space-between', borderTopWidth: 1, borderColor: colors.line, paddingTop: spacing.md, marginTop: spacing.md },
  metric: { color: colors.ink, fontSize: 21, fontWeight: '900' },
  label: { color: colors.muted, fontSize: 8, fontWeight: '800', marginTop: 3 },
  checkRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: spacing.sm, borderTopWidth: 1, borderColor: colors.line, gap: spacing.sm },
  checkText: { flex: 1, gap: 3 },
  checkLabel: { color: colors.ink, fontSize: 12, fontWeight: '800' },
  checkStatus: { fontSize: 9, fontWeight: '900' },
  passed: { color: colors.success },
  failed: { color: colors.danger },
  muted: { color: colors.muted, fontSize: 10, lineHeight: 16 },
  blocker: { color: colors.ink, fontSize: 11, lineHeight: 18, marginVertical: 3 },
  courseRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: spacing.sm, borderTopWidth: 1, borderColor: colors.line, gap: spacing.sm },
  evidenceRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingVertical: spacing.sm, borderTopWidth: 1, borderColor: colors.line },
  openEvidenceButton: { alignSelf: "flex-start", paddingVertical: 4 },
  openEvidenceText: { color: colors.primary, fontSize: 10, fontWeight: "800" },
  uploadButton: { backgroundColor: colors.primary, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9 },
  uploadPressed: { opacity: 0.75 },
  uploadDisabled: { opacity: 0.45 },
  uploadText: { color: '#FFFFFF', fontSize: 10, fontWeight: '900' },
  reviewNote: { color: colors.danger, fontSize: 10, lineHeight: 15 },
  error: { color: colors.danger, fontSize: 12 },
});
