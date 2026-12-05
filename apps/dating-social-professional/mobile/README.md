# Nexora Dating — Mobile

Expo SDK 57 / React Native 0.86 / Expo Router 57 client for the Dating Social Professional product.

## Architecture

- `app/` contains routes only.
- `src/api/` owns API contracts/client boundaries.
- `src/auth/` owns client session state.
- TanStack Query owns server state.
- Zustand and local state may own UI/client state as the feature grows.
- Backend authority remains in `services/nexora-api/`.

The current discover screen is intentionally a thin vertical slice. It establishes routing and API contracts without inventing a client-side matching engine or fake production data.


## Moments mobile slice

- Added the Moments tab with authenticated feed loading, pull-to-refresh, text composer, public/private selection, optional media URL, and owner-only delete action.
- TanStack Query owns feed state and invalidates after successful create/delete mutations.
- Direct media upload, video playback, reactions, comments, pagination, and moderation UI are intentionally deferred; the current API supports a media URL only.


## Moments interaction API client

- Mobile API provider now exposes feed creation/deletion, like/unlike, comment listing/creation/deletion, and the feed interaction counters/liked-by-me state.
- The current Moments screen still needs the interaction controls and comment thread UI; this commit adds the typed API boundary only.


## Moments interaction UI

- Moment cards now expose like/unlike actions and live interaction counters.
- Comment threads load on demand, support top-level comments and one-level replies, and refresh feed counters after successful mutations.
- Comment and reaction requests use the authenticated dating API provider; loading, retry, pending, and error states are surfaced in the UI.
- The current mobile thread UI does not yet expose comment deletion or reporting controls; these require ownership/session mapping and the next moderation slice.


## UI/UX foundation — November 2026

The mobile client now has a shared visual token foundation in `src/ui/tokens.ts`:
- Warm neutral surfaces, deep plum primary, coral accent, semantic status colors.
- Shared spacing, radius, typography, and card shadow scales.
- Primary tab navigation uses consistent Ionicons, active/inactive states, notification badge styling, and keyboard-aware tab behavior.
- Discovery now uses a compact editorial heading, a collapsible filter panel (instead of permanently consuming vertical space), and a clearer profile-card surface hierarchy.

### Product design direction

- **Discover:** profile-first discovery, strong photo hierarchy, concise compatibility/context, progressive filters, accessible swipe alternatives.
- **Moments:** immersive social feed with clear creator identity, media-first cards, visible engagement and safety actions.
- **Matches / Chats:** separate relationship discovery from active conversations; do not remove either route until the product flow is consolidated deliberately.
- **Profile:** guided profile completion, gallery management, intent and interests, privacy and safety controls.
- **System:** consistent loading, empty, error, disabled, pressed, and accessibility states; support compact Android screens and safe areas.

The tokens are a foundation, not a claim that every screen has been migrated. Remaining UI work includes Moments, Matches, Chats, Profile, Notifications, settings/Security Center, responsive QA, and visual regression checks.


### Moments UI/UX overhaul

- Migrated Moments screen surfaces and controls to the shared warm-neutral / plum / coral design direction.
- Added a compact header with refresh action and clearer content hierarchy.
- Made the composer collapsible so the feed can take priority after the user finishes composing.
- Improved feed card elevation, media presentation, interaction spacing, and comment panel styling.
- Preserved existing API behavior: upload, public/private visibility, moderation messaging, likes, comments/replies, reporting, and owner deletion.
- This is a presentation-layer improvement; no backend contract or moderation policy was changed.


### Matches and Chats UI/UX overhaul

- Matches now has a clear connection summary, richer match rows, unread indicators, relative context, and an intentional empty state that routes to Discover.
- Chats now has a dedicated inbox presentation, last-message preview/time, unread badges, a clear empty state, and a pending state while opening a conversation.
- Both screens use the shared design tokens and maintain pull-to-refresh.
- Existing API behavior is preserved: both screens currently source rows from `getMatches()`; tapping a row reuses its conversation ID when present or creates/opens a conversation through the existing API.
- The Chats screen now reads from the dedicated authenticated `GET /api/v1/dating/conversations/` inbox endpoint. The endpoint returns only active conversations and reuses server-authoritative match visibility, account-status, block, last-message, and unread-count rules.
- Chats now supports client-side search over the loaded conversation names/message previews and an unread-only filter. These are presentation filters over the server-returned inbox, not server-side search or pagination.
- Opening a conversation always asks the API to resolve the active conversation for its match, avoiding stale cached conversation IDs across rematch cycles.
- Live message delivery remains polling-based; WebSocket/realtime delivery, server-side search, and cursor pagination for the inbox are still future work.


### Profile UI/UX overhaul

- Reworked the Profile tab into a guided, section-based editing experience using the shared Nexora Dating visual tokens.
- Added a profile-completion progress surface, photo gallery management, primary-photo selection, ordering/removal controls, and photo-library upload while retaining the existing profile media API.
- Grouped editable identity, bio, relationship intent, interests, education, occupation, city, and discovery preferences into clearer sections.
- Added pull-to-refresh, loading/error states, inline save feedback, basic age/distance validation, and accessible labels for photo actions.
- Kept all writes on the existing dating API methods; no new backend fields or endpoints are assumed.


### Date Planner & Relationship Journey UI

- Added a dedicated Date Planner route reachable from the Matches screen; it is registered as a hidden route so the six primary tabs remain unchanged.
- Date Planner supports choosing an activity, entering date/time/place/notes, validating required fields, and reviewing a local plan preview.
- Added a five-stage relationship journey guide: First hello, Getting to know, First date, Building trust, and Defining the relationship.
- Added first-date safety guidance and copy that reinforces mutual consent, personal boundaries, and each relationship's own pace.
- **Persistence boundary:** the backend persistence layer and authenticated endpoints are now implemented (see below), but this mobile screen has not yet been wired to the API. Until that client integration is complete, the current preview and journey state remain local and are not saved, synced, or shared.

### Date Planner backend — first persistence slice

- Added PostgreSQL-backed `DatingDatePlan` and `DatingRelationshipMilestone` models with migration `0020_date_planner_relationship_journey`.
- Date plans are attached to an existing active mutual match. The organizer proposes a plan; only the matched partner can accept or decline. The API rejects self-invitations, inactive matches, blocked pairs, and past start times.
- Each participant acknowledges relationship milestones independently. The API exposes whether the current user, their partner, or both have acknowledged each stage; it does not infer a relationship status or automatically advance a couple.
- In-app notification records are created for invitations, responses, and milestone acknowledgements.
- Endpoints:
  - `GET/POST /api/v1/dating/date-plans/`
  - `POST /api/v1/dating/date-plans/<plan_id>/response/` with `decision: accept|decline`
  - `GET/POST /api/v1/dating/matches/<match_id>/relationship-milestones/`
- The current slice does not yet include editing/cancelling plans, reminders, calendar integration, partner-visible UI, or automated milestone progression. Backend tests and migration execution still need to be run in the Codespaces environment.

### Date Planner mobile API integration

- The Date Planner screen now uses the authenticated dating API provider and TanStack Query for matches, date plans, and per-match relationship milestones.
- Users can select an active match, submit a future-dated invitation with device-local time and IANA timezone, and see sent/received plans synchronized from the server.
- Invited participants can accept or decline proposed plans; the API response includes a viewer-scoped `can_respond` flag so organizers do not see response controls.
- Each participant can acknowledge each relationship stage once. The screen shows separate acknowledgement states and highlights only mutual agreement.
- Query caches are refreshed after successful creation, response, and milestone acknowledgement. The screen includes loading, empty, error, and pending states.
- The mobile integration is committed, but Expo typecheck, device testing, and backend migration/API tests have not yet been run in Codespaces. The current API has no plan edit/cancel controls or reminder scheduling.


### Date Planner lifecycle and mutual rescheduling — backend/API slice

- Added cancellation and completion lifecycle actions. Either participant can cancel a proposed or accepted plan; a plan can only be marked completed after its scheduled start time.
- Added a reschedule proposal flow for accepted plans. Either participant can propose a future date/time, timezone, location, and notes; the other participant must explicitly accept or decline before the stored plan changes.
- A plan can have only one pending reschedule proposal. Cancellation clears any pending proposal. Lifecycle and reschedule writes are serialized with row locks and return conflict responses for invalid state transitions.
- Added migration `0021_date_plan_lifecycle_reschedule` and API routes:
  - `POST /api/v1/dating/date-plans/<plan_id>/lifecycle/` with `action: cancel|complete`
  - `POST /api/v1/dating/date-plans/<plan_id>/reschedule/` to propose a change
  - `PUT /api/v1/dating/date-plans/<plan_id>/reschedule/` with `decision: accept|decline`
- Mobile API provider methods and response types are available; the Date Planner screen now exposes cancellation, completion, proposal editing, and partner accept/decline controls.
- Scheduled reminders are intentionally not claimed: they need a durable background scheduler/worker and delivery policy, not a client-side timer. Migration, Django tests, and Expo typecheck/device QA still need to run in Codespaces.


### Date Planner lifecycle UI integration

- Connected the Date Planner screen to the lifecycle and reschedule API methods.
- Accepted plans can show a pending reschedule proposal; only the other participant sees accept/decline controls. The proposer sees a waiting-for-partner state.
- Either participant can propose a future date/time, timezone, location, and optional notes; the proposal form validates a future local time before sending.
- Participants can cancel proposed or accepted plans after a confirmation prompt. Accepted plans whose scheduled time has passed can be marked completed.
- Query state refreshes after lifecycle and reschedule mutations. This UI is wired to the backend contracts but has not yet been typechecked or tested on a device.
- Durable scheduled reminders are not part of this slice. They require a configured production scheduler/worker and a reliable push-delivery policy; a mobile timer alone would not be dependable.

### Chat history pagination and scroll stability

- The message-history API uses a stable compound ordering by creation time and message ID for cursor pagination so messages sharing a timestamp are not skipped between pages.
- The chat screen preserves its history cursor across five-second refreshes of the newest message page; polling no longer rewinds the cursor and causes the same older page to repeat.
- Loading older messages keeps the current visible position instead of forcing the scroll view to jump to the newest message. Automatic scrolling remains enabled while the reader is already near the bottom.
- Backend regression coverage checks that a history page boundary remains complete and duplicate-free when messages share an identical timestamp.
- The transport is still polling-based. WebSocket delivery, server-side inbox search, attachment upload, and device-level QA remain separate work.

### Inbox unread-count synchronization

- Opening a conversation and successfully marking incoming messages as read immediately clears that conversation's unread badge in the local inbox cache, then refreshes the server-authoritative inbox and matches summaries.
- Sending a message refreshes both the dedicated conversation inbox and match summary so the preview and timestamp remain current.
- Backend regression coverage verifies that the unread count is visible before marking messages read and becomes zero in the conversation inbox afterward.
- If the read request fails, the client does not clear the unread badge optimistically; it retains the error and exposes a retry action.
- Conversation detail responses expose the counterpart's Nexora account ID separately from the dating profile ID. Read-receipt detection compares message sender IDs against the account ID, avoiding profile/account identifier mismatches.

### Reliable message delivery and idempotent retries

- Each mobile send attempt receives a stable UUID client message key. The key is retained when a request fails and reused by Retry, so a timeout after server commit cannot create a second message.
- The backend stores the client key per conversation and sender with a conditional uniqueness constraint. Repeated requests with the same key and body return the original message and do not dispatch another message notification.
- Reusing an existing key with different message content is rejected rather than silently overwriting or creating a duplicate.
- Failed drafts remain in the composer and are locked until the user retries or explicitly chooses Edit message. Editing discards the old retry key and starts a new send identity.
- Requests without a client key remain supported for older clients. The migration adds a nullable field, so existing message rows are preserved.
- This improves retry safety over the existing HTTP polling transport; it does not yet provide offline queueing, guaranteed background delivery, or WebSocket realtime.

### Persistent drafts and offline message outbox

- Chat drafts and pending message payloads are stored locally using Expo SecureStore, which uses the platform secure storage facilities rather than an unencrypted application preference store.
- Message bodies are split into bounded Unicode-safe chunks so a maximum-length draft does not depend on a single oversized secure-storage value. Metadata records the stable client message key, chunk count, and update time.
- Drafts are restored when the conversation screen is reopened. A pending message is retried once after restoration, and can be retried again when the app returns to the foreground or through the explicit retry action.
- The same idempotency key is retained for a pending send. The backend remains authoritative and deduplicates retries; local persistence does not claim delivery until the API confirms success.
- Successful delivery clears the secure local draft/outbox. Failed sends retain the body and key. Users can explicitly edit a failed message to discard its old key and start a new send.
- If secure storage cannot persist the pending message, the app blocks the send attempt and exposes a save retry instead of sending a message that could not be safely retried.
- This is a foreground-resumable outbox, not an operating-system background task. Guaranteed background delivery, cross-device draft sync, and server-side offline queueing remain out of scope.


### Realtime chat transport

- The mobile chat screen opens an authenticated WebSocket at `/ws/v1/dating/conversations/{conversationId}/` on native iOS/Android clients. The Firebase bearer token is sent in the Authorization header; tokens are not placed in the URL.
- The socket is read/event transport only. Message creation, retries, read receipts, and safety actions continue to use the authenticated REST API so the server remains authoritative and idempotency behavior is preserved.
- Realtime events include new messages, read receipts, counterpart typing state, and online/offline presence. Presence is hydrated from the existing authenticated conversation-presence heartbeat and expires for display when stale.
- The client reconnects with bounded exponential backoff. On reconnect it invalidates message, inbox, and match caches to recover events missed while disconnected.
- Five-second message polling remains enabled whenever the socket is disconnected. Expo Web also retains polling because browser WebSocket authentication headers are not portable across web runtimes in this implementation.
- The server revalidates conversation membership, active account/match state, and block state during socket activity. A rejected or disabled socket does not disable REST chat.
- Production rollout is feature-gated with `DATING_REALTIME_ENABLED=True` and requires `REDIS_URL` so channel groups work across multiple ASGI workers. Keep the flag disabled until Redis and an ASGI deployment are provisioned. Development without Redis uses the in-memory channel layer and is single-process only.


### Realtime reliability hardening

- WebSocket connect/disconnect no longer broadcasts user online/offline state. A socket is a transport connection and may close while another app session remains active; user presence is driven only by the authenticated REST heartbeat.
- Disconnect broadcasts a final typing=false event so a counterpart does not retain a stale typing indicator after an abrupt socket close.
- Typing frames are emitted once per typing burst by the mobile client and throttled per WebSocket connection by the server. Invalid typing payloads are rejected; ping frames are rate-limited and oversized frames are closed.
- The mobile UI expires an online indicator after the 55-second heartbeat freshness window if an offline event is missed during network loss.
- Rate limits currently apply per socket connection. A shared per-user Redis quota and fleet-wide connection admission limit remain a deployment hardening task before enabling realtime for large public traffic.

- Realtime now applies shared Redis admission control when REDIS_URL is configured: at most five active sockets per account, with a 120-second renewable lease. Disconnect removes only the current socket lease.
- Typing and ping quotas are shared across the account's devices and backend workers. The mobile client sends a ping every 30 seconds while the socket is open to renew its Redis connection lease. If Redis governance is unavailable, the socket closes temporarily; REST polling and message delivery remain available.

- Conversation presence now includes a client-runtime `device_id`; the mobile API provider keeps the same identifier for the app runtime and sends it on heartbeat and clear requests.
- The backend maintains an account-level aggregate for legacy notification consumers. Disconnecting one runtime does not mark the account offline while another unexpired runtime remains active.

### Presence lifecycle and recovery

- Presence requests carry the current mobile runtime's device ID; leaving a conversation clears only that runtime's session.
- A backgrounded or force-closed app may not be able to send a final clear request. The backend expires sessions after the 55-second heartbeat freshness window.
- Block and unmatch revoke all device presence sessions for the affected conversation immediately on the backend.
- The current device ID is runtime-scoped, not a permanent installation identifier. Relaunching the app creates a new session ID; the old session is removed by expiry.

### Realtime safety and identity-session revocation

- A block or unmatch closes all sockets for the affected conversation; the chat screen displays a neutral access-revoked message and returns to the previous route.
- Firebase ID tokens are revalidated by an independent backend task every 60 seconds, not only when the client sends a heartbeat. A revoked, expired, or disabled identity closes the socket with code `4401`.
- The client clears its typing timeout, surfaces a session-revoked message, and does not automatically reconnect after access or identity revocation.
- REST remains authoritative for message writes and other durable actions. WebSocket revocation does not replace server-side authorization.
- Device-level QA, Expo typecheck, and live Firebase token-revocation tests remain required before production rollout.