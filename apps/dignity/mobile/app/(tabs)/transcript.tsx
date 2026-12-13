import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { Screen } from '@/components/dignity/Screen';
import { SectionHeading } from '@/components/dignity/SectionHeading';
import { SurfaceCard } from '@/components/dignity/SurfaceCard';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import { useOrganization } from '@/lib/organization/OrganizationProvider';
import { colors, spacing } from '@/theme/tokens';

type Revision = { revision_number: number; previous_score: string | null; new_score: string; reason: string; changed_by: string; changed_at: string | null };
type TranscriptRecord = {
  final_grade_id: string; course_code: string; course_name: string; credit_units: number;
  term_code: string; term_name: string; term_starts_on: string; term_ends_on: string;
  attempt_number: number; final_score: string | null; outcome: 'passed' | 'failed' | 'pending_policy';
  published_at: string | null; published_by: string | null; revisions: Revision[];
};
type SemesterResult = {
  available: boolean; value: string | null; credit_units: number; note: string;
  scale?: { title: string; version: number }; repeat_attempt_policy?: string;
  period?: { term_code: string; term_name: string; starts_on: string; ends_on: string };
};
type IssuedDocument = { id: string; document_type: 'transcript' | 'graduation_certificate' | 'student_status_letter' | string; serial_number: string; status: 'issued' | 'revoked'; issued_at: string; download_url: string; verification_url: string };
type Transcript = {
  summary: { record_count: number; passed_count: number; failed_count: number };
  semester_results: SemesterResult[];
  records: TranscriptRecord[];
  gpa_available: boolean;
  gpa_note: string;
  gpa: { available: boolean; value: string | null; credit_units: number; note: string; scale?: { title: string; version: number }; repeat_attempt_policy?: string };
};
function unwrap<T>(response: unknown): T {
  if (response && typeof response === 'object' && 'data' in response) return (response as { data: T }).data;
  return response as T;
}
export default function TranscriptScreen() {
  const api = useNexoraApi();
  const { organization } = useOrganization();
  const [data, setData] = useState<Transcript | null>(null);
  const [documents, setDocuments] = useState<IssuedDocument[]>([]);
  const [documentsError, setDocumentsError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    if (!organization) { setData(null); setDocuments([]); setDocumentsError(null); return; }
    setLoading(true); setError(null); setDocuments([]); setDocumentsError(null);
    try {
      const response = await api.request<Transcript>(`/api/v1/organizations/${organization.id}/academic/student/transcript/`);
      setData(unwrap<Transcript>(response));
      try {
        const documentResponse = await api.request<IssuedDocument[]>(`/api/v1/organizations/${organization.id}/academic/student/documents/`);
        setDocuments(unwrap<IssuedDocument[]>(documentResponse));
        setDocumentsError(null);
      } catch (documentCause) {
        setDocumentsError(documentCause instanceof Error ? documentCause.message : 'Dokumen resmi belum dapat dimuat.');
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Riwayat nilai belum dapat dimuat.');
    } finally { setLoading(false); }
  }, [api, organization]);
  useEffect(() => { void load(); }, [load]);
  return <Screen>
    <Text style={styles.eyebrow}>DIGNITY ACADEMIC</Text>
    <Text style={styles.title}>Transkrip akademik</Text>
    <Text style={styles.subtitle}>Riwayat nilai akhir yang sudah dipublikasikan oleh institusi.</Text>
    {loading && <ActivityIndicator color={colors.primary} />}
    {error && <SurfaceCard><Text style={styles.error}>{error}</Text></SurfaceCard>}
    {data && <>
      <SurfaceCard>
        <SectionHeading title="Ringkasan nilai" subtitle="Hanya nilai akhir berstatus published." />
        <View style={styles.summaryRow}>
          <View><Text style={styles.metric}>{data.summary.record_count}</Text><Text style={styles.label}>REKAMAN</Text></View>
          <View><Text style={styles.metric}>{data.summary.passed_count}</Text><Text style={styles.label}>LULUS</Text></View>
          <View><Text style={styles.metric}>{data.summary.failed_count}</Text><Text style={styles.label}>TIDAK LULUS</Text></View>
        </View>
        <View style={styles.gpaBlock}>
          <View>
            <Text style={styles.label}>INDEKS PRESTASI KUMULATIF</Text>
            <Text style={styles.gpaValue}>{data.gpa.available ? data.gpa.value : '—'}</Text>
          </View>
          <Text style={styles.gpaCredits}>{data.gpa.available ? `${data.gpa.credit_units} SKS dihitung` : 'Belum dapat dihitung'}</Text>
        </View>
        <Text style={styles.note}>{data.gpa.note}</Text>
        {data.gpa.scale && <Text style={styles.muted}>Skala: {data.gpa.scale.title} v{data.gpa.scale.version} · Pengulangan: {data.gpa.repeat_attempt_policy}</Text>}
      </SurfaceCard>
      <SurfaceCard>
        <SectionHeading title="Indeks prestasi semester" subtitle="Perhitungan terpisah untuk setiap periode akademik." />
        {data.semester_results.length === 0 && <Text style={styles.muted}>Belum ada hasil semester yang dapat dihitung.</Text>}
        {data.semester_results.map((result, index) => <View key={result.period?.term_code ?? String(index)} style={styles.semesterRow}>
          <View style={styles.semesterInfo}>
            <Text style={styles.courseName}>{result.period?.term_name ?? 'Periode akademik'}</Text>
            <Text style={styles.muted}>{result.period?.starts_on ?? ''} – {result.period?.ends_on ?? ''}</Text>
            <Text style={styles.muted}>{result.available ? `${result.credit_units} SKS dihitung` : result.note}</Text>
          </View>
          <Text style={styles.semesterValue}>{result.available ? result.value : '—'}</Text>
        </View>)}
      </SurfaceCard>
      <SurfaceCard>
        <SectionHeading title="Dokumen resmi" subtitle="Transkrip yang diterbitkan dan tercatat oleh institusi." />
        {documentsError && <Text style={styles.error}>{documentsError}</Text>}
        {documents.length === 0 && !documentsError && <Text style={styles.muted}>Belum ada dokumen resmi yang diterbitkan.</Text>}
        {documents.map(document => <View key={document.id} style={styles.documentRow}>
          <View style={styles.semesterInfo}>
            <Text style={styles.courseName}>{document.document_type === 'graduation_certificate' ? 'Sertifikat kelulusan institusional' : document.document_type === 'student_status_letter' ? 'Surat keterangan mahasiswa aktif' : 'Transkrip akademik resmi'}</Text>\n            <Text style={styles.muted}>{document.serial_number}</Text>
            <Text style={styles.muted}>Diterbitkan {new Date(document.issued_at).toLocaleDateString('id-ID')}</Text>
            <Text style={[styles.outcome, document.status === 'issued' ? styles.passed : styles.failed]}>
              {document.status === 'issued' ? 'BERLAKU' : 'DICABUT'}
            </Text>
          </View>
          <View style={styles.documentActions}>
            {document.status === 'issued' && <Pressable onPress={() => void Linking.openURL(document.download_url)} accessibilityRole="button">
              <Text style={styles.documentAction}>Unduh PDF</Text>
            </Pressable>}
            <Pressable onPress={() => void Linking.openURL(document.verification_url)} accessibilityRole="link">
              <Text style={styles.documentAction}>Verifikasi</Text>
            </Pressable>
          </View>
        </View>)}
      </SurfaceCard>
      {data.records.length === 0 && <SurfaceCard><Text style={styles.muted}>Belum ada nilai akhir yang dipublikasikan.</Text></SurfaceCard>}
      {data.records.map(record => <SurfaceCard key={record.final_grade_id}>
        <View style={styles.recordHeader}>
          <View style={styles.courseBlock}>
            <Text style={styles.courseCode}>{record.course_code}</Text>
            <Text style={styles.courseName}>{record.course_name}</Text>
            <Text style={styles.muted}>{record.term_name} · {record.credit_units} SKS · Percobaan ke-{record.attempt_number}</Text>
          </View>
          <View style={styles.scoreBlock}>
            <Text style={styles.score}>{record.final_score ?? '—'}</Text>
            <Text style={[styles.outcome, record.outcome === 'passed' ? styles.passed : record.outcome === 'failed' ? styles.failed : styles.pending]}>
              {record.outcome === 'passed' ? 'LULUS' : record.outcome === 'failed' ? 'TIDAK LULUS' : 'KEBIJAKAN NILAI'}
            </Text>
          </View>
        </View>
        <Text style={styles.muted}>Periode: {record.term_starts_on} – {record.term_ends_on}</Text>
        {record.revisions.length > 0 && <View style={styles.revisionBlock}>
          <Text style={styles.revisionTitle}>Riwayat koreksi nilai</Text>
          {record.revisions.map(revision => <View key={revision.revision_number} style={styles.revisionRow}>
            <Text style={styles.muted}>Revisi {revision.revision_number}: {revision.previous_score ?? '—'} → {revision.new_score}</Text>
            <Text style={styles.muted}>{revision.reason}</Text>
          </View>)}
        </View>}
      </SurfaceCard>)}
    </>}
    {!organization && <Text style={styles.muted}>Pilih institusi untuk melihat transkrip akademik.</Text>}
  </Screen>;
}
const styles = StyleSheet.create({
  eyebrow: { color: colors.primary, fontSize: 10, fontWeight: '900', letterSpacing: 1.5 },
  title: { color: colors.ink, fontSize: 25, fontWeight: '900' },
  subtitle: { color: colors.muted, fontSize: 13, lineHeight: 20 },
  summaryRow: { flexDirection: 'row', justifyContent: 'space-between', borderTopWidth: 1, borderColor: colors.line, paddingTop: spacing.md, marginTop: spacing.sm },
  metric: { color: colors.ink, fontSize: 21, fontWeight: '900' },
  label: { color: colors.muted, fontSize: 8, fontWeight: '800', marginTop: 3 },
  gpaBlock: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderTopWidth: 1, borderColor: colors.line, marginTop: spacing.md, paddingTop: spacing.md },
  gpaValue: { color: colors.primary, fontSize: 28, fontWeight: '900', marginTop: 4 },
  gpaCredits: { color: colors.muted, fontSize: 10, fontWeight: '700' },
  note: { color: colors.muted, fontSize: 10, lineHeight: 16, marginTop: spacing.md },
  semesterRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderTopWidth: 1, borderColor: colors.line, paddingVertical: spacing.sm, gap: spacing.sm },
  semesterInfo: { flex: 1, gap: 3 },
  semesterValue: { color: colors.primary, fontSize: 20, fontWeight: '900' },
  documentRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderTopWidth: 1, borderColor: colors.line, paddingVertical: spacing.sm, gap: spacing.sm },
  documentActions: { alignItems: 'flex-end', gap: 8 },
  documentAction: { color: colors.primary, fontSize: 11, fontWeight: '800' },
  recordHeader: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.sm },
  courseBlock: { flex: 1, gap: 3 },
  courseCode: { color: colors.primary, fontSize: 10, fontWeight: '900' },
  courseName: { color: colors.ink, fontSize: 13, fontWeight: '800' },
  muted: { color: colors.muted, fontSize: 10, lineHeight: 16 },
  scoreBlock: { alignItems: 'flex-end' },
  score: { color: colors.ink, fontSize: 21, fontWeight: '900' },
  outcome: { fontSize: 8, fontWeight: '900', marginTop: 3 },
  passed: { color: colors.success },
  failed: { color: colors.danger },
  pending: { color: colors.muted },
  revisionBlock: { borderTopWidth: 1, borderColor: colors.line, marginTop: spacing.sm, paddingTop: spacing.sm, gap: 5 },
  revisionTitle: { color: colors.ink, fontSize: 10, fontWeight: '900' },
  revisionRow: { gap: 2 },
  error: { color: colors.danger, fontSize: 12 },
});
