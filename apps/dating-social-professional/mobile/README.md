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

- Added the Moments tab with authenticated feed loading, pull-to-refresh, text composer, public/private selection, direct image/video upload, optional legacy media URL, and owner-only delete action.
- Image uploads are resized/compressed on-device; video duration and file size are checked before multipart upload. The backend validates MIME signature and size, stores originals, and queues thumbnail processing.
- Moment cards support image/video playback, optimistic like/unlike, comments and one-level replies, comment deletion by the owner, reporting, moderation status, and rejected-content appeals.
- The feed uses signed keyset cursors ordered by creation timestamp and UUID. The mobile client loads 20 items per page and exposes retryable load-more behavior; pull-to-refresh reconciles the loaded feed.


## Moments interaction API client

- Mobile API provider now exposes feed creation/deletion, like/unlike, comment listing/creation/deletion, and the feed interaction counters/liked-by-me state.
- The typed API boundary is wired to the Moments interaction controls and comment thread UI.


## Moments interaction UI

- Moment cards now expose like/unlike actions and live interaction counters.
- Comment threads load on demand, support top-level comments and one-level replies, and refresh feed counters after successful mutations.
- Comment and reaction requests use the authenticated dating API provider; loading, retry, pending, and error states are surfaced in the UI.
- Comment deletion is exposed only for comments marked is_own by the backend; reporting uses the server-authoritative safety pipeline. Rejected Moment owners can submit one appeal and review its status.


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


### Persistent drafts and Rematch-safe message outbox

- Chat drafts and pending message payloads are stored per conversation ID using Expo SecureStore. A pending message from an earlier match cycle therefore remains isolated under its original conversation ID and is never automatically transferred to a new conversation after Rematch.
- Message bodies are split into bounded Unicode-safe chunks; metadata stores the stable client message key, chunk count, and update time. Restoring a draft validates the UUID retry key, timestamp, chunk metadata, and reconstructed message length; malformed or incomplete records are cleared instead of being sent.
- A pending message is persisted before the send request. Retry reuses the same idempotency key, and the backend remains authoritative for duplicate suppression.
- All send entry points (manual send, restored-draft retry, and foreground resume) share one in-flight guard. The guard remains held until the mutation settles, preventing a foreground event or React state-update delay from dispatching a second concurrent request with the same pending draft.
- A restored outbox is retried only while its conversation detail is active. If the old conversation has been deactivated by unmatch/Rematch, the composer remains unable to send; the client does not redirect the old payload to the new cycle.
- Successful delivery clears the secure local draft/outbox. Block or unmatch clears the local pending payload for that conversation. Storage failures block sending rather than silently losing retry safety.
- This is foreground-resumable storage, not guaranteed OS background delivery or cross-device draft synchronization.


### Integrated realtime chat transport

- Native chat now opens the authenticated WebSocket transport alongside the existing HTTP message query. WebSocket events update message, read-receipt, typing, and presence UI; REST remains authoritative for writes.
- Polling remains enabled as a recovery path when realtime is unavailable, and browser builds remain polling-only until browser-compatible authenticated WebSocket transport is provided.
- Mobile presence heartbeats include a runtime-scoped device identifier. Clearing one runtime no longer forces the account offline when another session remains active.
- The backend rejects sockets when realtime is disabled, revalidates Firebase identity sessions every 60 seconds, and revokes conversation sockets after block/unmatch. Keep production realtime disabled until ASGI workers and Redis are configured.


- When the native WebSocket is connected, message polling pauses. A five-second REST poll resumes when realtime is disconnected. Each successful reconnect receives a presence snapshot and invalidates message, inbox, and match queries to reconcile events missed while offline.


## Moments feed pagination

- The backend combines approved public Moments with the signed-in user's own Moments (including private and pending/rejected owner content), while preserving block and account-visibility exclusions for public content.
- The cursor is signed, expires after 30 days, and uses the compound descending key (created_at, id) so equal timestamps do not skip or duplicate items between pages.
- Invalid or expired cursors return HTTP 400 with a refresh instruction. The mobile client loads 20 items at a time, keeps all pages in TanStack Query, and offers an explicit retry when loading a later page fails.
- Optimistic like/unlike updates and rollback operate across all pages in the infinite-query cache.


## Account security and device activity

Account Security combines the Day-Date risk summary with central Nexora Identity device inventory and login history. Members explicitly register the current client; its opaque identifier is stored in SecureStore on native platforms and sent in the authenticated registration request body only. It is not attached to unrelated API requests. Device metadata storage failure does not block normal API requests. Session revocation remains intentionally unavailable in the mobile UI until a complete Firebase reauthentication/sign-in recovery flow exists; the backend revocation operation is account-wide and cannot revoke one isolated device.


### Central Nexora identity security integration

- Account Security now consumes the shared Nexora Identity device registry and login-history APIs rather than creating a second Day-Date device identity store.
- The mobile client keeps an opaque per-install device identifier in Expo SecureStore and sends it only to the authenticated identity registration endpoint. The backend stores a keyed HMAC fingerprint, not the raw identifier.
- Users can register/view this device and review their recent login/device activity. The mobile UI does not expose session revocation until a central sign-in recovery flow is available.
- The raw identifier is sent only in the explicit authenticated registration request; it is not attached to unrelated API requests. The API does not expose raw device fingerprints or claim IP-based location tracking.
- Device trust remains a separate action requiring recent provider reauthentication; this screen does not mark devices trusted automatically.
