import { getApp } from 'firebase/app';
import { getStorage, ref, uploadBytesResumable } from 'firebase/storage';
import { File } from 'expo-file-system';
import { Platform } from 'react-native';
import { calculateSha256 } from './uploadFingerprint';
import { ModerationApiError, nexverseApiRequest } from './moderation';
import { forgetPendingUpload, getPendingUploadRecoveryRecord, rememberPendingUpload } from './uploadRecovery';

export type UploadAssetType = 'manuscript' | 'cover' | 'attachment';
export type LocalUploadAsset = {
  uri: string;
  name: string;
  mimeType: string;
  size: number;
};
export type UploadProcessingJob = {
  status: 'queued' | 'processing' | 'completed' | 'failed';
  attempts: number;
  availableAt: string;
  lockedAt: string | null;
  completedAt: string | null;
};

export type UploadMalwareScan = {
  status: 'pending' | 'scanning' | 'clean' | 'infected' | 'legacy_unscanned';
  scannedAt: string | null;
  engine: string | null;
};

export type UploadLibraryItem = {
  id: string;
  assetType: UploadAssetType;
  filename: string;
  contentType: string;
  expectedSizeBytes: number;
  uploadedSizeBytes: number | null;
  checksum: string | null;
  status: 'created' | 'uploaded' | 'expired' | 'rejected' | 'processing' | 'ready' | 'failed';
  expiresAt: string;
  createdAt: string;
  uploadedAt: string | null;
  malwareScan: UploadMalwareScan;
  processingMetadata: Record<string, string | number | boolean>;
  processingError: string | null;
  processingJob: UploadProcessingJob | null;
  processedAt: string | null;
};

export type UploadLibraryResponse = {
  items: UploadLibraryItem[];
  counts: Record<'created' | 'uploaded' | 'expired' | 'rejected' | 'processing' | 'ready' | 'failed', number>;
  limit: number;
};

export function getCreatorUploadLibrary(workId: string, filters: { assetType?: UploadAssetType; status?: UploadLibraryItem['status'] } = {}) {
  const params = new URLSearchParams();
  if (filters.assetType) params.set('assetType', filters.assetType);
  if (filters.status) params.set('status', filters.status);
  const query = params.toString();
  return nexverseApiRequest<UploadLibraryResponse>(
    '/nexverse/creator/works/' + encodeURIComponent(workId) + '/uploads/' + (query ? '?' + query : ''),
  );
}

export type UploadSession = {
  id: string;
  assetType: UploadAssetType;
  filename: string;
  contentType: string;
  expectedSizeBytes: number;
  storagePath: string;
  status: 'created' | 'uploaded' | 'expired' | 'rejected';
  expiresAt: string;
};


type ResumableUploadStart = {
  sessionId: string;
  chunkSizeBytes: number;
  expectedSizeBytes: number;
  acknowledgedOffsetBytes: number;
  expiresAt: string;
};

type ResumableUploadStatus = {
  sessionId: string;
  acknowledgedOffsetBytes: number;
  expectedSizeBytes: number;
  complete: boolean;
  expiresAt: string;
};

type UploadFileSource = {
  size: number;
  readBytes: (offset: number, length: number) => Promise<Uint8Array>;
  readChunk: (offset: number, length: number) => Promise<Blob>;
  toBlob: () => Promise<Blob>;
  close: () => void;
  fingerprint: () => Promise<string>;
};

async function openUploadFileSource(asset: LocalUploadAsset): Promise<UploadFileSource> {
  if (Platform.OS === 'web') {
    const response = await fetch(asset.uri);
    if (!response.ok) throw new Error('Berkas lokal tidak dapat dibaca.');
    const blob = await response.blob();
    if (blob.size !== asset.size) {
      throw new Error('Ukuran berkas berubah setelah dipilih. Silakan pilih ulang berkas.');
    }
    const readBytes = async (offset: number, length: number) =>
      new Uint8Array(await blob.slice(offset, offset + length).arrayBuffer());
    return {
      size: blob.size,
      readBytes,
      readChunk: async (offset, length) => new Blob([await readBytes(offset, length)], { type: asset.mimeType }),
      toBlob: async () => blob,
      fingerprint: () => calculateSha256(blob.size, readBytes),
      close: () => undefined,
    };
  }

  const file = new File(asset.uri);
  const handle = file.open();
  if (handle.size !== asset.size) {
    handle.close();
    throw new Error('Ukuran berkas berubah setelah dipilih. Silakan pilih ulang berkas.');
  }
  const readBytes = async (offset: number, length: number) => {
    handle.offset = offset;
    const bytes = await handle.readBytes(length);
    if (bytes.byteLength !== length) {
      throw new Error('Berkas lokal berubah atau tidak dapat dibaca sampai akhir.');
    }
    return bytes;
  };

  return {
    size: asset.size,
    readBytes,
    readChunk: async (offset, length) => new Blob([await readBytes(offset, length)], { type: asset.mimeType }),
    fingerprint: () => calculateSha256(asset.size, readBytes),
    toBlob: async () => {
      const parts: BlobPart[] = [];
      handle.offset = 0;
      while (handle.offset !== null && handle.offset < asset.size) {
        const remaining = asset.size - handle.offset;
        const bytes = await handle.readBytes(Math.min(5 * 1024 * 1024, remaining));
        if (bytes.byteLength === 0) throw new Error('Berkas lokal terpotong saat dibaca.');
        parts.push(bytes);
      }
      return new Blob(parts, { type: asset.mimeType });
    },
    close: () => handle.close(),
  };
}

async function transferViaResumableApi(
  sessionId: string,
  source: UploadFileSource,
  onProgress: (progress: number) => void,
  onCancelReady?: (cancel: () => void) => void,
): Promise<boolean> {
  let start: ResumableUploadStart;
  try {
    start = await nexverseApiRequest<ResumableUploadStart>(
      '/nexverse/creator/uploads/' + encodeURIComponent(sessionId) + '/resumable/start/',
      { method: 'POST', body: '{}' },
    );
  } catch (cause) {
    if (cause instanceof ModerationApiError
      && (cause.code === 'RESUMABLE_UPLOAD_UNAVAILABLE' || cause.status === 404)) {
      return false;
    }
    throw cause;
  }

  if (start.expectedSizeBytes !== source.size
    || start.chunkSizeBytes < 256 * 1024
    || start.chunkSizeBytes % (256 * 1024) !== 0) {
    throw new Error('Konfigurasi sesi resumable tidak cocok dengan berkas yang dipilih.');
  }

  if (start.acknowledgedOffsetBytes < 0 || start.acknowledgedOffsetBytes > source.size) {
    throw new Error('Offset resumable dari server berada di luar ukuran berkas.');
  }
  const controller = new AbortController();
  onCancelReady?.(() => controller.abort());
  let offset = start.acknowledgedOffsetBytes;
  let status = await nexverseApiRequest<ResumableUploadStatus>(
    '/nexverse/creator/uploads/' + encodeURIComponent(sessionId) + '/resumable/status/',
    { signal: controller.signal },
  );
  offset = status.acknowledgedOffsetBytes;
  if (offset < 0 || offset > source.size) {
    throw new Error('Offset resumable dari server berada di luar ukuran berkas.');
  }
  onProgress(Math.min(100, Math.round((offset / source.size) * 100)));

  try {
    while (offset < source.size) {
      const endExclusive = Math.min(offset + start.chunkSizeBytes, source.size);
      const chunk = await source.readChunk(offset, endExclusive - offset);
      let accepted = false;
      let lastError: unknown;

      for (let attempt = 0; attempt < 3 && !accepted; attempt += 1) {
        try {
          const result = await nexverseApiRequest<ResumableUploadStatus>(
            '/nexverse/creator/uploads/' + encodeURIComponent(sessionId) + '/resumable/chunks/',
            {
              method: 'PUT',
              body: chunk,
              signal: controller.signal,
              headers: {
                'Content-Type': 'application/octet-stream',
                'Content-Range': 'bytes ' + offset + '-' + (endExclusive - 1) + '/' + source.size,
              },
            },
          );
          if (result.acknowledgedOffsetBytes > offset) {
            offset = result.acknowledgedOffsetBytes;
            accepted = true;
            onProgress(Math.min(100, Math.round((offset / source.size) * 100)));
            continue;
          }
          lastError = new Error('Server belum mengonfirmasi kemajuan chunk.');
        } catch (cause) {
          if (controller.signal.aborted) throw new Error('Upload dibatalkan.');
          lastError = cause;
        }

        status = await nexverseApiRequest<ResumableUploadStatus>(
          '/nexverse/creator/uploads/' + encodeURIComponent(sessionId) + '/resumable/status/',
          { signal: controller.signal },
        );
        if (status.acknowledgedOffsetBytes > offset) {
          offset = status.acknowledgedOffsetBytes;
          accepted = true;
          onProgress(Math.min(100, Math.round((offset / source.size) * 100)));
        } else if (attempt < 2) {
          await new Promise<void>(resolve => setTimeout(resolve, 500 * (attempt + 1)));
        }
      }

      if (!accepted) {
        throw lastError instanceof Error
          ? lastError
          : new Error('Chunk tidak berhasil dikonfirmasi oleh server.');
      }
    }
  } finally {
    onCancelReady?.(() => undefined);
  }
  return true;
}

async function createCreatorUploadSession(
  workId: string,
  assetType: UploadAssetType,
  asset: LocalUploadAsset,
  sha256: string,
): Promise<UploadSession> {
  return nexverseApiRequest<UploadSession>(
    '/nexverse/creator/works/' + encodeURIComponent(workId) + '/uploads/',
    {
      method: 'POST',
      body: JSON.stringify({
        assetType,
        filename: asset.name,
        contentType: asset.mimeType,
        sizeBytes: asset.size,
        sha256,
      }),
    },
  );
}

export async function uploadCreatorAsset(
  workId: string,
  assetType: UploadAssetType,
  asset: LocalUploadAsset,
  onProgress: (progress: number) => void,
  onCancelReady?: (cancel: () => void) => void,
  onRetry?: (attempt: number, maxAttempts: number) => void,
): Promise<Omit<UploadSession, 'storagePath'>> {
  const source = await openUploadFileSource(asset);
  try {
    if (source.size <= 0) throw new Error('Berkas kosong tidak dapat diunggah.');

    const fingerprint = await source.fingerprint();
    const maxAttempts = 3;
    let session = await createCreatorUploadSession(workId, assetType, asset, fingerprint);
    const rememberSession = () => rememberPendingUpload({
      sessionId: session.id,
      workId,
      filename: session.filename,
      assetType,
      expectedSizeBytes: source.size,
      mimeType: asset.mimeType,
      sha256: fingerprint,
      expiresAt: session.expiresAt,
      createdAt: new Date().toISOString(),
    });
    const closeSession = async () => nexverseApiRequest<UploadSession>(
      '/nexverse/creator/uploads/' + encodeURIComponent(session.id) + '/cancel/',
      { method: 'POST', body: '{}' },
    );
    await rememberSession();

    let lastTransferError: unknown;
    let transferMode: 'resumable' | 'firebase' | null = null;

    for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
      let cancelled = false;
      try {
        const usedResumableApi = await transferViaResumableApi(
          session.id,
          source,
          onProgress,
          cancel => onCancelReady?.(() => {
            cancelled = true;
            cancel();
          }),
        );
        transferMode = usedResumableApi ? 'resumable' : 'firebase';

        if (!usedResumableApi) {
          // The compatibility Firebase SDK requires a whole Blob. Keep this
          // allocation off the normal resumable path and use it only as fallback.
          const blob = await source.toBlob();
          const storage = getStorage(getApp());
          const task = uploadBytesResumable(ref(storage, session.storagePath), blob, {
            contentType: asset.mimeType,
          });
          onProgress(0);
          onCancelReady?.(() => {
            cancelled = true;
            task.cancel();
          });
          await new Promise<void>((resolve, reject) => {
            task.on(
              'state_changed',
              snapshot => {
                const progress = snapshot.totalBytes > 0
                  ? Math.round((snapshot.bytesTransferred / snapshot.totalBytes) * 100)
                  : 0;
                onProgress(progress);
              },
              reject,
              resolve,
            );
          });
        }
      } catch (cause) {
        lastTransferError = cause;
        if (cancelled || (cause instanceof Error && cause.message === 'Upload dibatalkan.')) {
          try {
            await closeSession();
            await forgetPendingUpload(session.id);
          } catch { /* application expiry remains the server-side fallback */ }
          throw new Error('Upload dibatalkan. Sesi yang belum selesai telah ditutup.');
        }

        if (attempt === maxAttempts) {
          if (transferMode === 'firebase') {
            try {
              await closeSession();
              await forgetPendingUpload(session.id);
            } catch { /* expiry remains the cleanup fallback */ }
          }
          break;
        }

        if (transferMode === 'firebase') {
          try {
            await closeSession();
            await forgetPendingUpload(session.id);
          } catch { /* expired session will be rejected by the API */ }
          session = await createCreatorUploadSession(workId, assetType, asset, fingerprint);
          await rememberSession();
        }
        onRetry?.(attempt + 1, maxAttempts);
        await new Promise<void>(resolve => setTimeout(resolve, 1000 * attempt));
        continue;
      } finally {
        onCancelReady?.(() => undefined);
      }

      if (await source.fingerprint() !== fingerprint) {
        try {
          await closeSession();
          await forgetPendingUpload(session.id);
        } catch { /* terminal expiry remains the backend cleanup fallback */ }
        throw new Error('Isi berkas berubah selama upload. Sesi dibatalkan dan tidak akan difinalisasi.');
      }
      const completed = await nexverseApiRequest<Omit<UploadSession, 'storagePath'>>(
        '/nexverse/creator/uploads/' + encodeURIComponent(session.id) + '/complete/',
        { method: 'POST', body: '{}' },
      );
      await forgetPendingUpload(session.id);
      return completed;
    }

    throw lastTransferError instanceof Error
      ? new Error('Upload gagal setelah ' + maxAttempts + ' percobaan. ' + lastTransferError.message)
      : new Error('Upload gagal setelah ' + maxAttempts + ' percobaan. Periksa koneksi lalu coba lagi.');
  } finally {
    source.close();
  }
}

export async function resumeCreatorUploadAsset(
  sessionId: string,
  workId: string,
  asset: LocalUploadAsset,
  onProgress: (progress: number) => void,
  onCancelReady?: (cancel: () => void) => void,
  onRetry?: (attempt: number, maxAttempts: number) => void,
): Promise<Omit<UploadSession, 'storagePath'>> {
  const record = await getPendingUploadRecoveryRecord(sessionId);
  if (!record || record.workId !== workId) {
    throw new Error('Sesi pemulihan tidak ditemukan untuk karya ini.');
  }
  if (Date.parse(record.expiresAt) <= Date.now()) {
    await forgetPendingUpload(sessionId);
    throw new Error('Sesi upload telah kedaluwarsa. Unggah berkas sebagai sesi baru.');
  }
  if (!record.sha256 || !record.mimeType) {
    throw new Error('Sesi lama belum memiliki fingerprint. Unggah ulang berkas untuk membuat sesi yang dapat dipulihkan.');
  }

  const source = await openUploadFileSource(asset);
  try {
    if (source.size !== record.expectedSizeBytes || asset.mimeType !== record.mimeType) {
      throw new Error('Ukuran atau format berkas tidak cocok dengan sesi upload sebelumnya.');
    }
    const expectedFingerprint = record.sha256;
    if (await source.fingerprint() !== expectedFingerprint) {
      throw new Error('Fingerprint SHA-256 berbeda. Berkas ini bukan sumber upload sebelumnya.');
    }

    const maxAttempts = 3;
    let lastError: unknown;
    for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
      let cancelled = false;
      try {
        const supported = await transferViaResumableApi(
          sessionId,
          source,
          onProgress,
          cancel => onCancelReady?.(() => {
            cancelled = true;
            cancel();
          }),
        );
        if (!supported) {
          throw new Error('Backend resumable upload tidak tersedia; sesi lama tidak dapat dilanjutkan dengan aman.');
        }
        if (await source.fingerprint() !== expectedFingerprint) {
          throw new Error('Isi berkas berubah selama pemulihan. Upload tidak akan difinalisasi.');
        }
        const completed = await nexverseApiRequest<Omit<UploadSession, 'storagePath'>>(
          '/nexverse/creator/uploads/' + encodeURIComponent(sessionId) + '/complete/',
          { method: 'POST', body: '{}' },
        );
        await forgetPendingUpload(sessionId);
        return completed;
      } catch (cause) {
        lastError = cause;
        if (cancelled || (cause instanceof Error && cause.message === 'Upload dibatalkan.')) {
          try {
            await nexverseApiRequest<UploadSession>(
              '/nexverse/creator/uploads/' + encodeURIComponent(sessionId) + '/cancel/',
              { method: 'POST', body: '{}' },
            );
            await forgetPendingUpload(sessionId);
          } catch { /* server expiry remains the cleanup fallback */ }
          throw new Error('Pemulihan upload dibatalkan.');
        }
        if (attempt < maxAttempts) {
          onRetry?.(attempt + 1, maxAttempts);
          await new Promise<void>(resolve => setTimeout(resolve, 1000 * attempt));
        }
      } finally {
        onCancelReady?.(() => undefined);
      }
    }
    throw lastError instanceof Error
      ? new Error('Pemulihan gagal setelah ' + maxAttempts + ' percobaan. ' + lastError.message)
      : new Error('Pemulihan upload gagal. Periksa koneksi lalu coba lagi.');
  } finally {
    source.close();
  }
}


export function processCreatorAsset(sessionId: string) {
  return nexverseApiRequest<UploadLibraryItem>(
    '/nexverse/creator/uploads/' + encodeURIComponent(sessionId) + '/process/',
    { method: 'POST', body: '{}' },
  );
}

export type CreatorAssetPreview = {
  url: string;
  filename: string;
  contentType: string;
  expiresAt: string;
  expiresInSeconds: number;
};

export function getCreatorAssetPreview(sessionId: string) {
  return nexverseApiRequest<CreatorAssetPreview>(
    '/nexverse/creator/uploads/' + encodeURIComponent(sessionId) + '/preview/',
  );
}


export type ManuscriptChapterProposal = {
  number: number;
  title: string;
  content: string;
  characters: number;
};

export type ManuscriptExtraction = {
  assetId: string;
  filename: string;
  format: 'PDF' | 'EPUB' | 'TXT';
  proposals: ManuscriptChapterProposal[];
  totalChapters: number;
};

export async function extractCreatorManuscript(
  sessionId: string,
  onStatus?: (status: 'queued' | 'processing') => void,
  signal?: AbortSignal,
) {
  const endpoint = '/nexverse/creator/uploads/' + encodeURIComponent(sessionId) + '/extract/';
  await nexverseApiRequest<{ assetId: string; jobId: string; status: string; attempts: number }>(
    endpoint,
    { method: 'POST', body: '{}', signal },
  );
  onStatus?.('queued');

  let delayMs = 1500;
  for (let attempt = 0; attempt < 240; attempt += 1) {
    await new Promise<void>(resolve => setTimeout(resolve, delayMs));
    const response = await nexverseApiRequest<ManuscriptExtraction & {
      status?: 'queued' | 'processing' | 'completed' | 'failed';
      attempts?: number;
      jobId?: string;
    }>(endpoint, { signal });
    if (response.status === 'queued' || response.status === 'processing') onStatus?.(response.status);
    if (response.status === 'completed' || Array.isArray(response.proposals)) {
      return response as ManuscriptExtraction;
    }
    delayMs = Math.min(5000, Math.round(delayMs * 1.25));
  }
  throw new Error('Ekstraksi masih berjalan. Kembali ke Upload Center dan coba buka hasilnya beberapa saat lagi.');
}

export function importCreatorManuscriptChapters(
  sessionId: string,
  chapters: Array<Pick<ManuscriptChapterProposal, 'title' | 'content'>>,
) {
  return nexverseApiRequest<{ items: Array<{ id: string; number: number; title: string }>; alreadyImported: boolean }>(
    '/nexverse/creator/uploads/' + encodeURIComponent(sessionId) + '/chapters/',
    { method: 'POST', body: JSON.stringify({ chapters }) },
  );
}
