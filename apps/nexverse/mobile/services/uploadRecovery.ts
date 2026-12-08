import AsyncStorage from '@react-native-async-storage/async-storage';
import { ModerationApiError, nexverseApiRequest } from './moderation';

const STORAGE_KEY = '@nexverse/creator-upload-recovery/v1';

export type PendingUploadRecoveryRecord = {
  sessionId: string;
  workId: string;
  filename: string;
  assetType: 'manuscript' | 'cover' | 'attachment';
  expectedSizeBytes: number;
  mimeType?: string;
  sha256?: string;
  expiresAt: string;
  createdAt: string;
};

export type UploadRecoverySummary = {
  reconciled: number;
  waiting: number;
  expired: number;
  unavailable: number;
};

async function readRecords(): Promise<PendingUploadRecoveryRecord[]> {
  const raw = await AsyncStorage.getItem(STORAGE_KEY);
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item): item is PendingUploadRecoveryRecord =>
      Boolean(item)
      && typeof item === 'object'
      && typeof (item as PendingUploadRecoveryRecord).sessionId === 'string'
      && typeof (item as PendingUploadRecoveryRecord).workId === 'string'
      && typeof (item as PendingUploadRecoveryRecord).expiresAt === 'string',
    );
  } catch {
    await AsyncStorage.removeItem(STORAGE_KEY);
    return [];
  }
}

async function writeRecords(records: PendingUploadRecoveryRecord[]) {
  if (records.length === 0) {
    await AsyncStorage.removeItem(STORAGE_KEY);
    return;
  }
  await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(records.slice(-30)));
}

export async function rememberPendingUpload(record: PendingUploadRecoveryRecord) {
  const records = await readRecords();
  await writeRecords([
    ...records.filter(item => item.sessionId !== record.sessionId),
    record,
  ]);
}

export async function getPendingUploadRecoveryRecords(workId: string): Promise<PendingUploadRecoveryRecord[]> {
  return (await readRecords()).filter(item => item.workId === workId && Date.parse(item.expiresAt) > Date.now());
}

export async function getPendingUploadRecoveryRecord(sessionId: string): Promise<PendingUploadRecoveryRecord | null> {
  return (await readRecords()).find(item => item.sessionId === sessionId) ?? null;
}

export async function forgetPendingUpload(sessionId: string) {
  const records = await readRecords();
  await writeRecords(records.filter(item => item.sessionId !== sessionId));
}

/**
 * Reconcile sessions left behind when the app was closed during a transfer.
 * The backend completion endpoint verifies the actual Firebase object metadata.
 * This can finalize an object that finished uploading before the app closed.
 * Incomplete resumable sessions remain available for source-file reselection and verification.
 */
export async function recoverPendingUploads(workId: string): Promise<UploadRecoverySummary> {
  const records = (await readRecords()).filter(item => item.workId === workId);
  const summary: UploadRecoverySummary = {
    reconciled: 0,
    waiting: 0,
    expired: 0,
    unavailable: 0,
  };

  for (const record of records) {
    if (Date.parse(record.expiresAt) <= Date.now()) {
      await forgetPendingUpload(record.sessionId);
      summary.expired += 1;
      continue;
    }

    try {
      await nexverseApiRequest(
        '/nexverse/creator/uploads/' + encodeURIComponent(record.sessionId) + '/complete/',
        { method: 'POST', body: '{}' },
      );
      await forgetPendingUpload(record.sessionId);
      summary.reconciled += 1;
    } catch (cause) {
      if (cause instanceof ModerationApiError) {
        if (cause.code === 'UPLOAD_OBJECT_NOT_FOUND') {
          summary.waiting += 1;
          continue;
        }
        if (cause.status === 404 || cause.status === 410 || cause.code === 'UPLOAD_METADATA_MISMATCH') {
          await forgetPendingUpload(record.sessionId);
          summary.expired += 1;
          continue;
        }
      }
      summary.unavailable += 1;
    }
  }

  return summary;
}
