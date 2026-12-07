import { getApp } from 'firebase/app';
import { getStorage, ref, uploadBytesResumable } from 'firebase/storage';
import { ModerationApiError, nexverseApiRequest } from './moderation';
import { forgetPendingUpload, rememberPendingUpload } from './uploadRecovery';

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

async function transferViaResumableApi(
  sessionId: string,
  blob: Blob,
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

  if (start.expectedSizeBytes !== blob.size
    || start.chunkSizeBytes < 256 * 1024
    || start.chunkSizeBytes % (256 * 1024) !== 0) {
    throw new Error('Konfigurasi sesi resumable tidak cocok dengan berkas yang dipilih.');
  }

  if (start.acknowledgedOffsetBytes < 0 || start.acknowledgedOffsetBytes > blob.size) {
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
  if (offset < 0 || offset > blob.size) {
    throw new Error('Offset resumable dari server berada di luar ukuran berkas.');
  }
  onProgress(Math.min(100, Math.round((offset / blob.size) * 100)));

  try {
    while (offset < blob.size) {
      const endExclusive = Math.min(offset + start.chunkSizeBytes, blob.size);
      const chunk = blob.slice(offset, endExclusive);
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
                'Content-Range': 'bytes ' + offset + '-' + (endExclusive - 1) + '/' + blob.size,
              },
            },
          );
          if (result.acknowledgedOffsetBytes > offset) {
            offset = result.acknowledgedOffsetBytes;
            accepted = true;
            onProgress(Math.min(100, Math.round((offset / blob.size) * 100)));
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
          onProgress(Math.min(100, Math.round((offset / blob.size) * 100)));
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
  const fileResponse = await fetch(asset.uri);
  if (!fileResponse.ok) throw new Error('Berkas lokal tidak dapat dibaca.');
  const blob = await fileResponse.blob();
  if (blob.size !== asset.size) {
    throw new Error('Ukuran berkas berubah setelah sesi upload dibuat. Silakan pilih ulang berkas.');
  }

  const maxAttempts = 3;
  let session = await createCreatorUploadSession(workId, assetType, asset);
  const rememberSession = () => rememberPendingUpload({
    sessionId: session.id,
    workId,
    filename: session.filename,
    assetType,
    expectedSizeBytes: asset.size,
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
        blob,
        onProgress,
        cancel => onCancelReady?.(() => {
          cancelled = true;
          cancel();
        }),
      );
      transferMode = usedResumableApi ? 'resumable' : 'firebase';

      if (!usedResumableApi) {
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
        // Keep an incomplete resumable session so its provider offset remains
        // recoverable; direct Firebase fallback sessions are not byte-resumable.
        if (transferMode === 'firebase') {
          try {
            await closeSession();
            await forgetPendingUpload(session.id);
          } catch { /* expiry remains the cleanup fallback */ }
        }
        break;
      }

      if (transferMode === 'firebase') {
        // A Firebase SDK task may have left a partial object. Never reuse its
        // object path for another attempt; allocate a fresh session instead.
        try {
          await closeSession();
          await forgetPendingUpload(session.id);
        } catch { /* expired session will be rejected by the API */ }
        session = await createCreatorUploadSession(workId, assetType, asset);
        await rememberSession();
      }
      // For the resumable API, retry the SAME backend session. Its next status
      // request reconciles Cloud Storage's committed offset before another PUT.
      onRetry?.(attempt + 1, maxAttempts);
      await new Promise<void>(resolve => setTimeout(resolve, 1000 * attempt));
      continue;
    } finally {
      onCancelReady?.(() => undefined);
    }

    // Completion is deliberately outside the transfer retry handler: if it
    // fails, the object may already be committed and must not be re-uploaded.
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
