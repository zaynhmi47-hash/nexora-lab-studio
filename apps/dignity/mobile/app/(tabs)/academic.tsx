import { useCallback, useEffect, useMemo, useState } from 'react';
import { useRouter } from 'expo-router';
import { Alert, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/dignity/Screen';
import { SectionHeading } from '@/components/dignity/SectionHeading';
import { SurfaceCard } from '@/components/dignity/SurfaceCard';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import { useOrganization } from '@/lib/organization/OrganizationProvider';
import { colors, radius, spacing } from '@/theme/tokens';

type Program = { id: string; code: string; name: string };
type Course = { id: string; code: string; name: string; credit_units: number; is_active?: boolean };
type CurriculumVersion = {
  id: string; program_id: string; program_code: string; program_name: string;
  code: string; title: string; status: 'draft' | 'published' | 'retired';
  effective_from: string | null; effective_until: string | null; course_count: number;
  published_at: string | null; retired_at: string | null;
};
type CurriculumCourse = {
  id: string; course_id: string; course_code: string; course_name: string;
  course_credit_units: number; recommended_term: number; credit_units: number;
  requirement: 'required' | 'elective';
};
type AcademicCohort = {
  id: string; program_id: string; program_code: string; program_name: string;
  curriculum_version_id: string; curriculum_code: string; curriculum_title: string;
  admission_year: number; code: string; name: string; is_active: boolean; student_count: number;
};
type CurriculumValidation = {
  version_id: string; version_code: string; status: 'draft' | 'published' | 'retired';
  is_publishable: boolean;
  summary: {
    course_count: number; total_credit_units: number;
    required_course_count: number; required_credit_units: number;
    elective_course_count: number; elective_credit_units: number; semester_count: number;
  };
  semester_distribution: Array<{
    term: number; course_count: number; total_credit_units: number;
    required_credit_units: number; elective_credit_units: number;
  }>;
  warnings: Array<{ code: string; message: string; semesters?: number[] }>;
  errors: Array<{ code: string; message: string }>;
};

function payload<T>(response: unknown): T {
  if (response && typeof response === 'object' && 'data' in response) return (response as { data: T }).data;
  return response as T;
}

function ActionButton({ label, onPress, disabled = false, tone = 'primary' }: {
  label: string; onPress: () => void; disabled?: boolean; tone?: 'primary' | 'muted' | 'danger';
}) {
  return <Pressable disabled={disabled} onPress={onPress} style={[styles.action, tone === 'muted' && styles.actionMuted, tone === 'danger' && styles.actionDanger, disabled && styles.disabled]}>
    <Text style={[styles.actionText, tone !== 'primary' && styles.actionTextDark]}>{label}</Text>
  </Pressable>;
}

export default function AcademicScreen() {
  const api = useNexoraApi();
  const router = useRouter();
  const { organization } = useOrganization();
  const [programs, setPrograms] = useState<Program[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [versions, setVersions] = useState<CurriculumVersion[]>([]);
  const [cohorts, setCohorts] = useState<AcademicCohort[]>([]);
  const [cohortYear, setCohortYear] = useState('2027');
  const [entries, setEntries] = useState<CurriculumCourse[]>([]);
  const [validation, setValidation] = useState<CurriculumValidation | null>(null);
  const [validationLoading, setValidationLoading] = useState(false);
  const [programId, setProgramId] = useState<string | null>(null);
  const [versionId, setVersionId] = useState<string | null>(null);
  const [versionCode, setVersionCode] = useState('');
  const [versionTitle, setVersionTitle] = useState('');
  const [recommendedTerm, setRecommendedTerm] = useState('1');
  const [creditUnits, setCreditUnits] = useState('3');
  const [requirement, setRequirement] = useState<'required' | 'elective'>('required');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const selectedProgram = programs.find(item => item.id === programId) ?? null;
  const selectedVersion = versions.find(item => item.id === versionId) ?? null;
  const availableCourses = useMemo(
    () => courses.filter(course => !entries.some(entry => entry.course_id === course.id)),
    [courses, entries],
  );

  const load = useCallback(async () => {
    if (!organization) {
      setPrograms([]); setCourses([]); setVersions([]); setCohorts([]); setEntries([]);
      setProgramId(null); setVersionId(null);
      return;
    }
    setLoading(true); setError(null);
    try {
      const root = `/api/v1/organizations/${organization.id}/academic`;
      const [programResponse, courseResponse, versionResponse, cohortResponse] = await Promise.all([
        api.request<Program[]>(`${root}/programs/`),
        api.request<Course[]>(`${root}/courses/`),
        api.request<CurriculumVersion[]>(`${root}/curriculum-versions/`),
        api.request<AcademicCohort[]>(`${root}/cohorts/`),
      ]);
      const nextPrograms = payload<Program[]>(programResponse);
      const nextCourses = payload<Course[]>(courseResponse);
      const nextVersions = payload<CurriculumVersion[]>(versionResponse);
      const nextCohorts = payload<AcademicCohort[]>(cohortResponse);
      const safePrograms = Array.isArray(nextPrograms) ? nextPrograms : [];
      const safeCourses = Array.isArray(nextCourses) ? nextCourses.filter(item => item.is_active !== false) : [];
      const safeVersions = Array.isArray(nextVersions) ? nextVersions : [];
      const safeCohorts = Array.isArray(nextCohorts) ? nextCohorts : [];
      setPrograms(safePrograms);
      setCourses(safeCourses);
      setVersions(safeVersions);
      setCohorts(safeCohorts);
      setProgramId(current => current && safePrograms.some(item => item.id === current) ? current : safePrograms[0]?.id ?? null);
      setVersionId(current => {
        const targetProgramId = safePrograms.find(item => item.id === programId)?.id ?? safePrograms[0]?.id;
        const currentVersion = safeVersions.find(item => item.id === current && item.program_id === targetProgramId);
        return currentVersion?.id ?? safeVersions.find(item => item.program_id === targetProgramId)?.id ?? null;
      });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Gagal memuat data kurikulum.');
    } finally { setLoading(false); }
  }, [api, organization, programId]);

  const loadEntries = useCallback(async () => {
    if (!organization || !versionId) { setEntries([]); return; }
    try {
      const response = await api.request<CurriculumCourse[]>(
        `/api/v1/organizations/${organization.id}/academic/curriculum-versions/${versionId}/courses/`,
      );
      const next = payload<CurriculumCourse[]>(response);
      setEntries(Array.isArray(next) ? next : []);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Gagal memuat mata kuliah kurikulum.');
    }
  }, [api, organization, versionId]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { void loadEntries(); }, [loadEntries]);
  useEffect(() => { setValidation(null); }, [versionId]);

  const runValidation = useCallback(async () => {
    if (!organization || !selectedVersion) return;
    setValidationLoading(true); setError(null); setNotice(null);
    try {
      const response = await api.request<CurriculumValidation>(
        `/api/v1/organizations/${organization.id}/academic/curriculum-versions/${selectedVersion.id}/validation/`,
      );
      const report = payload<CurriculumValidation>(response);
      setValidation(report);
      setNotice(report.is_publishable
        ? 'Pemeriksaan selesai. Draft dapat dipublikasikan.'
        : 'Pemeriksaan selesai. Masih ada masalah yang harus diperbaiki.');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Gagal memeriksa kurikulum.');
    } finally { setValidationLoading(false); }
  }, [api, organization, selectedVersion]);

  const createDraft = useCallback(async () => {
    if (!organization || !programId) { setError('Pilih program studi terlebih dahulu.'); return; }
    if (!versionCode.trim() || !versionTitle.trim()) { setError('Kode dan nama versi kurikulum wajib diisi.'); return; }
    setSaving(true); setError(null); setNotice(null);
    try {
      const response = await api.request<CurriculumVersion>(
        `/api/v1/organizations/${organization.id}/academic/curriculum-versions/`,
        { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ program_id: programId, code: versionCode.trim(), title: versionTitle.trim() }) },
      );
      const created = payload<CurriculumVersion>(response);
      setVersionCode(''); setVersionTitle('');
      setVersionId(created.id);
      setNotice('Versi kurikulum draft berhasil dibuat.');
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Gagal membuat versi kurikulum.');
    } finally { setSaving(false); }
  }, [api, load, organization, programId, versionCode, versionTitle]);

  const createCohort = useCallback(async () => {
    if (!organization || !selectedProgram || !selectedVersion || selectedVersion.status !== 'published') {
      setError('Pilih program studi dan versi kurikulum yang sudah dipublikasikan.');
      return;
    }
    const year = Number(cohortYear);
    if (!Number.isInteger(year) || year < 2000 || year > 2200) {
      setError('Tahun masuk harus antara 2000 dan 2200.');
      return;
    }
    setSaving(true); setError(null); setNotice(null);
    try {
      const code = `${selectedProgram.code}-${year}`;
      await api.request<AcademicCohort>(
        `/api/v1/organizations/${organization.id}/academic/cohorts/`,
        { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
          program_id: selectedProgram.id,
          curriculum_version_id: selectedVersion.id,
          admission_year: year,
          code,
          name: `${selectedProgram.name} Angkatan ${year}`,
        }) },
      );
      setNotice(`Angkatan ${year} berhasil dihubungkan ke kurikulum ${selectedVersion.code}.`);
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Gagal membuat angkatan.');
    } finally { setSaving(false); }
  }, [api, cohortYear, load, organization, selectedProgram, selectedVersion]);

  const addCourse = useCallback(async (course: Course) => {
    if (!organization || !selectedVersion || selectedVersion.status !== 'draft') return;
    const term = Number(recommendedTerm); const credits = Number(creditUnits);
    if (!Number.isInteger(term) || term < 1 || term > 16 || !Number.isInteger(credits) || credits < 1 || credits > 12) {
      setError('Semester harus 1–16 dan SKS harus 1–12.'); return;
    }
    setSaving(true); setError(null); setNotice(null);
    try {
      await api.request(
        `/api/v1/organizations/${organization.id}/academic/curriculum-versions/${selectedVersion.id}/courses/`,
        { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ course_id: course.id, recommended_term: term, credit_units: credits, requirement }) },
      );
      setValidation(null);
      setNotice(`${course.code} ditambahkan ke draft kurikulum. Jalankan pemeriksaan ulang sebelum publikasi.`);
      await Promise.all([loadEntries(), load()]);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Gagal menambahkan mata kuliah.');
    } finally { setSaving(false); }
  }, [api, creditUnits, load, loadEntries, organization, recommendedTerm, requirement, selectedVersion]);

  const lifecycle = useCallback((action: 'publish' | 'retire') => {
    if (!organization || !selectedVersion) return;
    const publish = action === 'publish';
    if (publish && validation?.version_id !== selectedVersion.id) {
      setError('Jalankan pemeriksaan kurikulum terlebih dahulu sebelum publikasi.');
      return;
    }
    if (publish && !validation?.is_publishable) {
      setError(validation?.errors.map(item => item.message).join(' ') || 'Kurikulum belum lolos pemeriksaan.');
      return;
    }
    Alert.alert(
      publish ? 'Publikasikan kurikulum?' : 'Pensiunkan kurikulum?',
      publish
        ? 'Versi ini akan menjadi referensi resmi. Mata kuliah dan metadata versi tidak dapat diubah setelah publikasi.'
        : 'Versi ini akan ditandai retired. Riwayat akademik yang menggunakannya tetap dipertahankan.',
      [{ text: 'Batal', style: 'cancel' }, { text: publish ? 'Publikasikan' : 'Pensiunkan', style: publish ? 'default' : 'destructive', onPress: () => {
        void (async () => {
          setSaving(true); setError(null); setNotice(null);
          try {
            const response = await api.request<CurriculumVersion>(
              `/api/v1/organizations/${organization.id}/academic/curriculum-versions/${selectedVersion.id}/${action}/`,
              { method: 'POST' },
            );
            const updated = payload<CurriculumVersion>(response);
            setNotice(publish ? 'Kurikulum berhasil dipublikasikan.' : 'Kurikulum berhasil dipensiunkan.');
            await load();
            setVersionId(updated.id);
          } catch (cause) {
            setError(cause instanceof Error ? cause.message : 'Perubahan status kurikulum gagal.');
          } finally { setSaving(false); }
        })();
      }}],
    );
  }, [api, load, organization, selectedVersion, validation]);

  return <Screen>
    <Text style={styles.eyebrow}>DIGNITY ACADEMIC</Text>
    <Text style={styles.title}>Curriculum management</Text>
    <Text style={styles.subtitle}>Kelola versi kurikulum institusi dengan status draft, published, dan retired. Versi yang dipublikasikan tidak dapat diubah.</Text>

    {!organization ? <SurfaceCard><Text style={styles.muted}>Hubungkan atau pilih institusi untuk mengelola kurikulum.</Text></SurfaceCard> : <>
      <SurfaceCard>
        <SectionHeading title="Program studi" subtitle={organization.name} />
        {programs.length === 0 ? <Text style={styles.muted}>Belum ada program studi. Tambahkan melalui pengelolaan Academic Program.</Text> : <View style={styles.chips}>
          {programs.map(program => <Pressable key={program.id} onPress={() => {
            setProgramId(program.id);
            setVersionId(versions.find(item => item.program_id === program.id)?.id ?? null);
          }} style={[styles.chip, program.id === programId && styles.chipSelected]}>
            <Text style={[styles.chipText, program.id === programId && styles.chipTextSelected]}>{program.code} · {program.name}</Text>
          </Pressable>)}
        </View>}
      </SurfaceCard>

      <SurfaceCard>
        <SectionHeading title="Buat versi kurikulum" subtitle="Versi baru selalu dimulai sebagai draft." />
        <TextInput value={versionCode} onChangeText={setVersionCode} placeholder="Kode versi, contoh: 2027" autoCapitalize="none" style={styles.input} />
        <TextInput value={versionTitle} onChangeText={setVersionTitle} placeholder="Nama versi, contoh: Kurikulum 2027" style={styles.input} />
        <ActionButton label={saving ? 'Menyimpan…' : 'Buat draft'} onPress={() => void createDraft()} disabled={saving || !selectedProgram} />
      </SurfaceCard>

      <SurfaceCard>
        <SectionHeading title="Daftar versi" subtitle={`${versions.filter(item => !programId || item.program_id === programId).length} versi terdaftar`} />
        {versions.filter(item => !programId || item.program_id === programId).map(version => <Pressable key={version.id} onPress={() => setVersionId(version.id)} style={[styles.versionRow, version.id === versionId && styles.versionSelected]}>
          <View style={{ flex: 1, gap: 3 }}>
            <Text style={styles.versionTitle}>{version.code} · {version.title}</Text>
            <Text style={styles.muted}>{version.course_count} mata kuliah · {version.program_code}</Text>
          </View>
          <Text style={[styles.status, version.status === 'published' ? styles.statusPublished : version.status === 'retired' ? styles.statusRetired : styles.statusDraft]}>{version.status.toUpperCase()}</Text>
        </Pressable>)}
        {versions.length === 0 && <Text style={styles.muted}>Belum ada versi kurikulum.</Text>}
      </SurfaceCard>

      <SurfaceCard>
        <SectionHeading title="Angkatan mahasiswa" subtitle="Setiap angkatan memakai satu versi kurikulum terpublikasi." />
        <TextInput value={cohortYear} onChangeText={setCohortYear} keyboardType="number-pad" placeholder="Tahun masuk, contoh: 2027" style={styles.input} />
        <Text style={styles.muted}>
          Kurikulum terpilih: {selectedVersion?.status === 'published' ? `${selectedVersion.code} · ${selectedVersion.title}` : 'Pilih versi yang sudah dipublikasikan dari daftar versi.'}
        </Text>
        <ActionButton label={saving ? 'Menyimpan…' : 'Buat angkatan dari kurikulum'} onPress={() => void createCohort()} disabled={saving || !selectedProgram || selectedVersion?.status !== 'published'} />
        {cohorts.filter(item => !programId || item.program_id === programId).map(item => (
          <View key={item.id} style={styles.versionRow}>
            <View style={{ flex: 1, gap: 3 }}>
              <Text style={styles.versionTitle}>{item.code} · {item.name || item.program_name}</Text>
              <Text style={styles.muted}>Masuk {item.admission_year} · Kurikulum {item.curriculum_code} · {item.student_count} mahasiswa terdaftar</Text>
            </View>
            <Text style={[styles.status, item.is_active ? styles.statusPublished : styles.statusRetired]}>{item.is_active ? 'AKTIF' : 'NONAKTIF'}</Text>
          </View>
        ))}
        {cohorts.length === 0 && <Text style={styles.muted}>Belum ada angkatan yang ditautkan ke kurikulum.</Text>}
        {cohorts.length > 0 && <ActionButton label="Buka dashboard verifikasi yudisium" tone="muted" onPress={() => router.push("/yudisium")} />}
      </SurfaceCard>

      {selectedVersion && selectedVersion.program_id === programId && <SurfaceCard>
        <SectionHeading title={selectedVersion.title} subtitle={`Versi ${selectedVersion.code} · ${selectedVersion.status}`} />
        <Text style={styles.muted}>{entries.length} mata kuliah terpetakan.</Text>
        {entries.map(entry => <View key={entry.id} style={styles.courseRow}>
          <View style={{ flex: 1 }}>
            <Text style={styles.courseTitle}>{entry.course_code} · {entry.course_name}</Text>
            <Text style={styles.muted}>Semester {entry.recommended_term} · {entry.credit_units} SKS · {entry.requirement}</Text>
          </View>
        </View>)}
        {selectedVersion.status === 'draft' && <ActionButton
          label={validationLoading ? 'Memeriksa…' : 'Periksa kurikulum'}
          tone="muted"
          onPress={() => void runValidation()}
          disabled={saving || validationLoading}
        />}
        {validation?.version_id === selectedVersion.id && <View style={styles.validationPanel}>
          <Text style={styles.validationTitle}>Hasil pemeriksaan</Text>
          <View style={styles.validationStats}>
            <Text style={styles.validationStat}>{validation.summary.course_count} mata kuliah</Text>
            <Text style={styles.validationStat}>{validation.summary.total_credit_units} total SKS</Text>
            <Text style={styles.validationStat}>{validation.summary.semester_count} semester</Text>
          </View>
          <Text style={styles.muted}>Wajib: {validation.summary.required_course_count} mata kuliah · {validation.summary.required_credit_units} SKS</Text>
          <Text style={styles.muted}>Pilihan: {validation.summary.elective_course_count} mata kuliah · {validation.summary.elective_credit_units} SKS</Text>
          {validation.semester_distribution.map(item => <Text key={item.term} style={styles.muted}>
            Semester {item.term}: {item.course_count} mata kuliah · {item.total_credit_units} SKS
          </Text>)}
          {validation.errors.map(item => <Text key={item.code} style={styles.validationError}>• {item.message}</Text>)}
          {validation.warnings.map(item => <Text key={item.code} style={styles.validationWarning}>• {item.message}</Text>)}
          {validation.errors.length === 0 && validation.warnings.length === 0 && <Text style={styles.notice}>Tidak ada peringatan pemeriksaan.</Text>}
        </View>}
        {selectedVersion.status === 'draft' && <>
          <Text style={styles.fieldLabel}>Tambahkan mata kuliah dari katalog</Text>
          <View style={styles.fieldRow}>
            <TextInput value={recommendedTerm} onChangeText={setRecommendedTerm} keyboardType="number-pad" placeholder="Semester" style={[styles.input, styles.smallInput]} />
            <TextInput value={creditUnits} onChangeText={setCreditUnits} keyboardType="number-pad" placeholder="SKS" style={[styles.input, styles.smallInput]} />
          </View>
          <View style={styles.chips}>
            <Pressable onPress={() => setRequirement('required')} style={[styles.chip, requirement === 'required' && styles.chipSelected]}><Text style={[styles.chipText, requirement === 'required' && styles.chipTextSelected]}>Wajib</Text></Pressable>
            <Pressable onPress={() => setRequirement('elective')} style={[styles.chip, requirement === 'elective' && styles.chipSelected]}><Text style={[styles.chipText, requirement === 'elective' && styles.chipTextSelected]}>Pilihan</Text></Pressable>
          </View>
          {availableCourses.map(course => <View key={course.id} style={styles.courseRow}>
            <View style={{ flex: 1 }}><Text style={styles.courseTitle}>{course.code} · {course.name}</Text><Text style={styles.muted}>Katalog: {course.credit_units} SKS</Text></View>
            <Pressable disabled={saving} onPress={() => void addCourse(course)} style={styles.addButton}><Ionicons name="add" size={17} color={colors.primaryDark} /><Text style={styles.addText}>Tambah</Text></Pressable>
          </View>)}
          {availableCourses.length === 0 && <Text style={styles.muted}>Semua mata kuliah katalog sudah ditambahkan atau katalog masih kosong.</Text>}
          <ActionButton label={saving ? 'Memproses…' : 'Publikasikan versi'} onPress={() => lifecycle('publish')} disabled={saving || entries.length === 0 || validationLoading || validation?.version_id !== selectedVersion.id || !validation?.is_publishable} />
        </>}
        {selectedVersion.status === 'published' && <ActionButton label="Pensiunkan versi" tone="danger" onPress={() => lifecycle('retire')} disabled={saving} />}
        {selectedVersion.status === 'retired' && <Text style={styles.muted}>Versi ini sudah pensiun. Riwayatnya tetap tersimpan dan tidak dapat diaktifkan kembali.</Text>}
      </SurfaceCard>}
    </>}

    {loading && <Text style={styles.muted}>Memuat data akademik…</Text>}
    {error && <Text style={styles.error}>{error}</Text>}
    {notice && <Text style={styles.notice}>{notice}</Text>}
  </Screen>;
}

const styles = StyleSheet.create({
  eyebrow: { color: colors.primary, fontSize: 10, fontWeight: '900', letterSpacing: 1.5 },
  title: { color: colors.ink, fontSize: 25, lineHeight: 31, fontWeight: '900' },
  subtitle: { color: colors.muted, fontSize: 13, lineHeight: 20, marginBottom: spacing.sm },
  muted: { color: colors.muted, fontSize: 12, lineHeight: 18 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: spacing.sm },
  chip: { borderWidth: 1, borderColor: colors.line, borderRadius: radius.pill, paddingHorizontal: 12, paddingVertical: 8 },
  chipSelected: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  chipText: { color: colors.muted, fontSize: 11, fontWeight: '700' },
  chipTextSelected: { color: colors.primaryDark },
  input: { minHeight: 44, borderWidth: 1, borderColor: colors.line, borderRadius: radius.medium, paddingHorizontal: 12, color: colors.ink, marginTop: spacing.sm, backgroundColor: colors.surface },
  action: { alignSelf: 'flex-start', backgroundColor: colors.primary, borderRadius: radius.pill, paddingHorizontal: 16, paddingVertical: 11, marginTop: spacing.md },
  actionMuted: { backgroundColor: colors.surfaceMuted },
  actionDanger: { backgroundColor: colors.roseSoft },
  actionText: { color: '#fff', fontSize: 12, fontWeight: '800' },
  actionTextDark: { color: colors.ink },
  disabled: { opacity: 0.45 },
  versionRow: { flexDirection: 'row', alignItems: 'center', gap: 10, borderBottomWidth: 1, borderColor: colors.line, paddingVertical: 12 },
  versionSelected: { backgroundColor: colors.primarySoft, paddingHorizontal: 10, borderRadius: radius.small },
  versionTitle: { color: colors.ink, fontSize: 13, fontWeight: '800' },
  status: { fontSize: 9, fontWeight: '900', letterSpacing: 0.5 },
  statusDraft: { color: '#9A6B24' },
  statusPublished: { color: colors.success },
  statusRetired: { color: colors.muted },
  courseRow: { flexDirection: 'row', alignItems: 'center', gap: 10, borderBottomWidth: 1, borderColor: colors.line, paddingVertical: 10 },
  validationPanel: { marginTop: spacing.md, padding: spacing.md, borderWidth: 1, borderColor: colors.line, borderRadius: radius.medium, gap: 6, backgroundColor: colors.surfaceMuted },
  validationTitle: { color: colors.ink, fontSize: 13, fontWeight: '900' },
  validationStats: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  validationStat: { color: colors.primaryDark, fontSize: 11, fontWeight: '800' },
  validationError: { color: colors.danger, fontSize: 11, lineHeight: 17 },
  validationWarning: { color: '#9A6B24', fontSize: 11, lineHeight: 17 },
  courseTitle: { color: colors.ink, fontSize: 12, fontWeight: '800' },
  fieldLabel: { color: colors.ink, fontSize: 12, fontWeight: '800', marginTop: spacing.lg },
  fieldRow: { flexDirection: 'row', gap: 10 },
  smallInput: { flex: 1 },
  addButton: { flexDirection: 'row', alignItems: 'center', gap: 3, borderRadius: radius.pill, backgroundColor: colors.primarySoft, paddingHorizontal: 10, paddingVertical: 8 },
  addText: { color: colors.primaryDark, fontSize: 11, fontWeight: '800' },
  error: { color: colors.danger, fontSize: 12, lineHeight: 18 },
  notice: { color: colors.success, fontSize: 12, lineHeight: 18 },
});
