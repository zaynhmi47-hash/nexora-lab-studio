import { getApp } from 'firebase/app';
import { getStorage, ref, uploadBytesResumable } from 'firebase/storage';
import { nexverseApiRequest } from './moderation';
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

export async function uploadCreatorAsset(
  workId: string,
  assetType: UploadAssetType,
  asset: LocalUploadAsset,
  onProgress: (progress: number) => void,
  onCancelReady?: (cancel: () => void) => void,
  onRetry?: (attempt: number, maxAttempts: number) => void,
): Promise<Omit<UploadSession, 'storagePath'>> {
  // Read the local file once. Every transfer retry gets a fresh server session
  // and object path, so a partially written Firebase object is never reused.
  const fileResponse = await fetch(asset.uri);
  if (!fileResponse.ok) throw new Error('Berkas lokal tidak dapat dibaca.');
  const blob = await fileResponse.blob();
  if (blob.size !== asset.size) {
    throw new Error('Ukuran berkas berubah setelah sesi upload dibuat. Silakan pilih ulang berkas.');
  }

  const maxAttempts = 3;
  let lastTransferError: unknown;

  for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
    const session = await nexverseApiRequest<UploadSession>(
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

    await rememberPendingUpload({
      sessionId: session.id,
      workId,
      filename: session.filename,
      assetType,
      expectedSizeBytes: asset.size,
      expiresAt: session.expiresAt,
      createdAt: new Date().toISOString(),
    });

    const closeUnfinishedSession = async () => {
      await nexverseApiRequest<UploadSession>(
        '/nexverse/creator/uploads/' + encodeURIComponent(session.id) + '/cancel/',
        { method: 'POST', body: '{}' },
      );
    };

    const storage = getStorage(getApp());
    const task = uploadBytesResumable(ref(storage, session.storagePath), blob, {
      contentType: asset.mimeType,
    });

    onProgress(0);
    onCancelReady?.(() => task.cancel());

    try {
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
    } catch (cause) {
      lastTransferError = cause;
      try {
        await closeUnfinishedSession();
        await forgetPendingUpload(session.id);
      } catch { /* server expiry is the fallback; recovery metadata is retained */ }
      if (task.snapshot.state === 'canceled') {
        throw new Error('Upload dibatalkan. Sesi yang belum selesai telah ditutup.');
      }
      if (attempt === maxAttempts) break;

      onRetry?.(attempt + 1, maxAttempts);
      await new Promise<void>(resolve => setTimeout(resolve, 1000 * attempt));
      continue;
    } finally {
      onCancelReady?.(() => undefined);
    }

    // Do not repeat the binary transfer when completion fails: the object may
    // already exist and the idempotent completion endpoint can be retried safely.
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
