import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useDatingApi, type DatingDatePlan } from '@/src/api/provider';
import { Alert, AppState, Linking, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { datingColors, datingRadii, datingSpacing } from '@/src/ui/tokens';
import { formatDateTimeInTimezone, parseLocalDateTime } from '@/src/date-time';
import { DatePicker } from '@/src/ui/DatePicker';
import { TimePicker } from '@/src/ui/TimePicker';
import { markDatePlanCalendarInactivePersisted, removeDatePlanFromDeviceCalendar, syncDatePlanToDeviceCalendar, updateExistingDatePlanCalendarEvent } from '@/src/calendar/date-plan-calendar';
import { isCalendarPermissionError, reconcileTerminalDatePlanCalendars } from '@/src/calendar/calendar-event';

const options = [
  { id: 'coffee', title: 'Ngopi santai', icon: 'cafe-outline' as const, copy: 'Ngobrol nyaman tanpa terburu-buru.' },
  { id: 'food', title: 'Kulineran', icon: 'restaurant-outline' as const, copy: 'Coba tempat makan baru bersama.' },
  { id: 'walk', title: 'Jalan sore', icon: 'walk-outline' as const, copy: 'Aktivitas ringan sambil mengenal.' },
  { id: 'art', title: 'Seni & budaya', icon: 'color-palette-outline' as const, copy: 'Galeri, museum, atau acara kreatif.' },
  { id: 'movie', title: 'Nonton film', icon: 'film-outline' as const, copy: 'Pilih film yang sama-sama disukai.' },
  { id: 'outdoor', title: 'Outdoor', icon: 'leaf-outline' as const, copy: 'Piknik atau aktivitas di ruang terbuka.' },
];
const planStatusLabels: Record<string, string> = {
  proposed: 'Menunggu jawaban',
  accepted: 'Disepakati',
  declined: 'Ditolak',
  cancelled: 'Dibatalkan',
  completed: 'Selesai',
};
const milestones = [
  ['01', 'First hello', 'Percakapan pertama dimulai', 'Mulai dengan sapaan ringan dan temukan satu hal yang sama.', 'chatbubble-ellipses-outline'],
  ['02', 'Getting to know', 'Saling mengenal lebih dekat', 'Bagikan cerita, minat, nilai, dan hal yang penting bagi masing-masing.', 'people-outline'],
  ['03', 'First date', 'Pertemuan pertama', 'Pilih tempat publik yang nyaman dan sepakati rencana bersama.', 'cafe-outline'],
  ['04', 'Building trust', 'Membangun rasa percaya', 'Jaga komunikasi, batas pribadi, dan konsistensi dalam tindakan.', 'shield-checkmark-outline'],
  ['05', 'Defining the relationship', 'Menyepakati arah hubungan', 'Bicarakan harapan dan status hubungan secara terbuka tanpa tekanan.', 'heart-outline'],
] as const;

export default function DatePlannerScreen() {
  const api = useDatingApi();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<'planner' | 'journey'>('planner');
  const createSubmissionLock = useRef(false);
  const rescheduleSubmissionLock = useRef(false);
  const [activity, setActivity] = useState('coffee');
  const [date, setDate] = useState('');
  const [time, setTime] = useState('');
  const [place, setPlace] = useState('');
  const [notes, setNotes] = useState('');
  const [selectedMatchId, setSelectedMatchId] = useState('');
  const [showPreview, setShowPreview] = useState(false);
  const [reschedulePlanId, setReschedulePlanId] = useState('');
  const [rescheduleDate, setRescheduleDate] = useState('');
  const [rescheduleTime, setRescheduleTime] = useState('');
  const [reschedulePlace, setReschedulePlace] = useState('');
  const [rescheduleNotes, setRescheduleNotes] = useState('');
  const matchesQuery = useQuery({ queryKey: ['dating', 'matches'], queryFn: async () => (await api.getMatches()).items });
  const plansQuery = useQuery({ queryKey: ['dating', 'date-plans'], queryFn: () => api.getDatePlans() });
  const [calendarCleanupFailures, setCalendarCleanupFailures] = useState<string[]>([]);
  const [calendarCleanupRetrying, setCalendarCleanupRetrying] = useState(false);
  useEffect(() => {
    const subscription = AppState.addEventListener('change', (state) => {
      if (state === 'active') {
        void queryClient.invalidateQueries({ queryKey: ['dating', 'date-plans'] });
      }
    });
    return () => subscription.remove();
  }, [queryClient]);

  useEffect(() => {
    if (!plansQuery.isSuccess || Platform.OS === 'web') return;
    let disposed = false;
    // Only authoritative terminal statuses create markers. Failures remain visible
    // and can be retried without creating a replacement calendar event.
    void reconcileTerminalDatePlanCalendars(
      plansQuery.data.items,
      markDatePlanCalendarInactivePersisted,
      removeDatePlanFromDeviceCalendar,
    ).then((failedIds) => {
      if (!disposed) setCalendarCleanupFailures(failedIds);
    });
    return () => { disposed = true; };
  }, [plansQuery.data, plansQuery.isSuccess]);
  const matches = matchesQuery.data ?? [];
  useEffect(() => {
    if (
      matchesQuery.isSuccess
      && selectedMatchId
      && !matches.some((match) => match.id === selectedMatchId)
    ) {
      setSelectedMatchId('');
      setShowPreview(false);
    }
  }, [matchesQuery.isSuccess, matches, selectedMatchId]);
  const selected = options.find((item) => item.id === activity) ?? options[0];
  const parsedStart = parseLocalDateTime(date, time);
  const dateTimeHint = !date && !time
    ? 'Gunakan tanggal YYYY-MM-DD dan waktu 24 jam HH:MM.'
    : !parsedStart
      ? 'Format tanggal atau waktu belum valid. Contoh: 2026-12-25 dan 16:30.'
      : parsedStart.getTime() <= Date.now()
        ? 'Pilih waktu yang masih akan datang.'
        : 'Waktu menggunakan zona waktu perangkat ini.';
  const milestonesQuery = useQuery({
    queryKey: ['dating', 'relationship-milestones', selectedMatchId],
    queryFn: () => api.getRelationshipMilestones(selectedMatchId),
    enabled: Boolean(selectedMatchId) && tab === 'journey',
  });
  const refreshPlanner = () => queryClient.invalidateQueries({ queryKey: ['dating', 'date-plans'] });
  const openDeviceSettings = () => {
    void Linking.openSettings().catch(() => {
      Alert.alert('Pengaturan tidak terbuka', 'Buka pengaturan perangkat secara manual, lalu aktifkan izin Kalender untuk Nexora Dating.');
    });
  };
  const createPlan = useMutation({
    mutationFn: () => {
      const start = parseLocalDateTime(date, time);
      if (!start || start.getTime() <= Date.now()) throw new Error('Tanggal atau waktu tidak valid. Pilih jadwal mendatang dengan format yang benar.');
      return api.createDatePlan({
        match: selectedMatchId,
        activity,
        title: selected.title,
        starts_at: start.toISOString(),
        timezone_name: Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Makassar',
        location_name: place.trim(),
        notes: notes.trim(),
      });
    },
    onSuccess: () => {
      setShowPreview(false);
      setDate(''); setTime(''); setPlace(''); setNotes('');
      refreshPlanner();
      Alert.alert('Undangan terkirim', 'Rencana kencan sudah dikirim kepada pasanganmu.');
    },
    onSettled: () => { createSubmissionLock.current = false; },
    onError: (error) => Alert.alert('Belum berhasil', error instanceof Error ? error.message : 'Gagal mengirim rencana.'),
  });
  const calendarSync = useMutation({
    mutationFn: (plan: DatingDatePlan) => syncDatePlanToDeviceCalendar(plan),
    onSuccess: (result) => Alert.alert(
      result.action === 'created' ? 'Ditambahkan ke kalender' : 'Kalender diperbarui',
      result.action === 'created'
        ? 'Rencana kencan sudah ditambahkan ke kalender perangkat.'
        : 'Acara kalender untuk rencana ini sudah diperbarui.'
    ),
    onError: (error, plan) => Alert.alert(
      'Kalender belum diperbarui',
      error instanceof Error ? error.message : 'Tidak dapat menyimpan rencana ke kalender perangkat.',
      isCalendarPermissionError(error)
        ? [
            { text: 'Nanti', style: 'cancel' },
            { text: 'Buka pengaturan', onPress: openDeviceSettings },
            { text: 'Coba lagi', onPress: () => calendarSync.mutate(plan) },
          ]
        : [
            { text: 'Tutup', style: 'cancel' },
            { text: 'Coba lagi', onPress: () => calendarSync.mutate(plan) },
          ],
    ),
  });
  const respondPlan = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: 'accept' | 'decline' }) => api.respondToDatePlan(id, decision),
    onSuccess: () => refreshPlanner(),
    onError: (error) => Alert.alert('Belum berhasil', error instanceof Error ? error.message : 'Gagal merespons undangan.'),
  });
  const lifecycle = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'cancel' | 'complete' }) => api.updateDatePlanLifecycle(id, action),
    onSuccess: (_updatedPlan, variables) => {
      refreshPlanner();
      if (Platform.OS !== 'web') {
        void markDatePlanCalendarInactivePersisted(variables.id).then(() => removeDatePlanFromDeviceCalendar(variables.id)).catch((error) => {
          Alert.alert(
            variables.action === 'cancel' ? 'Rencana dibatalkan' : 'Rencana ditandai selesai',
            'Status rencana sudah diperbarui, tetapi acara kalender perangkat belum dapat dihapus. ' + (error instanceof Error ? error.message : 'Coba lagi atau hapus acara secara manual dari aplikasi Kalender.'),
            isCalendarPermissionError(error)
              ? [
                  { text: 'Nanti', style: 'cancel' },
                  { text: 'Buka pengaturan', onPress: openDeviceSettings },
                  { text: 'Coba lagi', onPress: () => { void removeDatePlanFromDeviceCalendar(variables.id).catch(() => Alert.alert('Penghapusan belum berhasil', 'Acara masih perlu dihapus secara manual dari aplikasi Kalender.')); } },
                ]
              : [
                  { text: 'Tutup', style: 'cancel' },
                  { text: 'Coba lagi', onPress: () => { void removeDatePlanFromDeviceCalendar(variables.id).catch(() => Alert.alert('Penghapusan belum berhasil', 'Acara masih perlu dihapus secara manual dari aplikasi Kalender.')); } },
                ],
          );
        });
      }
    },
    onError: (error) => Alert.alert('Belum berhasil', error instanceof Error ? error.message : 'Gagal memperbarui status rencana.'),
  });
  const reschedule = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: 'accept' | 'decline' }) => api.respondToDatePlanReschedule(id, decision),
    onSuccess: (updatedPlan, variables) => {
      setReschedulePlanId('');
      refreshPlanner();
      if (variables.decision === 'accept' && Platform.OS !== 'web') {
        void updateExistingDatePlanCalendarEvent(updatedPlan).then(async (result) => {
          if (result === 'stale') {
            await syncDatePlanToDeviceCalendar(updatedPlan);
            Alert.alert(
              'Kalender dipulihkan',
              'Acara sebelumnya sudah tidak tersedia. Nexora membuat ulang acara dengan jadwal yang baru disepakati.'
            );
          }
        }).catch((error) => {
          Alert.alert(
            'Jadwal diperbarui',
            'Perubahan jadwal sudah disepakati, tetapi kalender perangkat belum dapat diperbarui. ' + (error instanceof Error ? error.message : 'Coba sinkronkan ulang kalender dari kartu rencana.'),
            isCalendarPermissionError(error)
              ? [
                  { text: 'Nanti', style: 'cancel' },
                  { text: 'Buka pengaturan', onPress: openDeviceSettings },
                  { text: 'Tutup', style: 'cancel' },
                ]
              : [{ text: 'Tutup', style: 'cancel' }],
          );
        });
      }
    },
    onError: (error) => Alert.alert('Belum berhasil', error instanceof Error ? error.message : 'Gagal merespons perubahan jadwal.'),
  });
  const proposeReschedule = useMutation({
    mutationFn: () => {
      const start = parseLocalDateTime(rescheduleDate, rescheduleTime);
      if (!start || start.getTime() <= Date.now() || !reschedulePlace.trim()) throw new Error('Isi tanggal kalender yang valid, waktu mendatang, dan tempat baru.');
      return api.proposeDatePlanReschedule(reschedulePlanId, { starts_at: start.toISOString(), timezone_name: Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Makassar', location_name: reschedulePlace.trim(), notes: rescheduleNotes.trim() });
    },
    onSuccess: () => { setReschedulePlanId(''); setRescheduleDate(''); setRescheduleTime(''); setReschedulePlace(''); setRescheduleNotes(''); refreshPlanner(); },
    onSettled: () => { rescheduleSubmissionLock.current = false; },
    onError: (error) => Alert.alert('Belum berhasil', error instanceof Error ? error.message : 'Gagal mengajukan jadwal baru.'),
  });
  const acknowledge = useMutation({
    mutationFn: (stage: string) => api.acknowledgeRelationshipMilestone(selectedMatchId, stage),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['dating', 'relationship-milestones', selectedMatchId] }),
    onError: (error) => Alert.alert('Belum berhasil', error instanceof Error ? error.message : 'Gagal memperbarui journey.'),
  });
  const submitCreatePlan = () => {
    if (createSubmissionLock.current || createPlan.isPending) return;
    createSubmissionLock.current = true;
    createPlan.mutate();
  };
  const submitReschedule = () => {
    if (rescheduleSubmissionLock.current || proposeReschedule.isPending) return;
    rescheduleSubmissionLock.current = true;
    proposeReschedule.mutate();
  };
  const review = () => {
    if (!selectedMatchId) { Alert.alert('Pilih pasangan', 'Pilih match yang akan menerima undangan.'); return; }
    if (!date.trim() || !time.trim() || !place.trim()) { Alert.alert('Lengkapi rencana', 'Isi tanggal, waktu, dan tempat terlebih dahulu.'); return; }
    const start = parseLocalDateTime(date, time);
    if (!start || start.getTime() <= Date.now()) { Alert.alert('Periksa jadwal', 'Gunakan tanggal kalender valid (YYYY-MM-DD), waktu 24 jam (HH:MM), dan pilih waktu di masa mendatang.'); return; }
    setShowPreview(true);
  };
  const planItems = plansQuery.data?.items ?? [];
  const retryCalendarCleanup = async () => {
    if (calendarCleanupRetrying || !plansQuery.isSuccess || Platform.OS === 'web') return;
    setCalendarCleanupRetrying(true);
    try {
      const failedIds = await reconcileTerminalDatePlanCalendars(
        plansQuery.data.items,
        markDatePlanCalendarInactivePersisted,
        removeDatePlanFromDeviceCalendar,
      );
      setCalendarCleanupFailures(failedIds);
    } finally {
      setCalendarCleanupRetrying(false);
    }
  };
  const journeyItems = milestonesQuery.data?.items ?? [];
  return <ScrollView style={s.screen} contentContainerStyle={s.content} keyboardShouldPersistTaps="handled">
    <View style={s.header}><Text style={s.eyebrow}>NEXORA · CONNECTIONS</Text><Text style={s.title}>Make it meaningful.</Text><Text style={s.subtitle}>Rencanakan pertemuan yang terasa natural dan nikmati setiap tahap mengenal seseorang.</Text></View>
    <View style={s.tabs}>
      <Pressable accessibilityRole="tab" accessibilityState={{ selected: tab === 'planner' }} onPress={() => setTab('planner')} style={[s.tab, tab === 'planner' && s.tabActive]}><Ionicons name="calendar-outline" size={17} color={tab === 'planner' ? '#FFF' : datingColors.textSecondary} /><Text style={[s.tabText, tab === 'planner' && s.tabTextActive]}>Date Planner</Text></Pressable>
      <Pressable accessibilityRole="tab" accessibilityState={{ selected: tab === 'journey' }} onPress={() => setTab('journey')} style={[s.tab, tab === 'journey' && s.tabActive]}><Ionicons name="git-branch-outline" size={17} color={tab === 'journey' ? '#FFF' : datingColors.textSecondary} /><Text style={[s.tabText, tab === 'journey' && s.tabTextActive]}>Journey</Text></Pressable>
    </View>
    {tab === 'planner' ? <>
      <View style={s.section}>
        <Text style={s.heading}>Kirim rencana ke match</Text>
        {matchesQuery.isLoading ? <Text style={s.subheading}>Memuat daftar match…</Text> : matchesQuery.isError ? <View style={s.inlinePanel}><Text style={s.subheading}>Daftar match belum dapat dimuat. Periksa koneksi lalu coba lagi.</Text><Pressable onPress={() => matchesQuery.refetch()} style={s.secondaryAction}><Text style={s.declineText}>Coba lagi</Text></Pressable></View> : matches.length === 0 ? <Text style={s.subheading}>Belum ada match aktif. Temukan koneksi terlebih dahulu di Discover.</Text> : matches.map((match) => <Pressable key={match.id} onPress={() => { setSelectedMatchId(match.id); setShowPreview(false); }} style={[s.matchChoice, selectedMatchId === match.id && s.matchChoiceActive]}><Ionicons name={selectedMatchId === match.id ? 'radio-button-on' : 'radio-button-off'} size={18} color={datingColors.primary} /><Text style={s.matchChoiceText}>{match.counterpart?.displayName ?? 'Nexora match'}</Text></Pressable>)}
      </View>
      <View style={s.section}><Text style={s.heading}>Pilih suasana kencan</Text><Text style={s.subheading}>Mulai dari aktivitas yang membuat kalian nyaman.</Text><View style={s.grid}>{options.map((item) => <Pressable key={item.id} accessibilityRole="button" accessibilityState={{ selected: activity === item.id }} onPress={() => { setActivity(item.id); setShowPreview(false); }} style={[s.option, activity === item.id && s.optionActive]}><View style={[s.optionIcon, activity === item.id && s.optionIconActive]}><Ionicons name={item.icon} size={20} color={activity === item.id ? '#FFF' : datingColors.primary} /></View><Text style={s.optionTitle}>{item.title}</Text><Text style={s.optionCopy}>{item.copy}</Text></Pressable>)}</View></View>
      <View style={s.section}><Text style={s.heading}>Detail pertemuan</Text><Text style={s.label}>Tanggal pertemuan</Text><DatePicker value={date} onChange={(v) => { setDate(v); setShowPreview(false); }} label="Kalender tanggal pertemuan" /><Text style={s.label}>Waktu perangkat lokal</Text><TimePicker value={time} onChange={(v) => { setTime(v); setShowPreview(false); }} label="Waktu pertemuan, format 24 jam" /><Text style={[s.fieldHint, date || time ? (!parsedStart || parsedStart.getTime() <= Date.now() ? s.fieldHintError : s.fieldHintValid) : null]}>{dateTimeHint}</Text><Text style={s.label}>Tempat bertemu</Text><TextInput value={place} onChangeText={(v) => { setPlace(v); setShowPreview(false); }} placeholder="Nama tempat atau area publik" placeholderTextColor={datingColors.textSecondary} style={s.input} /><Text style={s.label}>Catatan (opsional)</Text><TextInput value={notes} onChangeText={(v) => { setNotes(v); setShowPreview(false); }} placeholder="Hal yang ingin disiapkan atau dibicarakan…" placeholderTextColor={datingColors.textSecondary} style={[s.input, s.notes]} multiline maxLength={500} /><Pressable onPress={review} style={s.primary}><Ionicons name="eye-outline" size={18} color="#FFF" /><Text style={s.primaryText}>Lihat ringkasan rencana</Text></Pressable></View>
      {showPreview ? <View style={s.section}><Text style={s.heading}>Kirim undangan kencan?</Text><Text style={s.previewTitle}>{selected.title}</Text><Text style={s.previewLine}>◷  {date} · {time}</Text><Text style={s.previewLine}>⌖  {place}</Text>{notes.trim() ? <Text style={s.previewNotes}>{notes}</Text> : null}<Text style={s.notice}>Undangan akan dikirim ke match yang dipilih dan tersimpan di akun.</Text><Pressable accessibilityRole="button" accessibilityLabel="Kirim undangan kencan" accessibilityState={{ disabled: createPlan.isPending, busy: createPlan.isPending }} testID="date-plan-send-invitation" disabled={createPlan.isPending} onPress={submitCreatePlan} style={[s.primary, createPlan.isPending && s.disabled]}><Ionicons name="send-outline" size={17} color="#FFF" /><Text style={s.primaryText}>{createPlan.isPending ? 'Mengirim…' : 'Kirim undangan'}</Text></Pressable></View> : null}
      {calendarCleanupFailures.length > 0 ? <View style={s.inlinePanel} accessibilityLiveRegion="polite"><Text style={s.subheading}>{calendarCleanupFailures.length} acara kalender belum dapat dibersihkan. Periksa izin Kalender atau koneksi perangkat, lalu coba lagi. Rencana di akun tetap berstatus dibatalkan atau selesai.</Text><Pressable accessibilityRole="button" accessibilityLabel="Coba lagi membersihkan acara kalender yang tertunda" accessibilityState={{ disabled: calendarCleanupRetrying, busy: calendarCleanupRetrying }} testID="date-plan-calendar-cleanup-retry" disabled={calendarCleanupRetrying} onPress={() => { void retryCalendarCleanup(); }} style={[s.secondaryAction, calendarCleanupRetrying && s.disabled]}><Text style={s.declineText}>{calendarCleanupRetrying ? 'Mencoba lagi…' : 'Coba bersihkan kalender lagi'}</Text></Pressable></View> : null}
      <View style={s.section}><View style={s.sectionHeader}><Text style={s.heading}>Rencana bersama</Text><Pressable onPress={() => refreshPlanner()}><Ionicons name="refresh-outline" size={19} color={datingColors.primary} /></Pressable></View>{plansQuery.isLoading ? <Text style={s.subheading}>Memuat rencana…</Text> : plansQuery.isError ? <View style={s.inlinePanel}><Text style={s.subheading}>Rencana belum dapat dimuat. Periksa koneksi lalu coba lagi.</Text><Pressable onPress={() => plansQuery.refetch()} style={s.secondaryAction}><Text style={s.declineText}>Coba lagi</Text></Pressable></View> : planItems.length === 0 ? <Text style={s.subheading}>Belum ada rencana kencan. Rencana yang dikirim atau diterima akan muncul di sini.</Text> : planItems.map((plan) => <View key={plan.id} style={s.planCard}><Text style={s.planTitle}>{plan.title}</Text><Text style={s.previewLine}>{formatDateTimeInTimezone(plan.starts_at, plan.timezone)} · {plan.timezone}</Text><Text style={s.previewLine}>{plan.location_name}</Text>{plan.notes ? <Text style={s.previewNotes}>{plan.notes}</Text> : null}<View style={s.statusPill}><Text style={s.statusPillText}>{planStatusLabels[plan.status] ?? 'Status diperbarui'}</Text></View>{plan.can_respond && plan.status === 'proposed' ? <View style={s.responseRow}><Pressable accessibilityRole="button" accessibilityLabel={'Terima undangan ' + plan.title} accessibilityState={{ disabled: respondPlan.isPending && respondPlan.variables?.id === plan.id, busy: respondPlan.isPending && respondPlan.variables?.id === plan.id }} testID={'date-plan-accept-' + plan.id} disabled={respondPlan.isPending && respondPlan.variables?.id === plan.id} onPress={() => respondPlan.mutate({ id: plan.id, decision: 'accept' })} style={s.acceptButton}><Text style={s.primaryText}>Terima</Text></Pressable><Pressable accessibilityRole="button" accessibilityLabel={'Tolak undangan ' + plan.title} accessibilityState={{ disabled: respondPlan.isPending && respondPlan.variables?.id === plan.id, busy: respondPlan.isPending && respondPlan.variables?.id === plan.id }} testID={'date-plan-decline-' + plan.id} disabled={respondPlan.isPending && respondPlan.variables?.id === plan.id} onPress={() => respondPlan.mutate({ id: plan.id, decision: 'decline' })} style={s.declineButton}><Text style={s.declineText}>Tolak</Text></Pressable></View> : null}
        {plan.status === 'accepted' && Platform.OS !== 'web' ? <Pressable accessibilityRole="button" accessibilityLabel={`Tambahkan atau perbarui kalender untuk ${plan.title}`} disabled={calendarSync.isPending && calendarSync.variables?.id === plan.id} onPress={() => calendarSync.mutate(plan)} style={[s.secondaryAction, calendarSync.isPending && calendarSync.variables?.id === plan.id && s.disabled]}><Text style={s.declineText}>{calendarSync.isPending && calendarSync.variables?.id === plan.id ? 'Menyimpan ke kalender…' : 'Tambahkan / perbarui kalender perangkat'}</Text></Pressable> : null}
        {plan.status === 'accepted' && Platform.OS !== 'web' ? <Text style={s.notice}>Acara kalender dibuat selama 1 jam. Durasi dapat diubah langsung di aplikasi Kalender.</Text> : null}
        {plan.status === 'accepted' && plan.reschedule ? <View style={s.inlinePanel}><Text style={s.statusText}>Usulan baru: {formatDateTimeInTimezone(plan.reschedule.starts_at, plan.reschedule.timezone)} · {plan.reschedule.location_name}</Text>{plan.reschedule.can_respond ? <View style={s.responseRow}><Pressable accessibilityRole="button" accessibilityLabel={'Setujui perubahan jadwal ' + plan.title} accessibilityState={{ disabled: reschedule.isPending && reschedule.variables?.id === plan.id, busy: reschedule.isPending && reschedule.variables?.id === plan.id }} testID={'date-plan-reschedule-accept-' + plan.id} disabled={reschedule.isPending && reschedule.variables?.id === plan.id} onPress={() => reschedule.mutate({ id: plan.id, decision: 'accept' })} style={s.acceptButton}><Text style={s.primaryText}>Setujui</Text></Pressable><Pressable accessibilityRole="button" accessibilityLabel={'Tolak perubahan jadwal ' + plan.title} accessibilityState={{ disabled: reschedule.isPending && reschedule.variables?.id === plan.id, busy: reschedule.isPending && reschedule.variables?.id === plan.id }} testID={'date-plan-reschedule-decline-' + plan.id} disabled={reschedule.isPending && reschedule.variables?.id === plan.id} onPress={() => reschedule.mutate({ id: plan.id, decision: 'decline' })} style={s.declineButton}><Text style={s.declineText}>Tolak</Text></Pressable></View> : <Text style={s.notice}>Menunggu persetujuan pasangan.</Text>}</View> : null}
        {plan.status === 'accepted' && !plan.reschedule ? <Pressable accessibilityRole="button" accessibilityLabel={'Ajukan perubahan jadwal ' + plan.title} testID={'date-plan-reschedule-open-' + plan.id} onPress={() => { setReschedulePlanId(reschedulePlanId === plan.id ? '' : plan.id); setRescheduleDate(''); setRescheduleTime(''); setReschedulePlace(plan.location_name); setRescheduleNotes(plan.notes); }} style={s.secondaryAction}><Text style={s.declineText}>Ajukan perubahan jadwal</Text></Pressable> : null}
        {reschedulePlanId === plan.id ? <View style={s.inlinePanel}><Text style={s.planTitle}>Usulkan jadwal baru</Text><Text style={s.label}>Tanggal baru</Text><DatePicker value={rescheduleDate} onChange={setRescheduleDate} label="Kalender tanggal baru" /><TimePicker value={rescheduleTime} onChange={setRescheduleTime} label="Waktu baru, format 24 jam" /><TextInput value={reschedulePlace} onChangeText={setReschedulePlace} placeholder="Tempat baru" placeholderTextColor={datingColors.textSecondary} style={s.input} /><TextInput value={rescheduleNotes} onChangeText={setRescheduleNotes} placeholder="Catatan opsional" placeholderTextColor={datingColors.textSecondary} style={s.input} /><Pressable accessibilityRole="button" accessibilityLabel="Kirim usulan perubahan jadwal" accessibilityState={{ disabled: proposeReschedule.isPending, busy: proposeReschedule.isPending }} testID="date-plan-reschedule-submit" disabled={proposeReschedule.isPending} onPress={submitReschedule} style={s.primary}><Text style={s.primaryText}>{proposeReschedule.isPending ? 'Mengirim…' : 'Kirim usulan'}</Text></Pressable></View> : null}
        {['proposed', 'accepted'].includes(plan.status) ? <Pressable accessibilityRole="button" accessibilityLabel={'Batalkan rencana ' + plan.title} accessibilityState={{ disabled: lifecycle.isPending && lifecycle.variables?.id === plan.id, busy: lifecycle.isPending && lifecycle.variables?.id === plan.id }} testID={'date-plan-cancel-' + plan.id} disabled={lifecycle.isPending && lifecycle.variables?.id === plan.id} onPress={() => Alert.alert('Batalkan rencana?', 'Pasanganmu akan diberi tahu.', [{ text: 'Kembali', style: 'cancel' }, { text: 'Batalkan', style: 'destructive', onPress: () => lifecycle.mutate({ id: plan.id, action: 'cancel' }) }])} style={s.secondaryAction}><Text style={s.declineText}>Batalkan rencana</Text></Pressable> : null}
        {plan.status === 'accepted' && new Date(plan.starts_at).getTime() <= Date.now() ? <Pressable accessibilityRole="button" accessibilityLabel={'Tandai selesai ' + plan.title} accessibilityState={{ disabled: lifecycle.isPending && lifecycle.variables?.id === plan.id, busy: lifecycle.isPending && lifecycle.variables?.id === plan.id }} testID={'date-plan-complete-' + plan.id} disabled={lifecycle.isPending && lifecycle.variables?.id === plan.id} onPress={() => lifecycle.mutate({ id: plan.id, action: 'complete' })} style={s.acceptButton}><Text style={s.primaryText}>Tandai selesai</Text></Pressable> : null}</View>)}</View>
      <View style={s.safety}><Ionicons name="shield-checkmark-outline" size={21} color={datingColors.success} /><View style={s.flex}><Text style={s.safetyTitle}>Utamakan pertemuan yang aman</Text><Text style={s.safetyCopy}>Pilih tempat publik, beri tahu orang tepercaya, atur transportasi sendiri, dan jangan bagikan informasi sensitif.</Text></View></View>
    </> : <>
      <View style={s.section}><Text style={s.heading}>Pilih match untuk melihat journey</Text>{matchesQuery.isLoading ? <Text style={s.subheading}>Memuat daftar match…</Text> : matchesQuery.isError ? <View style={s.inlinePanel}><Text style={s.subheading}>Daftar match belum dapat dimuat. Coba lagi sebelum memilih journey.</Text><Pressable onPress={() => matchesQuery.refetch()} style={s.secondaryAction}><Text style={s.declineText}>Muat ulang match</Text></Pressable></View> : matches.length === 0 ? <Text style={s.subheading}>Relationship Journey tersedia setelah kamu memiliki match.</Text> : matches.map((match) => <Pressable key={match.id} onPress={() => setSelectedMatchId(match.id)} style={[s.matchChoice, selectedMatchId === match.id && s.matchChoiceActive]}><Ionicons name={selectedMatchId === match.id ? 'radio-button-on' : 'radio-button-off'} size={18} color={datingColors.primary} /><Text style={s.matchChoiceText}>{match.counterpart?.displayName ?? 'Nexora match'}</Text></Pressable>)}</View>
      <View style={s.journeyIntro}><Text style={s.heading}>Every connection has its own pace.</Text><Text style={s.subheading}>Gunakan tahapan ini sebagai panduan, bukan target atau garis waktu yang wajib diikuti. Konfirmasi masing-masing pihak disimpan terpisah.</Text></View>
      {selectedMatchId ? milestonesQuery.isLoading ? <Text style={s.subheading}>Memuat relationship journey…</Text> : milestonesQuery.isError ? <View style={s.inlinePanel}><Text style={s.subheading}>Data journey belum dapat dimuat. Status konfirmasi tidak ditampilkan sampai data berhasil dimuat.</Text><Pressable onPress={() => milestonesQuery.refetch()} style={s.secondaryAction}><Text style={s.declineText}>Coba muat ulang journey</Text></Pressable></View> : <View style={s.timeline}>{milestones.map((item) => { const state = journeyItems.find((entry) => entry.stage === item[0].replace('01','first_hello').replace('02','getting_to_know').replace('03','first_date').replace('04','building_trust').replace('05','defining_relationship')); return <View key={item[0]} style={s.milestone}><View style={s.rail}><View style={s.milestoneIcon}><Ionicons name={item[4]} size={19} color={datingColors.primary} /></View><View style={s.connector} /></View><View style={s.milestoneBody}><Text style={s.milestoneNumber}>MILESTONE {item[0]}</Text><Text style={s.milestoneTitle}>{item[1]}</Text><Text style={s.milestoneSub}>{item[2]}</Text><Text style={s.milestoneCopy}>{item[3]}</Text><Text style={s.statusText}>Kamu: {state?.acknowledged_by_me ? 'sudah setuju' : 'belum'} · Pasangan: {state?.acknowledged_by_partner ? 'sudah setuju' : 'belum'}</Text>{state?.mutually_acknowledged ? <Text style={s.mutualText}>Disepakati bersama</Text> : <Pressable disabled={Boolean(state?.acknowledged_by_me) || acknowledge.isPending} onPress={() => acknowledge.mutate(state?.stage ?? ['first_hello','getting_to_know','first_date','building_trust','defining_relationship'][Number(item[0]) - 1])} style={[s.ackButton, Boolean(state?.acknowledged_by_me) && s.disabled]}><Text style={s.ackText}>{state?.acknowledged_by_me ? 'Konfirmasi tersimpan' : 'Saya setuju dengan tahap ini'}</Text></Pressable>}</View></View>; })}</View> : <Text style={s.subheading}>Pilih salah satu match untuk memuat tahapan hubungan.</Text>}
      <View style={s.safety}><Ionicons name="heart-circle-outline" size={21} color={datingColors.primary} /><View style={s.flex}><Text style={s.safetyTitle}>Hubungan bukan perlombaan</Text><Text style={s.safetyCopy}>Pastikan setiap langkah disepakati bersama. Mengambil jeda juga pilihan yang valid.</Text></View></View>
    </>}
  </ScrollView>;
}

const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: datingColors.background }, content: { padding: datingSpacing.lg, paddingTop: datingSpacing.xl, paddingBottom: 42, gap: datingSpacing.lg },
  header: { gap: 6 }, eyebrow: { color: datingColors.primary, fontSize: 10, fontWeight: '900', letterSpacing: 1.5 }, title: { color: datingColors.text, fontSize: 29, fontWeight: '900' }, subtitle: { color: datingColors.textSecondary, fontSize: 13, lineHeight: 20 },
  tabs: { flexDirection: 'row', padding: 4, backgroundColor: datingColors.surfaceMuted, borderRadius: datingRadii.md, gap: 5 }, tab: { flex: 1, minHeight: 43, borderRadius: datingRadii.sm, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 7 }, tabActive: { backgroundColor: datingColors.primary }, tabText: { color: datingColors.textSecondary, fontSize: 12, fontWeight: '800' }, tabTextActive: { color: '#FFF' },
  sectionHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }, matchChoice: { minHeight: 42, flexDirection: 'row', alignItems: 'center', gap: 9, paddingHorizontal: 10, borderRadius: datingRadii.sm, borderWidth: 1, borderColor: datingColors.border }, matchChoiceActive: { borderColor: datingColors.primary, backgroundColor: datingColors.accentSoft }, matchChoiceText: { color: datingColors.text, fontSize: 12, fontWeight: '700' }, planCard: { padding: 12, borderRadius: datingRadii.md, borderWidth: 1, borderColor: datingColors.border, gap: 8 }, inlinePanel: { padding: 10, borderRadius: datingRadii.md, backgroundColor: datingColors.background, gap: 8 }, secondaryAction: { minHeight: 38, paddingHorizontal: 12, borderRadius: datingRadii.pill, backgroundColor: datingColors.surfaceMuted, alignItems: 'center', justifyContent: 'center' }, planTitle: { color: datingColors.text, fontSize: 15, fontWeight: '900' }, statusText: { color: datingColors.textSecondary, fontSize: 11, fontWeight: '700' }, responseRow: { flexDirection: 'row', gap: 8 }, acceptButton: { flex: 1, minHeight: 40, backgroundColor: datingColors.primary, borderRadius: datingRadii.pill, alignItems: 'center', justifyContent: 'center' }, declineButton: { flex: 1, minHeight: 40, backgroundColor: datingColors.surfaceMuted, borderRadius: datingRadii.pill, alignItems: 'center', justifyContent: 'center' }, declineText: { color: datingColors.text, fontSize: 12, fontWeight: '900' }, ackButton: { alignSelf: 'flex-start', paddingHorizontal: 12, paddingVertical: 9, borderRadius: datingRadii.pill, backgroundColor: datingColors.primary }, ackText: { color: '#FFF', fontSize: 10, fontWeight: '900' }, mutualText: { color: datingColors.success, fontSize: 11, fontWeight: '900' }, disabled: { opacity: 0.5 },
  section: { backgroundColor: datingColors.surface, borderRadius: datingRadii.lg, borderWidth: 1, borderColor: datingColors.border, padding: datingSpacing.lg, gap: 12 }, heading: { color: datingColors.text, fontSize: 17, fontWeight: '900' }, subheading: { color: datingColors.textSecondary, fontSize: 12, lineHeight: 18 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 9 }, option: { width: '48%', flexGrow: 1, minHeight: 125, padding: 12, borderRadius: datingRadii.md, borderWidth: 1, borderColor: datingColors.border, backgroundColor: datingColors.background, gap: 6 }, optionActive: { borderColor: datingColors.primary, backgroundColor: datingColors.accentSoft }, optionIcon: { width: 34, height: 34, borderRadius: 12, backgroundColor: datingColors.surfaceMuted, alignItems: 'center', justifyContent: 'center' }, optionIconActive: { backgroundColor: datingColors.primary }, optionTitle: { color: datingColors.text, fontSize: 12, fontWeight: '800' }, optionCopy: { color: datingColors.textSecondary, fontSize: 10, lineHeight: 15 },
  label: { color: datingColors.text, fontSize: 12, fontWeight: '800', marginTop: 3 }, fieldHint: { color: datingColors.textSecondary, fontSize: 10, lineHeight: 15 }, fieldHintError: { color: datingColors.danger }, fieldHintValid: { color: datingColors.success }, statusPill: { alignSelf: 'flex-start', paddingHorizontal: 10, paddingVertical: 5, borderRadius: datingRadii.pill, backgroundColor: datingColors.accentSoft }, statusPillText: { color: datingColors.primary, fontSize: 10, fontWeight: '900' }, input: { minHeight: 46, borderWidth: 1, borderColor: datingColors.border, borderRadius: datingRadii.md, paddingHorizontal: 12, color: datingColors.text, backgroundColor: datingColors.background, fontSize: 13 }, notes: { minHeight: 88, textAlignVertical: 'top', paddingTop: 12 },
  primary: { minHeight: 48, borderRadius: datingRadii.pill, backgroundColor: datingColors.primary, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 8, marginTop: 4 }, primaryText: { color: '#FFF', fontWeight: '900', fontSize: 13 }, previewTitle: { color: datingColors.primary, fontSize: 20, fontWeight: '900' }, previewLine: { color: datingColors.text, fontSize: 13 }, previewNotes: { color: datingColors.textSecondary, fontSize: 12, lineHeight: 18, padding: 10, backgroundColor: datingColors.background, borderRadius: datingRadii.sm },
  notice: { color: datingColors.textSecondary, fontSize: 10, lineHeight: 15, fontStyle: 'italic' }, safety: { flexDirection: 'row', alignItems: 'flex-start', gap: 11, padding: datingSpacing.md, borderRadius: datingRadii.md, backgroundColor: datingColors.surfaceMuted }, flex: { flex: 1, gap: 4 }, safetyTitle: { color: datingColors.text, fontSize: 12, fontWeight: '900' }, safetyCopy: { color: datingColors.textSecondary, fontSize: 11, lineHeight: 17 },
  journeyIntro: { gap: 6 }, timeline: { gap: 0 }, milestone: { flexDirection: 'row', gap: 13, minHeight: 116 }, rail: { width: 40, alignItems: 'center' }, milestoneIcon: { width: 38, height: 38, borderRadius: 19, backgroundColor: datingColors.accentSoft, alignItems: 'center', justifyContent: 'center', zIndex: 1 }, connector: { width: 2, flex: 1, minHeight: 68, backgroundColor: datingColors.border, marginVertical: 4 }, milestoneBody: { flex: 1, paddingBottom: 22, gap: 4 }, milestoneNumber: { color: datingColors.primary, fontSize: 9, fontWeight: '900', letterSpacing: 1.2 }, milestoneTitle: { color: datingColors.text, fontSize: 16, fontWeight: '900' }, milestoneSub: { color: datingColors.text, fontSize: 12, fontWeight: '700' }, milestoneCopy: { color: datingColors.textSecondary, fontSize: 11, lineHeight: 17 },
});
