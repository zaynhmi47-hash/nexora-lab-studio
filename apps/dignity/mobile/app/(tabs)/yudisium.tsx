import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Linking, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { Screen } from '@/components/dignity/Screen';
import { SectionHeading } from '@/components/dignity/SectionHeading';
import { SurfaceCard } from '@/components/dignity/SurfaceCard';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import { useOrganization } from '@/lib/organization/OrganizationProvider';
import { colors, spacing } from '@/theme/tokens';

type Cohort = { id: string; code: string; program_name: string; admission_year: number };
type EvidenceRow = { id: string; requirement_id: string; requirement_label: string; version: number; status: 'pending' | 'verified' | 'rejected'; filename: string; size_bytes: number; submitted_at: string; reviewer_note: string };
type EvidenceDashboard = { cohort: { id: string; code: string; program_name: string }; summary: { student_count: number; requirements_count: number; pending_reviews: number; missing_submissions: number }; students: { membership_id: string; email: string; evidence: EvidenceRow[] }[] };
type Committee = { id: string; membership_id: string; email: string; role: 'chair' | 'secretary' | 'member'; attendance: 'pending' | 'present' | 'absent'; attendance_note: string };
type Session = {
  id: string; cohort_id: string; cohort_code: string; title: string; scheduled_at: string;
  location: string; meeting_url: string; quorum_required: number;
  status: 'draft' | 'scheduled' | 'completed' | 'cancelled'; minutes: string;
  attendance: { committee_total: number; present: number; pending: number; absent: number; quorum_met: boolean; chair_present: boolean };
  committee: Committee[];
};
function jsonRequest(method: 'POST' | 'PATCH', body: Record<string, unknown>): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
}
function unwrap<T>(response: unknown): T {
  if (response && typeof response === 'object' && 'data' in response) return (response as { data: T }).data;
  return response as T;
}
export default function YudisiumScreen() {
  const api = useNexoraApi();
  const { organization } = useOrganization();
  const [cohorts, setCohorts] = useState<Cohort[]>([]);
  const [cohortId, setCohortId] = useState('');
  const [sessions, setSessions] = useState<Session[]>([]);
  const [selected, setSelected] = useState<Session | null>(null);
  const [title, setTitle] = useState('Sidang Yudisium');
  const [scheduledAt, setScheduledAt] = useState(new Date(Date.now() + 86400000).toISOString());
  const [location, setLocation] = useState('');
  const [quorum, setQuorum] = useState('3');
  const [membershipId, setMembershipId] = useState('');
  const [committeeRole, setCommitteeRole] = useState<'chair' | 'secretary' | 'member'>('member');
  const [minutes, setMinutes] = useState('');
  const [loading, setLoading] = useState(false);
  const [evidenceDashboard, setEvidenceDashboard] = useState<EvidenceDashboard | null>(null);
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [reviewingEvidence, setReviewingEvidence] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!organization) return;
    setLoading(true);
    try {
      const response = await api.request<Cohort[]>(`/api/v1/organizations/${organization.id}/academic/cohorts/`);
      const items = unwrap<Cohort[]>(response);
      setCohorts(items);
      const activeId = items.some(item => item.id === cohortId) ? cohortId : items[0]?.id ?? '';
      setCohortId(activeId);
      if (activeId) {
        const sessionResponse = await api.request<Session[]>(`/api/v1/organizations/${organization.id}/academic/cohorts/${activeId}/yudisium-sessions/`);
        const rows = unwrap<Session[]>(sessionResponse);
        setSessions(rows);
        if (selected) {
          const refreshed = rows.find(item => item.id === selected.id);
          setSelected(refreshed ?? null);
        }
      } else {
        setSessions([]);
        setSelected(null);
      }
    } catch (cause) {
      Alert.alert('Data yudisium gagal dimuat', cause instanceof Error ? cause.message : 'Periksa akses akademik Anda.');
    } finally { setLoading(false); }
  }, [api, organization, cohortId, selected?.id]);
  useEffect(() => { void load(); }, [load]);

  const loadEvidenceDashboard = useCallback(async () => {
    if (!organization || !cohortId) { setEvidenceDashboard(null); return; }
    try {
      const response = await api.request<EvidenceDashboard>(
        `/api/v1/organizations/${organization.id}/academic/cohorts/${cohortId}/graduation-evidence-dashboard/`,
      );
      setEvidenceDashboard(unwrap<EvidenceDashboard>(response));
    } catch {
      // Students and users without academic.manage must not see the staff review dashboard.
      setEvidenceDashboard(null);
    }
  }, [api, organization, cohortId]);
  useEffect(() => { void loadEvidenceDashboard(); }, [loadEvidenceDashboard]);

  const openEvidence = async (evidence: EvidenceRow) => {
    if (!organization) return;
    try {
      const response = await api.request<{ url: string }>(
        '/api/v1/organizations/' + organization.id + '/academic/graduation-evidence/' + evidence.id + '/access/',
      );
      const access = unwrap<{ url: string }>(response);
      await Linking.openURL(access.url);
    } catch (cause) {
      Alert.alert('File tidak dapat dibuka', cause instanceof Error ? cause.message : 'Tautan bukti tidak tersedia.');
    }
  };

  const reviewEvidence = async (evidence: EvidenceRow, decision: 'verified' | 'rejected') => {
    if (!organization) return;
    setReviewingEvidence(evidence.id);
    try {
      await api.request(
        `/api/v1/organizations/${organization.id}/academic/graduation-evidence/${evidence.id}/review/`,
        jsonRequest('POST', { decision, reviewer_note: reviewNotes[evidence.id] ?? '' }),
      );
      await loadEvidenceDashboard();
      Alert.alert('Review tersimpan', decision === 'verified' ? 'Bukti ditandai terverifikasi.' : 'Bukti ditolak dan mahasiswa dapat mengunggah ulang.');
    } catch (cause) {
      Alert.alert('Review gagal', cause instanceof Error ? cause.message : 'Bukti tidak dapat ditinjau.');
    } finally {
      setReviewingEvidence(null);
    }
  };

  const refreshSession = async (sessionId: string) => {
    if (!organization) return;
    const response = await api.request<Session>(`/api/v1/organizations/${organization.id}/academic/yudisium-sessions/${sessionId}/`);
    const session = unwrap<Session>(response);
    setSelected(session);
    setSessions(current => current.map(item => item.id === session.id ? session : item));
  };
  const createSession = async () => {
    if (!organization || !cohortId) return;
    try {
      await api.request(`/api/v1/organizations/${organization.id}/academic/cohorts/${cohortId}/yudisium-sessions/`, jsonRequest('POST', { title, scheduled_at: scheduledAt, location, quorum_required: Number(quorum) }));
      await load();
      Alert.alert('Sidang dibuat', 'Jadwal yudisium tersimpan.');
    } catch (cause) { Alert.alert('Gagal membuat sidang', cause instanceof Error ? cause.message : 'Periksa data jadwal.'); }
  };
  const addMember = async () => {
    if (!organization || !selected || !membershipId.trim()) return;
    try {
      await api.request(`/api/v1/organizations/${organization.id}/academic/yudisium-sessions/${selected.id}/committee/`, jsonRequest('POST', { email: membershipId.trim(), role: committeeRole }));
      setMembershipId('');
      await refreshSession(selected.id);
    } catch (cause) { Alert.alert('Gagal menambah panitia', cause instanceof Error ? cause.message : 'Pastikan email terdaftar sebagai anggota aktif institusi.'); }
  };
  const setAttendance = async (member: Committee, attendance: 'present' | 'absent') => {
    if (!organization || !selected) return;
    try {
      await api.request(`/api/v1/organizations/${organization.id}/academic/yudisium-sessions/${selected.id}/committee/${member.id}/attendance/`, jsonRequest('PATCH', { attendance }));
      await refreshSession(selected.id);
    } catch (cause) { Alert.alert('Gagal memperbarui kehadiran', cause instanceof Error ? cause.message : 'Periksa status sidang.'); }
  };
  const completeSession = async () => {
    if (!organization || !selected) return;
    try {
      await api.request(`/api/v1/organizations/${organization.id}/academic/yudisium-sessions/${selected.id}/`, jsonRequest('PATCH', { status: 'completed', minutes }));
      await refreshSession(selected.id);
      Alert.alert('Sidang diselesaikan', 'Kuorum dan berita acara telah tervalidasi.');
    } catch (cause) { Alert.alert('Sidang belum dapat diselesaikan', cause instanceof Error ? cause.message : 'Pastikan ketua hadir, kuorum terpenuhi, dan berita acara terisi.'); }
  };

  return <Screen>
    <Text style={styles.eyebrow}>DIGNITY · ACADEMIC OPERATIONS</Text>
    <Text style={styles.title}>Manajemen yudisium</Text>
    <Text style={styles.subtitle}>Jadwal, susunan panitia, kehadiran, kuorum, dan berita acara. Akses memerlukan izin academic.manage.</Text>
    {loading && <ActivityIndicator color={colors.primary} />}
    <SurfaceCard>
      <SectionHeading title="Pilih angkatan" subtitle="Sidang yudisium dikelola per angkatan." />
      {cohorts.map(item => <Pressable key={item.id} onPress={() => { setCohortId(item.id); setSelected(null); }} style={[styles.cohort, cohortId === item.id && styles.selected]}>
        <Text style={styles.fieldLabel}>{item.program_name} · {item.admission_year}</Text>
        <Text style={styles.muted}>{item.code}</Text>
      </Pressable>)}
      {!cohorts.length && <Text style={styles.muted}>Belum ada angkatan aktif atau akun tidak memiliki akses akademik.</Text>}
    </SurfaceCard>
    {!!cohortId && <SurfaceCard>
      <SectionHeading title="Buat jadwal sidang" />
      <TextInput value={title} onChangeText={setTitle} placeholder="Nama sidang" style={styles.input} />
      <TextInput value={scheduledAt} onChangeText={setScheduledAt} placeholder="2026-12-20T09:00:00+08:00" style={styles.input} autoCapitalize="none" />
      <TextInput value={location} onChangeText={setLocation} placeholder="Lokasi / ruang sidang" style={styles.input} />
      <TextInput value={quorum} onChangeText={setQuorum} placeholder="Kuorum minimum" keyboardType="number-pad" style={styles.input} />
      <Pressable onPress={() => void createSession()} style={styles.primaryButton}><Text style={styles.primaryText}>Simpan jadwal</Text></Pressable>
    </SurfaceCard>}
    {evidenceDashboard && <SurfaceCard>
      <SectionHeading
        title="Verifikasi bukti persyaratan"
        subtitle={`${evidenceDashboard.cohort.program_name} · ${evidenceDashboard.cohort.code}`}
      />
      <View style={styles.evidenceSummary}>
        <Text style={styles.evidenceMetric}>{evidenceDashboard.summary.pending_reviews} menunggu</Text>
        <Text style={styles.muted}>{evidenceDashboard.summary.student_count} mahasiswa · {evidenceDashboard.summary.missing_submissions} bukti belum diajukan</Text>
      </View>
      {evidenceDashboard.students.map(student => <View key={student.membership_id} style={styles.evidenceStudent}>
        <Text style={styles.fieldLabel}>{student.email}</Text>
        {student.evidence.length === 0 && <Text style={styles.muted}>Belum ada bukti yang diajukan.</Text>}
        {student.evidence.map(evidence => <View key={evidence.id} style={styles.evidenceItem}>
          <Text style={styles.fieldLabel}>{evidence.requirement_label}</Text>
          <Text style={styles.muted}>{evidence.filename || 'Lampiran'} · v{evidence.version} · {evidence.status.toUpperCase()}</Text>
          <Pressable onPress={() => void openEvidence(evidence)} style={styles.openEvidenceButton}><Text style={styles.openEvidenceText}>Buka file privat</Text></Pressable>
          {evidence.status === 'pending' && <>
            <TextInput
              value={reviewNotes[evidence.id] ?? ''}
              onChangeText={value => setReviewNotes(current => ({ ...current, [evidence.id]: value }))}
              placeholder="Catatan verifikasi (opsional)"
              style={styles.input}
            />
            <View style={styles.actions}>
              <Pressable disabled={reviewingEvidence === evidence.id} onPress={() => void reviewEvidence(evidence, 'verified')} style={[styles.smallButton, styles.verifyButton]}>
                <Text style={styles.verifyText}>{reviewingEvidence === evidence.id ? 'Menyimpan…' : 'Verifikasi'}</Text>
              </Pressable>
              <Pressable disabled={reviewingEvidence === evidence.id} onPress={() => void reviewEvidence(evidence, 'rejected')} style={[styles.smallButton, styles.rejectButton]}>
                <Text style={styles.rejectText}>Tolak</Text>
              </Pressable>
            </View>
          </>}
          {!!evidence.reviewer_note && <Text style={styles.muted}>Catatan: {evidence.reviewer_note}</Text>}
        </View>)}
      </View>)}
    </SurfaceCard>}
    <SurfaceCard>
      <SectionHeading title="Daftar sidang" />
      {sessions.map(item => <Pressable key={item.id} onPress={() => { setSelected(item); setMinutes(item.minutes); }} style={[styles.session, selected?.id === item.id && styles.selected]}>
        <Text style={styles.fieldLabel}>{item.title}</Text>
        <Text style={styles.muted}>{new Date(item.scheduled_at).toLocaleString()} · {item.location || 'Lokasi belum ditentukan'}</Text>
        <Text style={styles.status}>{item.status.toUpperCase()} · {item.attendance.present}/{item.quorum_required} hadir</Text>
      </Pressable>)}
      {!sessions.length && <Text style={styles.muted}>Belum ada jadwal untuk angkatan ini.</Text>}
    </SurfaceCard>
    {selected && <SurfaceCard>
      <SectionHeading title="Panitia dan kuorum" subtitle={`${selected.attendance.present} hadir · kuorum ${selected.quorum_required} · ${selected.attendance.quorum_met ? 'terpenuhi' : 'belum terpenuhi'}`} />
      {selected.committee.map(member => <View key={member.id} style={styles.member}>
        <View style={{ flex: 1 }}>
          <Text style={styles.fieldLabel}>{member.email}</Text>
          <Text style={styles.muted}>{member.role} · {member.attendance}</Text>
        </View>
        {selected.status === 'scheduled' && <View style={styles.actions}>
          <Pressable onPress={() => void setAttendance(member, 'present')} style={styles.smallButton}><Text style={styles.smallText}>Hadir</Text></Pressable>
          <Pressable onPress={() => void setAttendance(member, 'absent')} style={styles.smallButton}><Text style={styles.smallText}>Absen</Text></Pressable>
        </View>}
      </View>)}
      {selected.status === 'scheduled' && <>
        <Text style={styles.fieldLabel}>Tambah panitia berdasarkan email institusi</Text>
        <TextInput value={membershipId} onChangeText={setMembershipId} placeholder="email anggota institusi" autoCapitalize="none" style={styles.input} />
        <View style={styles.actions}>
          {(['chair', 'secretary', 'member'] as const).map(role => <Pressable key={role} onPress={() => setCommitteeRole(role)} style={[styles.smallButton, committeeRole === role && styles.roleSelected]}><Text style={styles.smallText}>{role}</Text></Pressable>)}
          <Pressable onPress={() => void addMember()} style={styles.primaryButton}><Text style={styles.primaryText}>Tambah</Text></Pressable>
        </View>
        <Text style={styles.fieldLabel}>Berita acara</Text>
        <TextInput value={minutes} onChangeText={setMinutes} multiline placeholder="Catatan pembahasan, hasil sidang, dan keputusan..." style={[styles.input, styles.multiline]} />
        <Pressable disabled={!selected.attendance.quorum_met || !minutes.trim()} onPress={() => void completeSession()} style={[styles.primaryButton, (!selected.attendance.quorum_met || !minutes.trim()) && styles.disabled]}>
          <Text style={styles.primaryText}>Selesaikan sidang</Text>
        </Pressable>
      </>}
      {selected.status === 'completed' && <Text style={styles.muted}>Sidang selesai pada {selected.attendance.quorum_met ? 'kuorum terpenuhi' : 'data kehadiran tercatat'}. Berita acara tersimpan sebagai catatan sidang.</Text>}
    </SurfaceCard>}
  </Screen>;
}
const styles = StyleSheet.create({
  eyebrow: { color: colors.primary, fontSize: 10, fontWeight: '900', letterSpacing: 1.4 },
  title: { color: colors.ink, fontSize: 25, fontWeight: '900' },
  subtitle: { color: colors.muted, fontSize: 12, lineHeight: 19 },
  muted: { color: colors.muted, fontSize: 10, lineHeight: 16 },
  fieldLabel: { color: colors.ink, fontSize: 11, fontWeight: '800' },
  input: { borderWidth: 1, borderColor: colors.line, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 10, color: colors.ink, fontSize: 12, marginTop: 8 },
  multiline: { minHeight: 100, textAlignVertical: 'top' },
  cohort: { padding: 10, borderRadius: 10, borderWidth: 1, borderColor: colors.line, marginTop: 7 },
  selected: { borderColor: colors.primary, backgroundColor: colors.surfaceMuted },
  session: { paddingVertical: 11, borderTopWidth: 1, borderColor: colors.line, gap: 4 },
  status: { color: colors.primary, fontSize: 9, fontWeight: '900' },
  member: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 9, borderTopWidth: 1, borderColor: colors.line },
  actions: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 5 },
  smallButton: { paddingHorizontal: 8, paddingVertical: 7, borderRadius: 8, backgroundColor: colors.surfaceMuted },
  smallText: { color: colors.ink, fontSize: 9, fontWeight: '800' },
  roleSelected: { borderWidth: 1, borderColor: colors.primary },
  primaryButton: { backgroundColor: colors.primary, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, marginTop: 8, alignSelf: 'flex-start' },
  primaryText: { color: '#FFFFFF', fontSize: 10, fontWeight: '900' },
  disabled: { opacity: 0.4 },
  evidenceSummary: { paddingVertical: 8, borderBottomWidth: 1, borderColor: colors.line, gap: 3 },
  evidenceMetric: { color: colors.primary, fontSize: 15, fontWeight: '900' },
  evidenceStudent: { paddingTop: 12, gap: 6 },
  evidenceItem: { paddingVertical: 8, paddingLeft: 10, borderLeftWidth: 2, borderColor: colors.line, gap: 4 },
  openEvidenceButton: { alignSelf: 'flex-start', paddingVertical: 4 },
  openEvidenceText: { color: colors.primary, fontSize: 10, fontWeight: '800' },
  verifyButton: { backgroundColor: colors.success },
  verifyText: { color: '#FFFFFF', fontSize: 9, fontWeight: '900' },
  rejectButton: { backgroundColor: colors.danger },
  rejectText: { color: '#FFFFFF', fontSize: 9, fontWeight: '900' },
});
