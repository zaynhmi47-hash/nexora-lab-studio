import { createContext, useContext, useMemo, type PropsWithChildren } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

import { useDatingSession } from '@/src/auth/session';


export type DatingDatePlan = {
  id: string; match_id: string; organizer_id: string; partner_id: string; can_respond: boolean;
  activity: string; title: string; starts_at: string; timezone: string;
  location_name: string; notes: string; status: 'proposed' | 'accepted' | 'declined' | 'cancelled' | 'completed';
  responded_at: string | null; created_at: string;
  cancelled_by?: string | null; cancelled_at?: string | null; completed_at?: string | null;
  reschedule?: { proposed_by: string; starts_at: string; timezone: string; location_name: string; notes: string; can_respond: boolean } | null;
};
export type DatingRelationshipMilestone = {
  stage: string; label: string; acknowledged_by_me: boolean;
  acknowledged_by_partner: boolean; mutually_acknowledged: boolean;
};
export type DatingMoment = {
  id: string;
  author: { id: string; display_name: string; photo_url: string };
  caption: string;
  media_url: string;
  media_type?: 'image' | 'video' | '';
  thumbnail_url?: string | null;
  visibility: 'public' | 'private';
  created_at: string;
  is_own: boolean;
  like_count: number;
  comment_count: number;
  is_liked_by_me: boolean;
  moderation_status?: 'pending' | 'approved' | 'rejected';
  moderation_reason?: string;
};

export type DatingMomentComment = { id: string; author: { id: string; display_name: string }; body: string; created_at: string; is_own: boolean; replies: DatingMomentComment[] };


export type DiscoveryProfile = { id: string; displayName: string; age: number | null; birthDate: string | null; bio: string; photoUrl: string | null; relationshipIntent: string; interests: string[]; education: string; occupation: string; locationCity: string; locationCountry: string; maxDistanceKm: number; profileCompletion: number; compatibilityScore: number; distanceKm: number | null; sharedInterests: string[] };
export type DatingProfile = DiscoveryProfile & { discoveryEnabled: boolean; preferredMinAge: number; preferredMaxAge: number };
export type Match = { id: string; userA: string; userB: string; matchedAt: string; counterpart: DiscoveryProfile | null; conversationId: string | null; lastMessage: { body: string; createdAt: string; senderId: string } | null; unreadCount: number };
const DEVICE_PRESENCE_ID = `mobile-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
const IDENTITY_DEVICE_KEY = 'nexora.identity.device-id';
let identityDeviceIdPromise: Promise<string> | null = null;

async function getIdentityDeviceId(): Promise<string> {
  if (!identityDeviceIdPromise) {
    identityDeviceIdPromise = (async () => {
      const generated = () => Array.from({ length: 4 }, () => Math.random().toString(36).slice(2, 12)).join('').slice(0, 32);
      if (Platform.OS === 'web') return generated();
      try {
        const existing = await SecureStore.getItemAsync(IDENTITY_DEVICE_KEY);
        if (existing && existing.length >= 16) return existing;
        const next = generated();
        await SecureStore.setItemAsync(IDENTITY_DEVICE_KEY, next);
        return next;
      } catch {
        // Device metadata is optional; storage failure must not block normal API access.
        return generated();
      }
    })();
  }
  return identityDeviceIdPromise;
}

export type DatingMessage = { id: string; senderId: string; body: string; createdAt: string; readAt: string | null };
export type DatingNotification = { id: string; type: string; title: string; body: string; data: Record<string, unknown>; createdAt: string; readAt: string | null };
export type DatingProfileMedia = { id: string; url: string; mediaType: 'image'; sortOrder: number; isPrimary: boolean };
export type DatingNotificationPreferences = { push_enabled: boolean; match_push_enabled: boolean; message_push_enabled: boolean; safety_push_enabled: boolean; date_plan_push_enabled: boolean };
export type DatingAccountSecurity = { account_status: string; risk_level: 'low' | 'medium' | 'high' | 'critical'; risk_profile_updated_at: string | null; security_events: Array<{ type: string; created_at: string }> };
export type NexoraIdentityDevice = { id: string; display_name: string; platform: string; first_seen_at: string; last_seen_at: string; trusted_at: string | null; revoked_at: string | null; is_currently_revoked: boolean };
export type NexoraLoginEvent = { event_type: string; occurred_at: string; device: { display_name: string; platform: string } | null };
export type DatingSafetyReport = { id: string; reason: string; status: 'open' | 'investigating' | 'action_taken' | 'dismissed'; created_at: string; reviewed_at: string | null };
export type DatingBlockedUser = { user_id: string; display_name: string; photo_url: string; blocked_at: string };
export type DatingMomentAppeal = { id: string; moment_id: string; message: string; status: 'open' | 'accepted' | 'rejected'; reviewer_note: string; created_at: string; reviewed_at: string | null };
type WireProfile = { id: string; display_name: string; birth_date: string | null; age: number | null; bio: string; photo_url: string | null; relationship_intent: string; discovery_enabled?: boolean; preferred_min_age: number; preferred_max_age: number; interests?: string[]; education?: string; occupation?: string; location_city?: string; location_country?: string; max_distance_km?: number; profile_completion?: number; compatibility_score?: number; distance_km?: number | null; shared_interests?: string[] };

const mapProfile = (item: WireProfile): DiscoveryProfile => ({ id: item.id, displayName: item.display_name, age: item.age, birthDate: item.birth_date, bio: item.bio, photoUrl: item.photo_url, relationshipIntent: item.relationship_intent, interests: item.interests ?? [], education: item.education ?? "", occupation: item.occupation ?? "", locationCity: item.location_city ?? "", locationCountry: item.location_country ?? "", maxDistanceKm: item.max_distance_km ?? 100, profileCompletion: item.profile_completion ?? 0, compatibilityScore: item.compatibility_score ?? 0, distanceKm: item.distance_km ?? null, sharedInterests: item.shared_interests ?? [] });

export class DatingApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly payload: unknown,
  ) {
    super(message);
    this.name = 'DatingApiError';
  }
}

function apiErrorMessage(payload: unknown, status: number): string {
  const fallback = `Nexora Dating API request failed (${status}).`;
  if (!payload || typeof payload !== 'object') {
    return typeof payload === 'string' && payload.trim() ? payload : fallback;
  }

  const data = payload as Record<string, unknown>;
  if (typeof data.detail === 'string' && data.detail.trim()) return data.detail;

  const messages = Object.entries(data).flatMap(([field, value]) => {
    const label = field.replaceAll('_', ' ');
    if (typeof value === 'string' && value.trim()) return [`${label}: ${value}`];
    if (Array.isArray(value)) {
      return value.filter((item): item is string => typeof item === 'string' && Boolean(item.trim()))
        .map((item) => `${label}: ${item}`);
    }
    return [];
  });
  return messages.length ? messages.join(' · ') : fallback;
}

class DatingApi {
  constructor(private readonly baseUrl: string, private readonly token: string | null) {}
  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const isFormData = typeof FormData !== 'undefined' && init?.body instanceof FormData;
    let response: Response;
    try {
      response = await fetch(this.baseUrl + path, {
        ...init,
        headers: {
          Accept: 'application/json',
          ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
          ...(this.token ? { Authorization: 'Bearer ' + this.token } : {}),
          'X-Nexora-Device-ID': await getIdentityDeviceId(),
          ...(init?.headers ?? {}),
        },
      });
    } catch (error) {
      if (error instanceof TypeError) {
        throw new DatingApiError(
          'Tidak dapat terhubung ke server. Periksa koneksi internet dan coba lagi.',
          0,
          error,
        );
      }
      throw error;
    }

    if (!response.ok) {
      const body = await response.text();
      let payload: unknown = body;
      if (body) {
        try {
          payload = JSON.parse(body);
        } catch {
          payload = body;
        }
      }
      throw new DatingApiError(apiErrorMessage(payload, response.status), response.status, payload);
    }

    return response.json() as Promise<T>;
  }
  getMoments(options: { cursor?: string; limit?: number } = {}) { const query = new URLSearchParams(); if (options.cursor) query.set('cursor', options.cursor); if (options.limit) query.set('limit', String(options.limit)); const suffix = query.toString(); return this.request<{ items: DatingMoment[]; next_cursor: string | null }>(`/api/v1/dating/moments/${suffix ? `?${suffix}` : ''}`); }
  createMoment(payload: { caption: string; media_url?: string; visibility: 'public' | 'private'; file?: { uri: string; name: string; type: string } }) { if (payload.file) { const form = new FormData(); form.append('caption', payload.caption); form.append('visibility', payload.visibility); form.append('file', payload.file as unknown as Blob); return this.request<DatingMoment>('/api/v1/dating/moments/', { method: 'POST', body: form }); } return this.request<DatingMoment>('/api/v1/dating/moments/', { method: 'POST', body: JSON.stringify({ caption: payload.caption, media_url: payload.media_url, visibility: payload.visibility }) }); }
  deleteMoment(momentId: string) { return this.request<{ status: 'deleted'; media_cleanup_queued: boolean }>('/api/v1/dating/moments/?moment_id=' + encodeURIComponent(momentId), { method: 'DELETE' }); }
  likeMoment(momentId: string) { return this.request<{ status: 'liked'; reaction_id: string }>('/api/v1/dating/moments/' + momentId + '/reactions/', { method: 'POST' }); }
  unlikeMoment(momentId: string) { return this.request<{ status: 'unliked' }>('/api/v1/dating/moments/' + momentId + '/reactions/', { method: 'DELETE' }); }
  getMomentComments(momentId: string) { return this.request<{ items: DatingMomentComment[] }>('/api/v1/dating/moments/' + momentId + '/comments/'); }
  createMomentComment(momentId: string, body: string, parentId?: string) { return this.request<{ id: string; body: string; moment_id: string; parent_id: string | null; created_at: string }>('/api/v1/dating/moments/' + momentId + '/comments/', { method: 'POST', body: JSON.stringify({ body, ...(parentId ? { parent_id: parentId } : {}) }) }); }
  deleteMomentComment(momentId: string, commentId: string) { return this.request<{ status: 'deleted' }>('/api/v1/dating/moments/' + momentId + '/comments/?comment_id=' + encodeURIComponent(commentId), { method: 'DELETE' }); }
  reportMoment(momentId: string, reason: string, details = '') { return this.request<{ status: 'reported'; report_id: string }>('/api/v1/dating/moments/' + momentId + '/report/', { method: 'POST', body: JSON.stringify({ reason, details }) }); }
  getMyMomentAppeals() { return this.request<{ items: DatingMomentAppeal[] }>('/api/v1/dating/my-appeals/'); }
  appealMoment(momentId: string, message: string) { return this.request<{ id: string; moment_id: string; status: 'open' }>('/api/v1/dating/moments/' + momentId + '/appeal/', { method: 'POST', body: JSON.stringify({ message }) }); }
  async getDiscovery(filters: Record<string, string> = {}) {
    const normalized = { ...filters };
    if (normalized.distance && !normalized.max_distance_km) {
      normalized.max_distance_km = normalized.distance;
      delete normalized.distance;
    }
    Object.keys(normalized).forEach((key) => {
      if (!normalized[key]) delete normalized[key];
    });
    const query = new URLSearchParams(normalized).toString();
    const wire = await this.request<{ items: WireProfile[]; next_cursor: string | null }>(`/api/v1/dating/discovery/${query ? `?${query}` : ''}`);
    return { items: wire.items.map(mapProfile), nextCursor: wire.next_cursor };
  }
  getProfile(profileId: string) { return this.request<WireProfile>(`/api/v1/dating/profile/${profileId}/`).then(mapProfile); }
  getProfileMedia(profileId: string) { return this.request<{ items: DatingProfileMedia[] }>(`/api/v1/dating/profile/${profileId}/media/`); }
  addProfileMedia(profileId: string, payload: { url: string; media_type: 'image'; sort_order?: number; is_primary?: boolean }) { return this.request<DatingProfileMedia>(`/api/v1/dating/profile/${profileId}/media/`, { method: 'POST', body: JSON.stringify(payload) }); }
  uploadProfileMedia(profileId: string, asset: { uri: string; name: string; mimeType?: string | null }) { const form = new FormData(); form.append('file', { uri: asset.uri, name: asset.name, type: asset.mimeType ?? 'image/jpeg' } as unknown as Blob); return this.request<DatingProfileMedia>(`/api/v1/dating/profile/${profileId}/media/`, { method: 'POST', body: form }); }
  updateProfileMedia(profileId: string, mediaId: string, payload: { sort_order?: number; is_primary?: boolean }) { return this.request<DatingProfileMedia>(`/api/v1/dating/profile/${profileId}/media/`, { method: 'PATCH', body: JSON.stringify({ media_id: mediaId, ...payload }) }); }
  removeProfileMedia(profileId: string, mediaId: string) { return this.request<{ status: 'deleted' }>(`/api/v1/dating/profile/${profileId}/media/?media_id=${encodeURIComponent(mediaId)}`, { method: 'DELETE' }); }
  async getMyProfile(): Promise<DatingProfile> {
    const p = await this.request<WireProfile>('/api/v1/dating/profile/me/');
    return { ...mapProfile(p), discoveryEnabled: p.discovery_enabled ?? true, preferredMinAge: p.preferred_min_age, preferredMaxAge: p.preferred_max_age };
  }
  async updateMyProfile(payload: Record<string, unknown>) {
    const p = await this.request<WireProfile>('/api/v1/dating/profile/me/', { method: 'PATCH', body: JSON.stringify(payload) });
    return { ...mapProfile(p), discoveryEnabled: p.discovery_enabled ?? true, preferredMinAge: p.preferred_min_age, preferredMaxAge: p.preferred_max_age };
  }
  swipe(profileId: string, action: 'like' | 'pass') {
    return this.request<{ status: 'accepted'; matched: boolean; match_id: string | null }>('/api/v1/dating/swipes/', { method: 'POST', body: JSON.stringify({ target_profile_id: profileId, action }) });
  }
  getMatches() { return this.request<{ items: Array<{ id: string; userA: string; userB: string; matchedAt: string; counterpart: WireProfile | null; conversationId: string | null; lastMessage: { body: string; createdAt: string; senderId: string } | null; unreadCount: number }> }>('/api/v1/dating/matches/').then((result) => ({ items: result.items.map((item) => ({ ...item, counterpart: item.counterpart ? mapProfile(item.counterpart) : null })) })); }
  getConversationInbox() { return this.request<{ items: Array<{ id: string; userA: string; userB: string; matchedAt: string; counterpart: WireProfile | null; conversationId: string; lastMessage: { body: string; createdAt: string; senderId: string } | null; unreadCount: number }> }>('/api/v1/dating/conversations/').then((result) => ({ items: result.items.map((item) => ({ ...item, counterpart: item.counterpart ? mapProfile(item.counterpart) : null })) })); }
  getMyReports() { return this.request<{ items: DatingSafetyReport[] }>('/api/v1/dating/my-reports/'); }
  getBlockedUsers() { return this.request<{ items: DatingBlockedUser[] }>('/api/v1/dating/blocks/'); }
  unblockUser(userId: string) { return this.request<{ status: 'unblocked' }>('/api/v1/dating/blocks/?target_user_id=' + encodeURIComponent(userId), { method: 'DELETE' }); }
  getAccountSecurity() { return this.request<DatingAccountSecurity>('/api/v1/dating/account/security/'); }
  getIdentityDevices() { return this.request<{ items: NexoraIdentityDevice[] }>('/api/v1/identity/devices/'); }
  getIdentityLoginHistory(limit = 30) { return this.request<{ items: NexoraLoginEvent[] }>('/api/v1/identity/login-history/?limit=' + limit); }
  registerCurrentIdentityDevice() {
    return getIdentityDeviceId().then((device_id) => this.request<{ data: NexoraIdentityDevice }>('/api/v1/identity/devices/', {
      method: 'POST',
      body: JSON.stringify({
        device_id,
        display_name: (Platform.OS === 'ios' ? 'iOS' : Platform.OS === 'android' ? 'Android' : 'Web') + ' device',
        platform: ['ios', 'android', 'web'].includes(Platform.OS) ? Platform.OS : 'other',
      }),
    }));
  }
  revokeAllIdentitySessions() {
    return this.request<{ status: 'revoked'; scope: 'all_firebase_sessions'; message: string }>('/api/v1/identity/sessions/revoke-all/', {
      method: 'POST',
      body: JSON.stringify({}),
    });
  }
  getIdentityDevices() { return this.request<{ items: NexoraIdentityDevice[] }>('/api/v1/identity/devices/'); }
  getIdentityLoginHistory(limit = 30) { return this.request<{ items: NexoraLoginEvent[] }>('/api/v1/identity/login-history/?limit=' + limit); }
  registerCurrentIdentityDevice() {
    return getIdentityDeviceId().then((device_id) => this.request<{ data: NexoraIdentityDevice }>('/api/v1/identity/devices/', {
      method: 'POST',
      body: JSON.stringify({ device_id, display_name: (Platform.OS === 'ios' ? 'iOS' : Platform.OS === 'android' ? 'Android' : 'Web') + ' device', platform: ['ios', 'android', 'web'].includes(Platform.OS) ? Platform.OS : 'other' }),
    }));
  }
  revokeAllIdentitySessions() { return this.request<{ status: 'revoked'; scope: 'all_firebase_sessions'; message: string }>('/api/v1/identity/sessions/revoke-all/', { method: 'POST', body: JSON.stringify({}) }); }
  getNotifications() { return this.request<{ items: DatingNotification[]; unreadCount: number }>('/api/v1/dating/notifications/'); }
  markNotificationsRead(notificationId?: string) { return this.request<{ status: 'read'; id?: string; updated?: number }>('/api/v1/dating/notifications/', { method: 'POST', body: JSON.stringify(notificationId ? { notification_id: notificationId } : {}) }); }
  getNotificationPreferences() { return this.request<DatingNotificationPreferences>('/api/v1/dating/notification-preferences/'); }
  updateNotificationPreferences(payload: Partial<DatingNotificationPreferences>) { return this.request<DatingNotificationPreferences>('/api/v1/dating/notification-preferences/', { method: 'PATCH', body: JSON.stringify(payload) }); }
  setConversationPresence(conversationId: string) { return this.request<{ status: 'active'; device_id: string }>(`/api/v1/dating/conversations/${conversationId}/presence/`, { method: 'POST', body: JSON.stringify({ device_id: DEVICE_PRESENCE_ID }) }); }
  clearConversationPresence(conversationId: string) { return this.request<{ status: 'active' | 'inactive' }>(`/api/v1/dating/conversations/${conversationId}/presence/`, { method: 'DELETE', body: JSON.stringify({ device_id: DEVICE_PRESENCE_ID }) }); }
  registerPushToken(token: string, platform: string) { return this.request<{ id: string; status: 'registered' }>('/api/v1/dating/push-tokens/', { method: 'POST', body: JSON.stringify({ token, platform }) }); }
  unregisterPushToken(token: string) { return this.request<{ status: 'unregistered' }>('/api/v1/dating/push-tokens/', { method: 'DELETE', body: JSON.stringify({ token }) }); }
  getDatePlans() { return this.request<{ items: DatingDatePlan[] }>('/api/v1/dating/date-plans/'); }
  createDatePlan(payload: { match: string; activity: string; title: string; starts_at: string; timezone_name: string; location_name: string; notes?: string }) {
    return this.request<DatingDatePlan>('/api/v1/dating/date-plans/', { method: 'POST', body: JSON.stringify(payload) });
  }
  respondToDatePlan(planId: string, decision: 'accept' | 'decline') {
    return this.request<DatingDatePlan>('/api/v1/dating/date-plans/' + planId + '/response/', { method: 'POST', body: JSON.stringify({ decision }) });
  }
  updateDatePlanLifecycle(planId: string, action: 'cancel' | 'complete') { return this.request<DatingDatePlan>('/api/v1/dating/date-plans/' + planId + '/lifecycle/', { method: 'POST', body: JSON.stringify({ action }) }); }
  proposeDatePlanReschedule(planId: string, payload: { starts_at: string; timezone_name: string; location_name: string; notes?: string }) { return this.request<DatingDatePlan>('/api/v1/dating/date-plans/' + planId + '/reschedule/', { method: 'POST', body: JSON.stringify(payload) }); }
  respondToDatePlanReschedule(planId: string, decision: 'accept' | 'decline') { return this.request<DatingDatePlan>('/api/v1/dating/date-plans/' + planId + '/reschedule/', { method: 'PUT', body: JSON.stringify({ decision }) }); }
  getRelationshipMilestones(matchId: string) {
    return this.request<{ match_id: string; items: DatingRelationshipMilestone[] }>('/api/v1/dating/matches/' + matchId + '/relationship-milestones/');
  }
  acknowledgeRelationshipMilestone(matchId: string, stage: string) {
    return this.request<{ match_id: string; items: DatingRelationshipMilestone[] }>('/api/v1/dating/matches/' + matchId + '/relationship-milestones/', { method: 'POST', body: JSON.stringify({ stage }) });
  }
  createConversation(matchId: string) { return this.request<{ id: string; matchId: string }>('/api/v1/dating/conversations/', { method: 'POST', body: JSON.stringify({ match_id: matchId }) }); }
  getMessages(conversationId: string, options: { before?: string; limit?: number } = {}) { const query = new URLSearchParams(); if (options.before) query.set('before', options.before); if (options.limit) query.set('limit', String(options.limit)); const suffix = query.toString() ? `?${query.toString()}` : ''; return this.request<{ items: DatingMessage[]; next_before: string | null }>(`/api/v1/dating/conversations/${conversationId}/messages/${suffix}`); }
  sendMessage(conversationId: string, body: string, clientMessageId: string) { return this.request<DatingMessage & { clientMessageId: string | null }>(`/api/v1/dating/conversations/${conversationId}/messages/`, { method: 'POST', body: JSON.stringify({ body, client_message_id: clientMessageId }) }); }
  markConversationRead(conversationId: string) { return this.request<{ status: 'read'; updated: number }>(`/api/v1/dating/conversations/${conversationId}/read/`, { method: 'POST' }); }
  getConversation(conversationId: string) { return this.request<{ id: string; matchId: string; active: boolean; counterpartUserId: string; counterpart: DiscoveryProfile }>(`/api/v1/dating/conversations/${conversationId}/`); }
  unmatch(matchId: string) { return this.request<{ status: 'unmatched' }>(`/api/v1/dating/matches/${matchId}/unmatch/`, { method: 'POST' }); }
  blockConversation(conversationId: string) { return this.request<{ status: 'blocked' }>(`/api/v1/dating/conversations/${conversationId}/block/`, { method: 'POST' }); }
  blockUser(userId: string) { return this.request<{ status: 'blocked' }>('/api/v1/dating/blocks/', { method: 'POST', body: JSON.stringify({ target_user_id: userId }) }); }
  reportUser(userId: string, reason: string, details = '') { return this.request<{ status: 'reported'; report_id: string }>('/api/v1/dating/reports/', { method: 'POST', body: JSON.stringify({ target_user_id: userId, reason, details }) }); }
  reportConversation(conversationId: string, reason: string, details = '') { return this.request<{ status: 'reported'; report_id: string }>(`/api/v1/dating/conversations/${conversationId}/report/`, { method: 'POST', body: JSON.stringify({ reason, details }) }); }
}

const ApiContext = createContext<DatingApi | null>(null);
export function DatingApiProvider({ children }: PropsWithChildren) {
  const queryClient = useMemo(() => new QueryClient(), []);
  const { token } = useDatingSession();
  const baseUrl = process.env.EXPO_PUBLIC_NEXORA_API_URL ?? '';
  const api = useMemo(() => new DatingApi(baseUrl, token), [baseUrl, token]);
  return <QueryClientProvider client={queryClient}><ApiContext.Provider value={api}>{children}</ApiContext.Provider></QueryClientProvider>;
}
export function useDatingApi() { const api = useContext(ApiContext); if (!api) throw new Error('useDatingApi must be used inside DatingApiProvider'); return api; }
