import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import { useLocalSearchParams, router } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Linking,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { palette } from '@/constants/theme';
import { getPendingUploadRecoveryRecords, recoverPendingUploads, type PendingUploadRecoveryRecord } from '@/services/uploadRecovery';
import {
  getCreatorUploadLibrary,
  getCreatorAssetPreview,
  processCreatorAsset,
  uploadCreatorAsset,
  resumeCreatorUploadAsset,
  type UploadAssetType,
  type UploadLibraryItem,
  type UploadLibraryResponse,
} from '@/services/uploads';

const MAX_BYTES = 50 * 1024 * 1024;

export default function UploadCenterScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [progress, setProgress] = useState(0);
  const [uploading, setUploading] = useState(false);
  const [currentLabel, setCurrentLabel] = useState('');
  const [retryStatus, setRetryStatus] = useState('');
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');
  const [library, setLibrary] = useState<UploadLibraryResponse | null>(null);
  const [loadingLibrary, setLoadingLibrary] = useState(true);
  const [libraryError, setLibraryError] = useState('');
  const [pendingUploads, setPendingUploads] = useState<PendingUploadRecoveryRecord[]>([]);
  const [resumingId, setResumingId] = useState<string | null>(null);
  const [processingId, setProcessingId] = useState<string | null>(null);
  const [previewingId, setPreviewingId] = useState<string | null>(null);
  const cancelUploadRef = useRef<(() => void) | null>(null);

  const refreshLibrary = useCallback(async (silent = false) => {
    if (!id) return;
    if (!silent) setLoadingLibrary(true);
    setLibraryError('');
    try {
      setLibrary(await getCreatorUploadLibrary(id));
    } catch (cause) {
      setLibraryError(cause instanceof Error ? cause.message : 'Perpustakaan aset gagal dimuat.');
    } finally {
      if (!silent) setLoadingLibrary(false);
    }
  }, [id]);

  useEffect(() => {
    let active = true;
    const restore = async () => {
      if (!id) return;
      try {
        const recovery = await recoverPendingUploads(id);
        const pending = await getPendingUploadRecoveryRecords(id);
        if (!active) return;
        setPendingUploads(pending);
        if (recovery.reconciled > 0) {
          setSuccess(recovery.reconciled + ' unggahan yang sudah tersimpan berhasil disinkronkan kembali.');
        }
        if (recovery.waiting > 0) {
          setError(recovery.waiting + ' sesi upload belum memiliki berkas lengkap di penyimpanan. Pilih ulang berkas jika transfer sebelumnya terputus.');
        }
        if (recovery.unavailable > 0) {
          setError('Status ' + recovery.unavailable + ' sesi upload belum dapat diperiksa. Coba muat ulang saat koneksi tersedia.');
        }
      } catch {
        if (active) setError('Riwayat pemulihan upload belum dapat dibaca. Periksa koneksi lalu muat ulang.');
      } finally {
        if (active) await refreshLibrary();
      }
    };
    void restore();
    return () => { active = false; };
  }, [id, refreshLibrary]);

  useEffect(() => {
    if (!library?.items.some(item => item.status === 'processing')) return;
    const timer = setTimeout(() => { void refreshLibrary(true); }, 2500);
    return () => clearTimeout(timer);
  }, [library, refreshLibrary]);

  const statusLabel = (status: UploadLibraryItem['status']) => ({
    created: 'Menunggu upload',
    uploaded: 'Tersimpan · siap diperiksa',
    processing: 'Menunggu / sedang diperiksa oleh worker',
    ready: 'Lolos pemindaian keamanan dan pemeriksaan struktur',
    failed: 'Pemeriksaan gagal · dapat dicoba lagi',
    expired: 'Kedaluwarsa',
    rejected: 'Ditolak · berkas tidak lolos pemeriksaan',
  })[status];

  const formatBytes = (bytes: number) => bytes < 1024 * 1024
    ? Math.max(1, Math.round(bytes / 1024)) + ' KB'
    : (bytes / (1024 * 1024)).toFixed(1) + ' MB';

  const runProcessing = async (item: UploadLibraryItem) => {
    setProcessingId(item.id);
    setError('');
    setSuccess('');
    try {
      const result = await processCreatorAsset(item.id);
      setSuccess(result.status === 'ready'
        ? result.filename + ' lolos pemeriksaan struktur dokumen.'
        : result.filename + ' masuk antrean pemeriksaan. Status akan diperbarui otomatis.');
      await refreshLibrary();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Pemeriksaan dokumen gagal.');
      await refreshLibrary();
    } finally {
      setProcessingId(null);
    }
  };


  const openAssetPreview = async (item: UploadLibraryItem) => {
    setPreviewingId(item.id);
    setError('');
    try {
      const preview = await getCreatorAssetPreview(item.id);
      await Linking.openURL(preview.url);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Pratinjau aset tidak dapat dibuka.');
    } finally {
      setPreviewingId(null);
    }
  };

  const chooseAndUpload = async (assetType: UploadAssetType) => {
    setError('');
    setSuccess('');
    const isCover = assetType === 'cover';
    const result = await DocumentPicker.getDocumentAsync({
      type: isCover
        ? ['image/jpeg', 'image/png', 'image/webp']
        : assetType === 'attachment'
          ? ['application/pdf', 'image/jpeg', 'image/png']
          : ['application/pdf', 'application/epub+zip', 'text/plain'],
      copyToCacheDirectory: true,
      multiple: false,
    });
    if (result.canceled || !result.assets?.[0]) return;

    const file = result.assets[0];
    if (!file.size || file.size < 1 || file.size > MAX_BYTES) {
      setError('Ukuran berkas harus lebih dari 0 dan maksimal 50 MB.');
      return;
    }
    if (!file.mimeType) {
      setError('Format berkas tidak dapat dikenali. Pilih format yang didukung.');
      return;
    }

    setUploading(true);
    setProgress(0);
    setRetryStatus('');
    setCurrentLabel(file.name);
    try {
      const uploaded = await uploadCreatorAsset(
        id,
        assetType,
        { uri: file.uri, name: file.name, mimeType: file.mimeType, size: file.size },
        setProgress,
        cancel => { cancelUploadRef.current = cancel; },
        (attempt, maxAttempts) => {
          setRetryStatus('Koneksi terputus. Mencoba ulang (' + attempt + '/' + maxAttempts + ') dari offset yang dikonfirmasi server…');
        },
      );
      setRetryStatus('');
      setSuccess(uploaded.filename + ' berhasil diunggah dan menunggu pemeriksaan.');
      await refreshLibrary();
    } catch (cause) {
      setRetryStatus('');
      setError(cause instanceof Error ? cause.message : 'Upload gagal. Periksa koneksi lalu coba lagi.');
      // Keep the server-created session visible so a failed transfer is not hidden.
      setPendingUploads(await getPendingUploadRecoveryRecords(id));
      await refreshLibrary();
    } finally {
      cancelUploadRef.current = null;
      setUploading(false);
    }
  };


  const resumePending = async (record: PendingUploadRecoveryRecord) => {
    setError('');
    setSuccess('');
    const picked = await DocumentPicker.getDocumentAsync({
      type: record.assetType === 'cover'
        ? ['image/jpeg', 'image/png', 'image/webp']
        : record.assetType === 'attachment'
          ? ['application/pdf', 'image/jpeg', 'image/png']
          : ['application/pdf', 'application/epub+zip', 'text/plain'],
      copyToCacheDirectory: true,
      multiple: false,
    });
    if (picked.canceled || !picked.assets?.[0]) return;
    const file = picked.assets[0];
    if (!file.size || file.size > MAX_BYTES || !file.mimeType) {
      setError('Berkas harus berukuran 1 byte sampai 50 MB dan memiliki format yang dikenali.');
      return;
    }

    setUploading(true);
    setResumingId(record.sessionId);
    setProgress(0);
    setRetryStatus('');
    setCurrentLabel(file.name);
    try {
      const result = await resumeCreatorUploadAsset(
        record.sessionId,
        id,
        { uri: file.uri, name: file.name, mimeType: file.mimeType, size: file.size },
        setProgress,
        cancel => { cancelUploadRef.current = cancel; },
        (attempt, maxAttempts) => setRetryStatus('Menyambungkan ulang chunk (' + attempt + '/' + maxAttempts + ')…'),
      );
      setSuccess(result.filename + ' berhasil dilanjutkan dan disinkronkan.');
      setPendingUploads(await getPendingUploadRecoveryRecords(id));
      await refreshLibrary();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Pemulihan upload gagal.');
      setPendingUploads(await getPendingUploadRecoveryRecords(id));
    } finally {
      setRetryStatus('');
      cancelUploadRef.current = null;
      setResumingId(null);
      setUploading(false);
    }
  };

  return (
    <ScrollView style={s.page} contentContainerStyle={s.content}>
      <Pressable onPress={() => router.back()} style={s.back}>
        <Ionicons name="arrow-back" size={18} color={palette.ink} />
        <Text style={s.backText}>Kembali ke editor karya</Text>
      </Pressable>
      <Text style={s.kicker}>NEXVERSE CREATOR TOOLS</Text>
      <Text style={s.title}>Upload Center</Text>
      <Text style={s.subtitle}>
        Unggah manuskrip dan aset karya ke penyimpanan Nexverse. Setiap unggahan diverifikasi oleh backend sebelum dapat digunakan dalam proses publikasi.
      </Text>

      <View style={s.info}>
        <Ionicons name="shield-checkmark-outline" size={20} color={palette.green} />
        <View style={s.infoCopy}>
          <Text style={s.infoTitle}>Upload privat dan terkontrol</Text>
          <Text style={s.infoBody}>Berkas disimpan di Firebase Storage pada ruang milik akun yang sedang masuk.</Text>
        </View>
      </View>

      {pendingUploads.length > 0 ? (
        <>
          <Text style={s.section}>Upload yang dapat dilanjutkan</Text>
          <Text style={s.cardBody}>Pilih ulang berkas asli. Nexverse memeriksa SHA-256 sebelum melanjutkan dari offset yang dikonfirmasi server.</Text>
          {pendingUploads.map(record => (
            <View key={record.sessionId} style={s.assetRow}>
              <View style={s.assetIcon}><Ionicons name="cloud-upload-outline" size={20} color={palette.green} /></View>
              <View style={s.assetCopy}>
                <Text style={s.assetName} numberOfLines={1}>{record.filename}</Text>
                <Text style={s.cardBody}>{record.sha256 ? 'Fingerprint tersedia · sesi aktif' : 'Sesi lama · perlu upload ulang'}</Text>
              </View>
              <Pressable disabled={uploading || !record.sha256} onPress={() => void resumePending(record)} style={s.processButton}>
                <Text style={s.processText}>{resumingId === record.sessionId ? 'Memeriksa…' : 'Lanjutkan'}</Text>
              </Pressable>
            </View>
          ))}
        </>
      ) : null}
      <Text style={s.section}>Pilih jenis berkas</Text>
      <Pressable disabled={uploading} onPress={() => void chooseAndUpload('manuscript')} style={s.uploadCard}>
        <View style={s.fileIcon}><Ionicons name="document-text-outline" size={24} color={palette.green} /></View>
        <View style={s.cardCopy}>
          <Text style={s.cardTitle}>Manuskrip</Text>
          <Text style={s.cardBody}>PDF, EPUB, atau TXT · Maks. 50 MB</Text>
        </View>
        <Ionicons name="cloud-upload-outline" size={21} color={palette.green} />
      </Pressable>
      <Pressable disabled={uploading} onPress={() => void chooseAndUpload('cover')} style={s.uploadCard}>
        <View style={s.fileIcon}><Ionicons name="image-outline" size={24} color={palette.green} /></View>
        <View style={s.cardCopy}>
          <Text style={s.cardTitle}>Cover karya</Text>
          <Text style={s.cardBody}>JPG, PNG, atau WEBP · Maks. 50 MB</Text>
        </View>
        <Ionicons name="cloud-upload-outline" size={21} color={palette.green} />
      </Pressable>
      <Pressable disabled={uploading} onPress={() => void chooseAndUpload('attachment')} style={s.uploadCard}>
        <View style={s.fileIcon}><Ionicons name="attach-outline" size={24} color={palette.green} /></View>
        <View style={s.cardCopy}>
          <Text style={s.cardTitle}>Lampiran pendukung</Text>
          <Text style={s.cardBody}>PDF, JPG, atau PNG · Maks. 50 MB</Text>
        </View>
        <Ionicons name="cloud-upload-outline" size={21} color={palette.green} />
      </Pressable>

      {uploading ? (
        <View style={s.progressCard}>
          <View style={s.progressHeader}>
            <ActivityIndicator size="small" color={palette.green} />
            <Text style={s.progressTitle}>Mengunggah {currentLabel}</Text>
            <Text style={s.percent}>{progress}%</Text>
          </View>
          <View style={s.track}><View style={[s.fill, { width: (String(progress) + '%') as `${number}%` }]} /></View>
          {retryStatus ? <Text style={s.cardBody}>{retryStatus}</Text> : null}
          <View style={s.progressFooter}>
            <Text style={[s.cardBody, { flex: 1 }]}>Upload dapat dibatalkan. Sesi yang belum selesai akan ditutup.</Text>
            <Pressable onPress={() => cancelUploadRef.current?.()} style={s.cancelButton}>
              <Text style={s.cancelText}>Batalkan</Text>
            </Pressable>
          </View>
        </View>
      ) : null}
      {success ? <View style={s.success}><Ionicons name="checkmark-circle" size={19} color={palette.green} /><Text style={s.successText}>{success}</Text></View> : null}
      {error ? <View style={s.errorBox}><Ionicons name="alert-circle-outline" size={19} color="#A34E42" /><Text style={s.errorText}>{error}</Text></View> : null}

      <View style={s.libraryHeader}>
        <View style={{ flex: 1, gap: 3 }}>
          <Text style={s.section}>Perpustakaan aset</Text>
          <Text style={s.cardBody}>Riwayat berkas untuk karya ini</Text>
        </View>
        <Pressable onPress={() => void refreshLibrary()} style={s.refreshButton} disabled={loadingLibrary}>
          <Ionicons name="refresh" size={16} color={palette.green} />
          <Text style={s.refreshText}>Muat ulang</Text>
        </Pressable>
      </View>
      {library ? (
        <View style={s.countRow}>
          <View style={s.countPill}><Text style={s.countValue}>{library.counts.uploaded}</Text><Text style={s.countLabel}>Upload selesai</Text></View>
          <View style={s.countPill}><Text style={s.countValue}>{library.counts.processing}</Text><Text style={s.countLabel}>Diproses</Text></View>
          <View style={s.countPill}><Text style={s.countValue}>{library.counts.failed + library.counts.rejected + library.counts.expired}</Text><Text style={s.countLabel}>Perlu tindakan</Text></View>
        </View>
      ) : null}
      {loadingLibrary ? (
        <View style={s.emptyLibrary}><ActivityIndicator color={palette.green} /><Text style={s.cardBody}>Memuat perpustakaan aset…</Text></View>
      ) : libraryError ? (
        <View style={s.errorBox}><Ionicons name="alert-circle-outline" size={18} color="#A34E42" /><Text style={s.errorText}>{libraryError}</Text></View>
      ) : library?.items.length ? library.items.map(item => (
        <View key={item.id} style={s.assetRow}>
          <View style={s.assetIcon}>
            <Ionicons name={item.assetType === 'cover' ? 'image-outline' : item.assetType === 'manuscript' ? 'document-text-outline' : 'attach-outline'} size={21} color={palette.green} />
          </View>
          <View style={s.assetCopy}>
            <Text style={s.assetName} numberOfLines={1}>{item.filename}</Text>
            <Text style={s.cardBody}>{item.assetType === 'cover' ? 'Cover' : item.assetType === 'manuscript' ? 'Manuskrip' : 'Lampiran'} · {formatBytes(item.uploadedSizeBytes ?? item.expectedSizeBytes)}</Text>
            <Text style={s.assetStatus}>
              {item.status === 'ready' && item.malwareScan.status === 'legacy_unscanned'
                ? 'Menunggu pemindaian keamanan ulang'
                : statusLabel(item.status)}
            </Text>
            <Text style={s.assetMeta}>
              {item.malwareScan.status === 'clean'
                ? 'Pemindaian malware: bersih'
                : item.malwareScan.status === 'infected'
                  ? 'Pemindaian malware: ancaman terdeteksi'
                  : item.malwareScan.status === 'scanning'
                    ? 'Pemindaian malware sedang berlangsung'
                    : item.malwareScan.status === 'legacy_unscanned'
                      ? 'Aset lama belum dipindai'
                      : 'Menunggu pemindaian malware'}
            </Text>
            {item.status === 'processing' && item.processingJob ? (
              <>
                <Text style={s.assetMeta}>
                  {item.processingJob.status === 'queued' ? 'Dalam antrean worker' : 'Worker sedang memeriksa berkas'}
                  {item.processingJob.attempts > 0 ? ' · Percobaan ' + item.processingJob.attempts : ''}
                </Text>
                {item.processingJob.status === 'processing' && item.processingJob.lockedAt ? (
                  <Text style={s.assetMeta}>Lease worker diperbarui {new Date(item.processingJob.lockedAt).toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' })}</Text>
                ) : null}
              </>
            ) : null}
            {item.processingError ? <Text style={s.assetError}>{item.processingError}</Text> : null}
            {item.status === 'ready' && item.processingMetadata.format ? <Text style={s.assetMeta}>{String(item.processingMetadata.format)}{typeof item.processingMetadata.pageCount === 'number' ? ' · ' + item.processingMetadata.pageCount + ' halaman' : typeof item.processingMetadata.words === 'number' ? ' · ' + item.processingMetadata.words.toLocaleString('id-ID') + ' kata' : typeof item.processingMetadata.width === 'number' ? ' · ' + item.processingMetadata.width + ' × ' + item.processingMetadata.height + ' px' : ''}</Text> : null}
            {item.status === 'uploaded' || item.status === 'failed' || (item.status === 'ready' && item.malwareScan.status === 'legacy_unscanned') ? <Pressable disabled={processingId !== null} onPress={() => void runProcessing(item)} style={s.processButton}><Text style={s.processText}>{processingId === item.id ? 'Memeriksa…' : item.malwareScan.status === 'legacy_unscanned' ? 'Pindai ulang aset lama' : item.status === 'failed' ? 'Coba lagi' : 'Periksa berkas'}</Text></Pressable> : null}
            {item.status === 'ready' && item.malwareScan.status === 'clean' && ['application/pdf', 'image/jpeg', 'image/png', 'image/webp'].includes(item.contentType) ? <Pressable disabled={previewingId !== null} onPress={() => void openAssetPreview(item)} style={s.processButton}><Text style={s.processText}>{previewingId === item.id ? 'Membuka pratinjau…' : 'Pratinjau aman · tautan 5 menit'}</Text></Pressable> : null}
            {item.status === 'ready' && item.assetType === 'manuscript' && item.malwareScan.status === 'clean' ? <Pressable onPress={() => router.push('/creator/works/' + id + '/import?assetId=' + encodeURIComponent(item.id))} style={s.processButton}><Text style={s.processText}>Ekstrak & tinjau bab</Text></Pressable> : null}
            {item.status === 'ready' && item.assetType === 'manuscript' && item.malwareScan.status !== 'clean' ? <Text style={s.assetMeta}>Ekstraksi dikunci sampai pemindaian malware memberikan hasil bersih.</Text> : null}
          </View>
          <Text style={s.assetDate}>{new Date(item.createdAt).toLocaleDateString('id-ID', { day: '2-digit', month: 'short' })}</Text>
        </View>
      )) : (
        <View style={s.emptyLibrary}><Ionicons name="folder-open-outline" size={25} color={palette.muted} /><Text style={s.cardBody}>Belum ada aset. Berkas yang berhasil diunggah akan muncul di sini.</Text></View>
      )}
      <Text style={s.footnote}>Pemindaian malware ClamAV dan pemeriksaan struktur wajib selesai sebelum aset siap. Pemindaian bukan persetujuan moderasi. EPUB/TXT dapat diekstrak menjadi usulan bab untuk ditinjau dan disimpan sebagai draf. PDF kini dapat diperiksa dan diekstrak menjadi usulan bab. Teks hasil ekstraksi tetap harus ditinjau kreator; tidak ada konten yang diterbitkan otomatis.</Text>
    </ScrollView>
  );
}

const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: palette.paper },
  content: { padding: 20, paddingBottom: 40, gap: 12 },
  back: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8 },
  backText: { color: palette.ink, fontSize: 12, fontWeight: '700' },
  kicker: { color: palette.green, fontSize: 9, fontWeight: '900', letterSpacing: 1.5 },
  title: { color: palette.ink, fontSize: 29, fontWeight: '900' },
  subtitle: { color: palette.muted, fontSize: 12, lineHeight: 19 },
  info: { flexDirection: 'row', gap: 11, padding: 14, borderRadius: 13, backgroundColor: palette.mint, marginVertical: 7 },
  infoCopy: { flex: 1, gap: 3 },
  infoTitle: { color: palette.greenDark, fontSize: 12, fontWeight: '900' },
  infoBody: { color: palette.greenDark, fontSize: 10, lineHeight: 16 },
  section: { color: palette.ink, fontSize: 16, fontWeight: '900', marginTop: 7 },
  uploadCard: { minHeight: 76, padding: 13, borderRadius: 14, borderWidth: 1, borderColor: palette.line, backgroundColor: palette.surface, flexDirection: 'row', alignItems: 'center', gap: 12 },
  fileIcon: { width: 46, height: 46, borderRadius: 12, backgroundColor: palette.mint, alignItems: 'center', justifyContent: 'center' },
  cardCopy: { flex: 1, gap: 4 },
  cardTitle: { color: palette.ink, fontSize: 13, fontWeight: '900' },
  cardBody: { color: palette.muted, fontSize: 10, lineHeight: 15 },
  progressCard: { padding: 14, backgroundColor: palette.surface, borderRadius: 13, borderWidth: 1, borderColor: palette.line, gap: 10 },
  progressHeader: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  progressTitle: { color: palette.ink, fontSize: 11, fontWeight: '800', flex: 1 },
  percent: { color: palette.green, fontSize: 11, fontWeight: '900' },
  track: { height: 7, borderRadius: 6, backgroundColor: palette.line, overflow: 'hidden' },
  fill: { height: 7, borderRadius: 6, backgroundColor: palette.green },
  success: { flexDirection: 'row', gap: 8, alignItems: 'center', backgroundColor: palette.mint, borderRadius: 11, padding: 12 },
  successText: { color: palette.greenDark, fontSize: 11, flex: 1, lineHeight: 16 },
  progressFooter: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  cancelButton: { paddingVertical: 7, paddingHorizontal: 11, borderRadius: 8, backgroundColor: palette.rose },
  cancelText: { color: '#8E443A', fontSize: 10, fontWeight: '900' },
  errorBox: { flexDirection: 'row', gap: 8, alignItems: 'center', backgroundColor: palette.rose, borderRadius: 11, padding: 12 },
  errorText: { color: '#8E443A', fontSize: 11, flex: 1, lineHeight: 16 },
  libraryHeader: { flexDirection: 'row', alignItems: 'center', marginTop: 16 },
  refreshButton: { flexDirection: 'row', alignItems: 'center', gap: 5, padding: 8 },
  refreshText: { color: palette.green, fontSize: 10, fontWeight: '800' },
  countRow: { flexDirection: 'row', gap: 8 },
  countPill: { flex: 1, padding: 10, borderRadius: 11, backgroundColor: palette.surface, borderWidth: 1, borderColor: palette.line, gap: 2 },
  countValue: { color: palette.ink, fontSize: 18, fontWeight: '900' },
  countLabel: { color: palette.muted, fontSize: 9 },
  assetRow: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 11, borderRadius: 12, backgroundColor: palette.surface, borderWidth: 1, borderColor: palette.line },
  assetIcon: { width: 40, height: 40, borderRadius: 10, backgroundColor: palette.mint, alignItems: 'center', justifyContent: 'center' },
  assetCopy: { flex: 1, gap: 3 },
  assetName: { color: palette.ink, fontSize: 11, fontWeight: '900' },
  assetStatus: { color: palette.greenDark, fontSize: 9, fontWeight: '700' },
  assetDate: { color: palette.muted, fontSize: 9 },
  assetMeta: { color: palette.muted, fontSize: 9 },
  assetError: { color: '#A34E42', fontSize: 9, lineHeight: 13 },
  processButton: { alignSelf: 'flex-start', paddingVertical: 4, paddingHorizontal: 8, borderRadius: 7, backgroundColor: palette.mint, marginTop: 3 },
  processText: { color: palette.greenDark, fontSize: 9, fontWeight: '900' },
  emptyLibrary: { alignItems: 'center', justifyContent: 'center', gap: 8, padding: 22, borderRadius: 12, borderWidth: 1, borderStyle: 'dashed', borderColor: palette.line },
  footnote: { color: palette.muted, fontSize: 10, lineHeight: 16, marginTop: 8 },
});
