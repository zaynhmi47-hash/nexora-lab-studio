import { useCallback, useEffect, useState } from 'react';
import { Alert, ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import { colors } from '@/constants/theme';
import { healthApi, type CreateMedicalRecord, type MedicalRecord, type MedicalRecordAttachment, type MedicalRecordRevision } from '@/lib/health-api';

const recordTypes: { value: CreateMedicalRecord['record_type']; label: string }[] = [
  { value: 'clinical_note', label: 'Catatan klinis' },
  { value: 'diagnosis', label: 'Diagnosis' },
  { value: 'allergy', label: 'Alergi' },
  { value: 'procedure', label: 'Prosedur' },
  { value: 'lab_result', label: 'Hasil lab' },
  { value: 'imaging', label: 'Radiologi' },
  { value: 'vaccination', label: 'Vaksinasi' },
  { value: 'discharge_summary', label: 'Ringkasan pulang' },
  { value: 'other', label: 'Lainnya' },
];

const recordTypeLabel = (value: string) => recordTypes.find(item => item.value === value)?.label ?? value;
const dateLabel = (value: string) => new Date(value).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' });
const scanStatusLabel: Record<MedicalRecordAttachment['scanStatus'], string> = {
  pending: 'Menunggu pemindaian',
  scanning: 'Sedang dipindai',
  clean: 'Lolos pemindaian',
  quarantined: 'Dikarantina — tidak dapat diunduh',
};
const localDate = () => { const date = new Date(); return date.getFullYear() + '-' + String(date.getMonth() + 1).padStart(2, '0') + '-' + String(date.getDate()).padStart(2, '0'); };

export default function MedicalRecordsScreen() {
  const { profileId } = useLocalSearchParams<{ profileId: string }>();
  const router = useRouter();
  const [items, setItems] = useState<MedicalRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [type, setType] = useState<CreateMedicalRecord['record_type']>('clinical_note');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [sourceName, setSourceName] = useState('');
  const [facility, setFacility] = useState('');
  const [clinician, setClinician] = useState('');
  const [occurredDate, setOccurredDate] = useState(localDate());
  const [error, setError] = useState<string | null>(null);
  const [expandedRecordId, setExpandedRecordId] = useState<string | null>(null);
  const [attachmentsByRecord, setAttachmentsByRecord] = useState<Record<string, MedicalRecordAttachment[]>>({});
  const [attachmentLoadingId, setAttachmentLoadingId] = useState<string | null>(null);
  const [uploadingRecordId, setUploadingRecordId] = useState<string | null>(null);
  const [revisionsByRecord, setRevisionsByRecord] = useState<Record<string, MedicalRecordRevision[]>>({});
  const [revisionLoadingId, setRevisionLoadingId] = useState<string | null>(null);
  const [expandedRevisionId, setExpandedRevisionId] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!profileId) return;
    setError(null);
    try {
      setItems(await healthApi.listRecords(profileId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Rekam medis gagal dimuat.');
    } finally {
      setLoading(false);
    }
  }, [profileId]);

  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    if (!expandedRecordId || !profileId) return;
    const current = attachmentsByRecord[expandedRecordId] ?? [];
    if (!current.some(item => item.scanStatus === 'pending' || item.scanStatus === 'scanning')) return;

    let active = true;
    const timer = setInterval(async () => {
      try {
        const latest = await healthApi.listMedicalAttachments(profileId, expandedRecordId);
        if (active) {
          setAttachmentsByRecord(previous => ({ ...previous, [expandedRecordId]: latest }));
        }
      } catch {
        // Keep the last known scan state visible; the user can retry by reopening the panel.
      }
    }, 8000);

    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [expandedRecordId, profileId, attachmentsByRecord]);

  const loadRevisions = async (recordId: string) => {
    if (!profileId) return;
    setRevisionLoadingId(recordId);
    try {
      const revisions = await healthApi.listMedicalRecordRevisions(profileId, recordId);
      setRevisionsByRecord(current => ({ ...current, [recordId]: revisions }));
      setExpandedRevisionId(recordId);
    } catch (cause) {
      Alert.alert('Riwayat koreksi gagal dimuat', cause instanceof Error ? cause.message : 'Coba lagi.');
    } finally {
      setRevisionLoadingId(null);
    }
  };

  const loadAttachments = async (recordId: string) => {
    if (!profileId) return;
    setAttachmentLoadingId(recordId);
    try {
      const attachments = await healthApi.listMedicalAttachments(profileId, recordId);
      setAttachmentsByRecord(current => ({ ...current, [recordId]: attachments }));
    } catch (cause) {
      Alert.alert('Lampiran gagal dimuat', cause instanceof Error ? cause.message : 'Coba lagi.');
    } finally {
      setAttachmentLoadingId(null);
    }
  };

  const toggleAttachments = async (recordId: string) => {
    if (expandedRecordId === recordId) {
      setExpandedRecordId(null);
      return;
    }
    setExpandedRecordId(recordId);
    await loadAttachments(recordId);
  };

  const removeAttachment = (attachmentId: string, recordId: string) => {
    if (!profileId) return;
    Alert.alert(
      'Hapus dokumen?',
      'Dokumen akan langsung disembunyikan dari rekam medis. Penghapusan objek penyimpanan akan dicoba dan diulang otomatis bila layanan penyimpanan sedang bermasalah.',
      [
        { text: 'Batal', style: 'cancel' },
        { text: 'Hapus', style: 'destructive', onPress: () => {
          void (async () => {
            try {
              await healthApi.deleteMedicalAttachment(profileId, attachmentId);
              await loadAttachments(recordId);
              Alert.alert('Penghapusan diproses', 'Dokumen tidak lagi terlihat pada rekam medis. Pembersihan penyimpanan dapat dilanjutkan oleh worker bila diperlukan.');
            } catch (cause) {
              Alert.alert('Penghapusan gagal', cause instanceof Error ? cause.message : 'Coba lagi.');
            }
          })();
        } },
      ],
    );
  };

  const pickAndUploadAttachment = async (recordId: string) => {
    if (!profileId) return;
    try {
      const result = await DocumentPicker.getDocumentAsync({
        type: ['application/pdf', 'image/jpeg', 'image/png'],
        copyToCacheDirectory: true,
        multiple: false,
      });
      if (result.canceled || !result.assets[0]) return;
      const file = result.assets[0];
      const extension = file.name.split('.').pop()?.toLowerCase();
      const mimeType = file.mimeType ?? (
        extension === 'pdf' ? 'application/pdf' :
        extension === 'jpg' || extension === 'jpeg' ? 'image/jpeg' :
        extension === 'png' ? 'image/png' : ''
      );
      if (!['application/pdf', 'image/jpeg', 'image/png'].includes(mimeType)) {
        Alert.alert('Format tidak didukung', 'Pilih dokumen PDF, JPG, JPEG, atau PNG.');
        return;
      }
      if (typeof file.size === 'number' && file.size > 15 * 1024 * 1024) {
        Alert.alert('Ukuran terlalu besar', 'Ukuran dokumen maksimum 15 MB.');
        return;
      }
      setUploadingRecordId(recordId);
      await healthApi.uploadMedicalAttachment(profileId, recordId, {
        uri: file.uri,
        name: file.name,
        type: mimeType,
      });
      await loadAttachments(recordId);
      Alert.alert(
        'Dokumen diterima',
        'Dokumen tersimpan secara privat dan menunggu pemindaian keamanan. Dokumen belum dapat diunduh sebelum pemindaian selesai.',
      );
    } catch (cause) {
      Alert.alert('Unggah gagal', cause instanceof Error ? cause.message : 'Periksa koneksi lalu coba lagi.');
    } finally {
      setUploadingRecordId(null);
    }
  };


  const create = async () => {
    if (!profileId || !title.trim() || !/^\d{4}-\d{2}-\d{2}$/.test(occurredDate) || Number.isNaN(new Date(occurredDate + 'T12:00:00').getTime())) {
      Alert.alert('Data belum lengkap', 'Masukkan judul dan tanggal kejadian dengan format YYYY-MM-DD.');
      return;
    }
    setSaving(true);
    try {
      await healthApi.createMedicalRecord(profileId, {
        record_type: type,
        title: title.trim(),
        description: description.trim(),
        occurred_at: new Date(occurredDate + 'T12:00:00').toISOString(),
        source_type: 'patient_reported',
        source_name: sourceName.trim(),
        facility_name: facility.trim(),
        clinician_name: clinician.trim(),
      });
      setTitle('');
      setDescription('');
      setSourceName('');
      setFacility('');
      setClinician('');
      setOccurredDate(localDate());
      setShowForm(false);
      await load();
    } catch (cause) {
      Alert.alert('Rekam medis gagal disimpan', cause instanceof Error ? cause.message : 'Periksa kembali data.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} style={styles.back}><Ionicons name="arrow-back" size={18} color={colors.primary} /></Pressable>
        <View style={{ flex: 1 }}><Text style={styles.title}>Rekam medis</Text><Text style={styles.subtitle}>Riwayat kesehatan dan catatan pemeriksaan</Text></View>
      </View>
      <View style={styles.notice}>
        <Ionicons name="shield-checkmark-outline" size={18} color={colors.primary} />
        <Text style={styles.noticeText}>Catatan yang Anda masukkan ditandai sebagai laporan pribadi dan belum diverifikasi tenaga medis. Dokumen disimpan secara privat dan dipindai melalui worker keamanan. Dokumen hanya dapat diakses setelah pemindaian memberikan hasil bersih; bila layanan pemindai tidak tersedia, status tetap tertunda.</Text>
      </View>
      <Pressable onPress={() => setShowForm(value => !value)} style={styles.addButton}>
        <Ionicons name={showForm ? 'close' : 'add'} size={18} color="#FFFFFF" />
        <Text style={styles.addText}>{showForm ? 'Tutup formulir' : 'Tambah catatan'}</Text>
      </Pressable>
      {showForm && <View style={styles.card}>
        <Text style={styles.cardTitle}>Catatan kesehatan baru</Text>
        <Text style={styles.label}>Jenis catatan</Text>
        <View style={styles.chips}>
          {recordTypes.map(item => <Pressable key={item.value} onPress={() => setType(item.value)} style={[styles.chip, type === item.value && styles.chipActive]}><Text style={[styles.chipText, type === item.value && styles.chipTextActive]}>{item.label}</Text></Pressable>)}
        </View>
        <Text style={styles.label}>Judul *</Text>
        <TextInput value={title} onChangeText={setTitle} placeholder="Contoh: Pemeriksaan rutin" style={styles.input} placeholderTextColor={colors.textMuted} maxLength={180} />
        <Text style={styles.label}>Tanggal kejadian (YYYY-MM-DD) *</Text>
        <TextInput value={occurredDate} onChangeText={setOccurredDate} placeholder="2026-11-30" style={styles.input} placeholderTextColor={colors.textMuted} />
        <Text style={styles.label}>Keterangan</Text>
        <TextInput value={description} onChangeText={setDescription} placeholder="Ringkasan hasil atau keluhan" style={[styles.input, styles.multiline]} multiline maxLength={20000} placeholderTextColor={colors.textMuted} />
        <Text style={styles.label}>Nama sumber (opsional)</Text>
        <TextInput value={sourceName} onChangeText={setSourceName} placeholder="Nama dokumen atau sumber" style={styles.input} placeholderTextColor={colors.textMuted} />
        <Text style={styles.label}>Fasilitas kesehatan (opsional)</Text>
        <TextInput value={facility} onChangeText={setFacility} placeholder="Nama klinik / rumah sakit" style={styles.input} placeholderTextColor={colors.textMuted} />
        <Text style={styles.label}>Tenaga medis (opsional)</Text>
        <TextInput value={clinician} onChangeText={setClinician} placeholder="Nama dokter / tenaga medis" style={styles.input} placeholderTextColor={colors.textMuted} />
        <Text style={styles.sourceNote}>Tanggal kejadian dapat berbeda dari waktu pencatatan.</Text>
        <Pressable onPress={() => void create()} disabled={saving} style={[styles.saveButton, saving && { opacity: 0.6 }]}>
          {saving ? <ActivityIndicator color="#FFFFFF" /> : <Text style={styles.saveText}>Simpan catatan</Text>}
        </Pressable>
      </View>}
      <View style={styles.listHeader}>
        <View><Text style={styles.cardTitle}>Riwayat tersimpan</Text><Text style={styles.smallText}>Data terbaru ditampilkan lebih dahulu</Text></View>
        <Pressable onPress={() => void load()}><Ionicons name="refresh" size={20} color={colors.primary} /></Pressable>
      </View>
      {loading ? <ActivityIndicator color={colors.primary} style={{ marginTop: 20 }} /> :
        error ? <View style={styles.empty}><Text style={styles.error}>{error}</Text><Pressable onPress={() => void load()}><Text style={styles.retry}>Coba lagi</Text></Pressable></View> :
        items.length === 0 ? <View style={styles.empty}><Ionicons name="documents-outline" size={28} color={colors.textMuted} /><Text style={styles.smallText}>Belum ada rekam medis yang dicatat.</Text></View> :
        items.map(item => <View key={item.id} style={styles.recordCard}>
          <View style={styles.recordIcon}><Ionicons name="document-text-outline" size={19} color={colors.primary} /></View>
          <View style={styles.recordBody}>
            <Text style={styles.recordType}>{recordTypeLabel(item.recordType)} · {item.verificationStatus === 'verified' ? 'Terverifikasi' : item.verificationStatus === 'disputed' ? 'Disengketakan' : 'Belum diverifikasi'}</Text>
            <Text style={styles.recordTitle}>{item.title}</Text>
            {item.description ? <Text style={styles.description}>{item.description}</Text> : null}
            <Text style={styles.meta}>{dateLabel(item.occurredAt)}</Text>
            <Text style={styles.meta}>{item.sourceType === 'patient_reported' ? 'Laporan pribadi' : item.sourceType === 'clinician_document' ? 'Dokumen tenaga medis' : item.sourceType}</Text>
            <Pressable onPress={() => expandedRevisionId === item.id ? setExpandedRevisionId(null) : void loadRevisions(item.id)} style={styles.attachmentToggle}>
              <Ionicons name="time-outline" size={15} color={colors.primary} />
              <Text style={styles.attachmentToggleText}>Riwayat koreksi {revisionsByRecord[item.id] ? `(${revisionsByRecord[item.id].length})` : ''}</Text>
              {revisionLoadingId === item.id ? <ActivityIndicator size="small" color={colors.primary} /> : <Ionicons name={expandedRevisionId === item.id ? 'chevron-up' : 'chevron-down'} size={14} color={colors.primary} />}
            </Pressable>
            {expandedRevisionId === item.id ? <View style={styles.attachmentPanel}>
              {(revisionsByRecord[item.id] ?? []).length === 0 ? <Text style={styles.attachmentEmpty}>Belum ada koreksi pada catatan ini.</Text> :
                (revisionsByRecord[item.id] ?? []).map(revision => <View key={revision.id} style={styles.revisionRow}>
                  <Text style={styles.attachmentName}>Versi {revision.revisionNumber} · {dateLabel(revision.createdAt)}</Text>
                  <Text style={styles.attachmentStatus}>Judul sebelumnya: {revision.snapshot.title ?? '—'}</Text>
                  {revision.changeReason ? <Text style={styles.attachmentStatus}>Alasan: {revision.changeReason}</Text> : null}
                </View>)}
            </View> : null}
            <Pressable onPress={() => void toggleAttachments(item.id)} style={styles.attachmentToggle}>
              <Ionicons name="attach-outline" size={15} color={colors.primary} />
              <Text style={styles.attachmentToggleText}>Lampiran {attachmentsByRecord[item.id] ? `(${attachmentsByRecord[item.id].length})` : ''}</Text>
              <Ionicons name={expandedRecordId === item.id ? 'chevron-up' : 'chevron-down'} size={14} color={colors.primary} />
            </Pressable>
            {expandedRecordId === item.id ? <View style={styles.attachmentPanel}>
              {attachmentLoadingId === item.id ? <ActivityIndicator color={colors.primary} /> :
                (attachmentsByRecord[item.id] ?? []).length === 0
                  ? <Text style={styles.attachmentEmpty}>Belum ada dokumen terlampir.</Text>
                  : (attachmentsByRecord[item.id] ?? []).map(attachment => <View key={attachment.id} style={styles.attachmentRow}>
                    <Ionicons name="document-outline" size={15} color={colors.primary} />
                    <View style={{ flex: 1 }}>
                      <Text style={styles.attachmentName} numberOfLines={1}>{attachment.filename}</Text>
                      <Text style={styles.attachmentStatus}>{scanStatusLabel[attachment.scanStatus]}</Text>
                    </View>
                    <Text style={styles.attachmentSize}>{(attachment.sizeBytes / (1024 * 1024)).toFixed(1)} MB</Text>
                    <Pressable onPress={() => removeAttachment(attachment.id, item.id)} hitSlop={8} accessibilityRole="button" accessibilityLabel={`Hapus ${attachment.filename}`}><Ionicons name="trash-outline" size={17} color={colors.warning} /></Pressable>
                  </View>)
              }
              <Pressable
                onPress={() => void pickAndUploadAttachment(item.id)}
                disabled={uploadingRecordId === item.id}
                style={[styles.uploadButton, uploadingRecordId === item.id && { opacity: 0.6 }]}
              >
                {uploadingRecordId === item.id ? <ActivityIndicator color={colors.primary} size="small" /> : <Ionicons name="cloud-upload-outline" size={15} color={colors.primary} />}
                <Text style={styles.uploadButtonText}>{uploadingRecordId === item.id ? 'Mengunggah…' : 'Pilih dokumen'}</Text>
              </Pressable>
            </View> : null}
          </View>
        </View>)
      }
      <Text style={styles.disclaimer}>Informasi rekam medis bersifat sensitif. Hanya catat data yang memang ingin disimpan pada profil ini. Status verifikasi tidak boleh dianggap sebagai diagnosis otomatis.</Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 17, paddingBottom: 42 },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 16 },
  back: { width: 40, height: 40, borderRadius: 13, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
  title: { color: colors.text, fontSize: 23, fontWeight: '800' },
  subtitle: { color: colors.textMuted, fontSize: 12, marginTop: 4 },
  notice: { flexDirection: 'row', gap: 9, backgroundColor: colors.primarySoft, borderRadius: 13, padding: 12, marginBottom: 14 },
  noticeText: { color: colors.text, fontSize: 10, lineHeight: 16, flex: 1 },
  addButton: { flexDirection: 'row', justifyContent: 'center', alignItems: 'center', gap: 7, backgroundColor: colors.primary, borderRadius: 12, padding: 12, marginBottom: 18 },
  addText: { color: '#FFFFFF', fontSize: 12, fontWeight: '800' },
  card: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: 17, padding: 14, marginBottom: 22 },
  cardTitle: { color: colors.text, fontSize: 16, fontWeight: '800' },
  label: { color: colors.text, fontSize: 11, fontWeight: '700', marginTop: 13, marginBottom: 7 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 7 },
  chip: { borderWidth: 1, borderColor: colors.border, borderRadius: 18, paddingHorizontal: 9, paddingVertical: 7 },
  chipActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  chipText: { color: colors.textMuted, fontSize: 10, fontWeight: '700' },
  chipTextActive: { color: '#FFFFFF' },
  input: { borderWidth: 1, borderColor: colors.border, backgroundColor: '#FAFCFB', borderRadius: 11, paddingHorizontal: 12, paddingVertical: 11, color: colors.text, fontSize: 12 },
  multiline: { minHeight: 80, textAlignVertical: 'top' },
  sourceNote: { color: colors.textMuted, fontSize: 10, marginTop: 10 },
  saveButton: { backgroundColor: colors.primary, borderRadius: 11, padding: 12, alignItems: 'center', marginTop: 14 },
  saveText: { color: '#FFFFFF', fontSize: 12, fontWeight: '800' },
  listHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  smallText: { color: colors.textMuted, fontSize: 10, marginTop: 4 },
  empty: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: 15, padding: 22, alignItems: 'center', gap: 8 },
  error: { color: colors.warning, fontSize: 11, textAlign: 'center' },
  retry: { color: colors.primary, fontSize: 11, fontWeight: '800' },
  recordCard: { flexDirection: 'row', gap: 10, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: 15, padding: 13, marginBottom: 9 },
  recordIcon: { width: 38, height: 38, borderRadius: 12, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
  recordBody: { flex: 1 },
  recordType: { color: colors.primary, fontSize: 9, fontWeight: '800' },
  recordTitle: { color: colors.text, fontSize: 13, fontWeight: '800', marginTop: 4 },
  description: { color: colors.textMuted, fontSize: 11, lineHeight: 16, marginTop: 5 },
  meta: { color: colors.textMuted, fontSize: 9, marginTop: 5 },
  attachmentToggle: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 10, paddingVertical: 5 },
  revisionRow: { paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: colors.border },
  attachmentToggleText: { color: colors.primary, fontSize: 10, fontWeight: '800', flex: 1 },
  attachmentPanel: { backgroundColor: '#F7FAF8', borderRadius: 10, padding: 9, marginTop: 4 },
  attachmentEmpty: { color: colors.textMuted, fontSize: 10, paddingVertical: 6 },
  attachmentRow: { flexDirection: 'row', alignItems: 'center', gap: 7, paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: colors.border },
  attachmentName: { color: colors.text, fontSize: 10, fontWeight: '700' },
  attachmentStatus: { color: colors.textMuted, fontSize: 9, marginTop: 2 },
  attachmentSize: { color: colors.textMuted, fontSize: 9 },
  uploadButton: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, borderWidth: 1, borderColor: colors.primary, borderRadius: 9, paddingVertical: 8, marginTop: 9 },
  uploadButtonText: { color: colors.primary, fontSize: 10, fontWeight: '800' },
  disclaimer: { color: colors.textMuted, fontSize: 10, lineHeight: 16, marginTop: 18 },
});
