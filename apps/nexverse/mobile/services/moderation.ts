import { createNexoraApiClient, NexoraApiError } from '@/lib/api/client';

export type ModeratorRole = 'reviewer' | 'publisher' | 'admin';
export type ReviewDecision = 'approved' | 'rejected';
export type ModerationChapter = { id: string; number: number; title: string; summary: string; freePreview: boolean; status: 'draft' | 'published'; content?: string };
export type ModerationHistoryEvent = { decision: ReviewDecision; note: string; moderatorRole: ModeratorRole; createdAt: string };
export type ModerationWork = {
  id: string; slug: string; title: string; synopsis: string; coverImageUrl: string; language: string; genre: string;
  visibility: string; contentRating: string; publicationStatus: string; reviewStatus: 'draft' | 'submitted' | 'approved' | 'rejected';
  reviewNote: string; submittedAt: string | null; author: { id: string; penName: string; slug: string; verified: boolean };
  chapters: ModerationChapter[]; reviewHistory: ModerationHistoryEvent[];
};
export type ModerationQueueResponse = { items: ModerationWork[]; pagination: { page: number; pageSize: number; totalItems: number; totalPages: number } };
export type ModerationDecisionResponse = { workId: string; reviewStatus: 'approved' | 'rejected'; publicationStatus: string; reviewedAt: string; reviewNote: string };
type AccessTokenProvider = () => Promise<string | null>;
let accessTokenProvider: AccessTokenProvider | null = null;
export function configureNexverseAccessTokenProvider(provider: AccessTokenProvider | null) { accessTokenProvider = provider; }

function client() {
  if (!accessTokenProvider) throw new NexoraApiError('Sesi Nexora belum terhubung. Masuk melalui autentikasi Nexora terlebih dahulu.', 401);
  const value = process.env.EXPO_PUBLIC_NEXORA_API_URL?.trim().replace(/\/+$/, '');
  if (!value) throw new NexoraApiError('Alamat Nexora API belum dikonfigurasi.', 0);
  const baseUrl = value.endsWith('/api/v1') ? value : value + '/api/v1';
  return createNexoraApiClient(baseUrl, { getToken: accessTokenProvider });
}
export async function nexverseApiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  try { return await client().request<T>(path, init); }
  catch (error) {
    if (error instanceof NexoraApiError) throw new ModerationApiError(error.message, error.status, (error.payload as { code?: string } | null)?.code ?? null);
    throw error;
  }
}
export class ModerationApiError extends Error {
  constructor(message: string, public status: number, public code: string | null = null) {
    super(message); this.name = 'ModerationApiError';
  }
}
export function getModerationQueue(page = 1, pageSize = 20) {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  return nexverseApiRequest<ModerationQueueResponse>('/nexverse/moderation/queue/?' + params.toString());
}
export function getModerationWork(workId: string) {
  return nexverseApiRequest<ModerationWork>('/nexverse/moderation/works/' + encodeURIComponent(workId) + '/');
}
export function submitModerationDecision(workId: string, decision: 'approve' | 'reject', note: string) {
  return nexverseApiRequest<ModerationDecisionResponse>('/nexverse/moderation/works/' + encodeURIComponent(workId) + '/decision/', { method: 'POST', body: JSON.stringify({ decision, note: note.trim() }) });
}
export function getModerationErrorMessage(error: unknown) {
  if (error instanceof ModerationApiError) {
    if (error.status === 401) return 'Sesi moderator belum tersedia. Silakan masuk melalui Nexora Core.';
    if (error.status === 403) return 'Akun ini tidak memiliki izin untuk tindakan moderasi tersebut.';
    if (error.status === 404) return 'Naskah tidak ditemukan atau sudah tidak tersedia.';
    if (error.status === 409) return error.message;
    return error.message;
  }
  return 'Terjadi kesalahan yang tidak diketahui. Coba lagi.';
}
