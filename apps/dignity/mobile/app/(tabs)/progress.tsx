import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';
import { Screen } from '@/components/dignity/Screen';
import { SectionHeading } from '@/components/dignity/SectionHeading';
import { SurfaceCard } from '@/components/dignity/SurfaceCard';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import { useOrganization } from '@/lib/organization/OrganizationProvider';
import { colors, radius, spacing } from '@/theme/tokens';

type Progress = {
  cohort: { code: string; admission_year: number; program_code: string; program_name: string; curriculum_code: string; curriculum_title: string };
  summary: { total_course_count: number; completed_course_count: number; total_credit_units: number; completed_credit_units: number; remaining_credit_units: number; completion_percent: number; required_total_credit_units: number; required_completed_credit_units: number; elective_total_credit_units: number; elective_completed_credit_units: number };
  courses: Array<{ course_id: string; course_code: string; course_name: string; credit_units: number; recommended_term: number; requirement: 'required' | 'elective'; status: 'completed' | 'not_completed' }>;
};
function unwrap<T>(response: unknown): T {
  if (response && typeof response === 'object' && 'data' in response) return (response as { data: T }).data;
  return response as T;
}
export default function ProgressScreen() {
  const api = useNexoraApi();
  const { organization } = useOrganization();
  const [data, setData] = useState<Progress | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    if (!organization) { setData(null); return; }
    setLoading(true); setError(null);
    try {
      const response = await api.request<Progress>('/api/v1/organizations/' + organization.id + '/academic/student/progress/');
      setData(unwrap<Progress>(response));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Progres akademik belum dapat dimuat.');
    } finally { setLoading(false); }
  }, [api, organization]);
  useEffect(() => { void load(); }, [load]);
  return <Screen>
    <Text style={styles.eyebrow}>DIGNITY ACADEMIC</Text>
    <Text style={styles.title}>Progres kelulusan</Text>
    <Text style={styles.subtitle}>Perhitungan menggunakan kurikulum angkatan dan penyelesaian akademik yang sudah diverifikasi institusi.</Text>
    {loading && <ActivityIndicator color={colors.primary} />}
    {error && <SurfaceCard><Text style={styles.error}>{error}</Text></SurfaceCard>}
    {data && <>
      <SurfaceCard>
        <SectionHeading title={data.cohort.program_name} subtitle={data.cohort.code + ' · Angkatan ' + data.cohort.admission_year} />
        <Text style={styles.muted}>{data.cohort.curriculum_code} · {data.cohort.curriculum_title}</Text>
        <View style={styles.progressTrack}><View style={[styles.progressFill, { width: String(Math.min(100, data.summary.completion_percent)) + '%' }]} /></View>
        <View style={styles.metricRow}><Text style={styles.percent}>{data.summary.completion_percent}%</Text><Text style={styles.muted}>{data.summary.completed_credit_units} dari {data.summary.total_credit_units} SKS</Text></View>
        <View style={styles.metricGrid}>
          <View><Text style={styles.metric}>{data.summary.completed_course_count}/{data.summary.total_course_count}</Text><Text style={styles.label}>MATA KULIAH SELESAI</Text></View>
          <View><Text style={styles.metric}>{data.summary.remaining_credit_units}</Text><Text style={styles.label}>SKS TERSISA</Text></View>
        </View>
      </SurfaceCard>
      <SurfaceCard>
        <SectionHeading title="Persyaratan kurikulum" subtitle="Wajib dan pilihan dihitung terpisah." />
        <View style={styles.requirementRow}><Text style={styles.courseName}>Mata kuliah wajib</Text><Text style={styles.credit}>{data.summary.required_completed_credit_units}/{data.summary.required_total_credit_units} SKS</Text></View>
        <View style={styles.requirementRow}><Text style={styles.courseName}>Mata kuliah pilihan</Text><Text style={styles.credit}>{data.summary.elective_completed_credit_units}/{data.summary.elective_total_credit_units} SKS</Text></View>
      </SurfaceCard>
      <SurfaceCard>
        <SectionHeading title="Daftar mata kuliah" subtitle="Selesai hanya jika bukti kelulusan sudah diverifikasi." />
        {data.courses.map(course => <View key={course.course_id} style={styles.courseRow}>
          <View style={{ flex: 1, gap: 3 }}><Text style={styles.courseName}>{course.course_code} · {course.course_name}</Text><Text style={styles.muted}>Semester {course.recommended_term} · {course.credit_units} SKS · {course.requirement === 'required' ? 'Wajib' : 'Pilihan'}</Text></View>
          <Text style={[styles.status, course.status === 'completed' ? styles.done : styles.pending]}>{course.status === 'completed' ? 'SELESAI' : 'BELUM'}</Text>
        </View>)}
      </SurfaceCard>
      <Text style={styles.disclaimer}>Ringkasan ini bukan keputusan kelulusan atau penerbitan ijazah. Pemeriksaan syarat akhir tetap dilakukan institusi.</Text>
    </>}
    {!organization && <Text style={styles.muted}>Pilih institusi untuk melihat progres akademik.</Text>}
  </Screen>;
}
const styles = StyleSheet.create({
  eyebrow: { color: colors.primary, fontSize: 10, fontWeight: '900', letterSpacing: 1.5 },
  title: { color: colors.ink, fontSize: 25, fontWeight: '900' },
  subtitle: { color: colors.muted, fontSize: 13, lineHeight: 20 },
  muted: { color: colors.muted, fontSize: 11, lineHeight: 17 },
  progressTrack: { height: 10, borderRadius: radius.pill, backgroundColor: colors.surfaceMuted, overflow: 'hidden', marginTop: spacing.md },
  progressFill: { height: '100%', borderRadius: radius.pill, backgroundColor: colors.primary },
  metricRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 9 },
  percent: { color: colors.primary, fontSize: 24, fontWeight: '900' },
  metricGrid: { flexDirection: 'row', gap: 35, borderTopWidth: 1, borderColor: colors.line, paddingTop: 13, marginTop: 13 },
  metric: { color: colors.ink, fontSize: 18, fontWeight: '900' },
  label: { color: colors.muted, fontSize: 8, fontWeight: '800', marginTop: 3 },
  requirementRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 10, borderBottomWidth: 1, borderColor: colors.line },
  courseRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 11, borderBottomWidth: 1, borderColor: colors.line },
  courseName: { color: colors.ink, fontSize: 11, fontWeight: '800' },
  credit: { color: colors.ink, fontSize: 11, fontWeight: '800' },
  status: { fontSize: 8, fontWeight: '900' },
  done: { color: colors.success },
  pending: { color: colors.muted },
  error: { color: colors.danger, fontSize: 12 },
  disclaimer: { color: colors.muted, fontSize: 10, lineHeight: 16 },
});
