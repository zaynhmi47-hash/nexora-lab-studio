# Dating Social Professional

Nexora's dating + professional-social product domain.

The product owns dating-specific profile, discovery, swipe, match, safety and future conversation workflows. Shared identity, authorization, notifications, audit, files and provider integrations remain owned by Nexora Core.

The product is implemented as a modular domain and is intended to remain service-ready without introducing a microservice prematurely.


## Date Planner device calendar

Accepted Date Plans can be synchronized to the device calendar. Concurrent
calendar mutations for the same plan are serialized to avoid duplicate events
and conflicting updates; different plans can synchronize independently. A
settled operation releases its per-plan lock so users can retry after a failure.


Calendar mutations for the same plan are serialized in a per-plan queue. This
covers creation/sync, reschedule updates, and event removal so lifecycle
operations cannot race each other; different plans remain independent. Failed
operations do not block later retries, and the per-plan queue is released when
all pending operations settle.


Calendar lifecycle safety: when a Date Plan is cancelled or completed in the
current app session, its ID is marked inactive before device-calendar cleanup
is queued. Any stale, not-yet-started sync or reschedule callback for that plan
is rejected, preventing it from recreating an event after lifecycle cleanup.
The guard is scoped to that plan and does not block calendar work for other
plans. The terminal marker is also persisted in SecureStore and checked before
sync or reschedule updates, so the guard survives ordinary app restarts. The
in-memory guard is applied before persistence to block callbacks immediately;
if SecureStore persistence itself fails, the current session remains blocked,
but restart protection cannot be guaranteed until the marker is successfully
written.


Calendar permission recovery: when device-calendar access is denied or revoked,
Date Planner keeps the stored event mapping and reports that calendar cleanup or
sync is incomplete. Permission failures use a distinct error code, so the UI only
offers device settings for permission problems; SecureStore and unexpected
Calendar API failures instead offer a retry without incorrectly directing users
to permission settings. A missing event is treated as a stale mapping only when
the Calendar API confirms that the event no longer exists. A transient Calendar
lookup error propagates without clearing SecureStore, preventing a false stale
result from creating a duplicate event. If the provider confirms absence but SecureStore
cannot clear the stale mapping, the storage error also propagates and recovery stops;
the app does not proceed to create a replacement event with an unresolved mapping.
Regression tests cover confirmed absence, provider lookup failure, and stale-mapping
cleanup failure.


## Date Planner lifecycle reconciliation

When the Date Planner screen is open, returning the app to the foreground invalidates the cached Date Plan query and fetches the server's current lifecycle state. The app uses only server-confirmed `cancelled` or `completed` statuses to persist terminal SecureStore markers and retry removal of linked device-calendar events. This recovers cleanup after the app was suspended or closed before local cleanup finished. Proposed, accepted, and declined plans never create terminal markers. The app does not clear an existing terminal marker based only on missing or stale cached data; terminal lifecycle state remains guarded against stale calendar callbacks. Cleanup failures are retried after a later successful Date Plan refresh or app resume.


Calendar cleanup recovery: foreground reconciliation processes terminal plans independently. If writing the terminal marker or deleting the device event fails (including revoked calendar permission), the plan ID remains in a visible retry list in Date Planner. Retrying repeats only marker persistence and removal; it never creates a calendar event. A failed marker write prevents removal from starting, preserving the safety guard. Successful items are cleared from the retry list while other failed items remain available for another attempt.


The cleanup queue lock serializes read/modify/write operations within the active JavaScript runtime and is covered by tests for overlapping operations and recovery after a failed operation. It is not a cross-process or cross-device distributed lock; the app currently assumes a single active mobile JS runtime. Queue persistence and idempotent event deletion provide restart recovery, but do not claim atomic coordination across multiple app processes.

Lifecycle-triggered cleanup uses the same durable queue immediately after the backend confirms cancellation or completion. The app first applies an in-memory inactive guard, then persists the plan ID in the SecureStore cleanup queue before attempting device-event deletion. It persists the terminal marker and drains the queue only after the intent is durable. If queue or marker persistence fails, deletion does not begin and the ID remains visible for retry; the next successful server reconciliation can also re-enqueue a terminal plan. This closes the gap where a lifecycle mutation could succeed but the app could close before the next Date Plan refresh populated the cleanup queue.

Durable calendar cleanup queue: terminal Date Plan IDs are merged into a deduplicated SecureStore queue before device-calendar deletion begins. Each ID remains queued if permission is revoked, event lookup/deletion fails, or queue persistence fails. Successfully removed events are dequeued only after the updated queue is persisted. The queue is independent of the current Date Plan API response, so cleanup can still be retried after a match becomes unavailable or a terminal plan is no longer returned by the active-match listing. Queue operations are serialized within the app process; event removal remains idempotent when a prior deletion succeeded but its queue update did not.

## Discovery pagination and recovery

The mobile Discovery screen advances past the final profile on the current page
before waiting for the next cursor page. If that request fails, the acted-on
profile is not presented again as an actionable card; the screen exposes a
retry action and resumes at the next page after a successful retry. Initial
discovery failures are shown separately from a genuinely exhausted candidate
list. The API remains authoritative for candidate eligibility, ranking,
cursor validation, and swipe/match creation.

## Relationship Journey

The mobile app exposes the match-scoped Relationship Journey from each match
card. Its stages are loaded from the authenticated relationship-milestone API;
the client does not hardcode the stage catalogue or infer relationship status.
Each participant can acknowledge a stage independently. The UI distinguishes
self acknowledgement, partner acknowledgement, and mutual acknowledgement,
and only the backend response marks a stage as mutually acknowledged. Repeated
acknowledgements are idempotent. Backend regression tests cover participant
authorization, inactive matches, invalid stages, repeated acknowledgement,
and the two-party consent requirement.


## Chat and match synchronization

The mobile Matches and Chats lists refresh the server-backed match summary
periodically so the latest message preview and unread count do not remain stale
after the app stays open. A failed initial list request is rendered as a
recoverable error rather than an empty match list.

The conversation screen refreshes messages while open and marks the conversation
read when newly fetched incoming messages are still unread. After the read API
confirms the update, the local message cache is reconciled and the shared Matches
query is invalidated so unread badges update across both list screens. Read-state
sync failures remain visible and can be retried.

Conversation presence is refreshed every 25 seconds only while the
conversation detail has been confirmed active and the chat screen is focused.
A failed conversation-detail request or a terminal/inactive relationship stops
message polling and presence heartbeats; the screen does not keep polling message
history after the server denies access. The heartbeat is stopped and the
current user's presence is cleared when the screen loses focus. Backend
presence activation locks the match before the conversation and rechecks
participant, account, active-match, active-conversation, and block state, so a
late heartbeat cannot restore presence after a committed block or unmatch.
Presence cleanup is scoped to the requesting user and remains safe after the
relationship becomes inactive. Message sending continues to expose an explicit
retry action after a failed request.

Block and unmatch continue to use the server-authoritative safety endpoints.
The conversation safety action is disabled until conversation details load;
server errors are surfaced to the user, and successful block/unmatch actions
invalidate the match list before returning from the conversation.


Backend chat safety uses a shared match-row lock for message sends, block, and
unmatch. Message creation locks the match before the conversation and rechecks
active account, active match, active conversation, participant membership, and
block state before persisting the message. Blocking acquires matching rows in a
stable order before deactivating the match and conversation. This establishes a
consistent lock order and prevents a message request that starts after a
committed block/unmatch from writing into the inactive conversation.

Conversation API regression tests cover unread aggregation, marking only
counterpart messages as read, rejection of message sends and read receipts after
block/unmatch, non-participant access denial, rejection of stale presence
heartbeats after block/unmatch, and per-user presence cleanup. Read-receipt and
presence mutations now acquire the match row before the conversation row, using
the same lock order as send, block, and unmatch. Database-level race behavior
still requires the PostgreSQL CI job; SQLite/local success alone would not
prove row-lock semantics.


## Moments interactions

The Moments feed exposes approved public posts and the signed-in user's own
posts, including moderation state for the owner's pending or rejected content.
Uploads validate declared MIME type, file signature, and size before storage;
media processing and moderation assessments are queued separately. Automated
moderation records recommendations only; publication or rejection remains a
human review decision. Public feed visibility requires approval.

Moment comments and replies carry an explicit `is_own` flag from the API.
The mobile UI uses that server-owned flag to expose deletion only for comments
authored by the current user. The backend remains authoritative and returns
not-found for deletion attempts against another user's comment. Regression
tests cover ownership serialization, owner deletion, and denial of another
user's deletion. Like/unlike interactions update optimistically in the mobile
feed and roll back to the server-confirmed cache if the request fails. Backend
tests cover idempotent repeated likes, idempotent unlike, relike after unlike,
one notification per active like, and blocked-author visibility. Reply tests
verify that replies attach only to top-level comments belonging to the same
Moment; cross-Moment reply attempts are rejected.


Moderation decisions are serialized with a row lock. The decision and its
safety-audit event commit in the same database transaction, and only a Moment
still in the pending state can be decided through the review endpoint. A
competing or repeated decision receives HTTP 409 instead of silently replacing
the first reviewer outcome. Regression coverage verifies that the first
decision and its single audit event remain authoritative.


Moment media deletion uses a durable storage-cleanup outbox. The API records
cleanup intents for both the original upload and generated thumbnail in the
same transaction that soft-deletes the Moment, then returns without relying on
a synchronous storage call. The media-processing job is soft-deleted in the
same transaction so it cannot create a new thumbnail for removed content.
Run `python manage.py run_moment_media_worker --cleanup --limit 20` on the
worker schedule to process cleanup intents. Storage failures are retried with
exponential backoff; stale processing leases are reclaimed after 15 minutes.
After eight failed attempts the job is marked failed for operator inspection
rather than being silently discarded. The unique storage-object constraint
prevents duplicate cleanup jobs for the same object.


Failed cleanup recovery is explicit and bounded. Operators can inspect failed
rows in `dating_moment_media_cleanup_jobs` (including namespace, object key,
attempt count, and last error), then requeue at most a selected batch with
`python manage.py run_moment_media_worker --retry-failed-cleanup --limit 100`.
Requeued jobs have their attempt counter and prior error reset and become
immediately eligible for the normal cleanup worker. The retry command does not
delete objects itself and does not expose a public user-facing retry endpoint.
Regression tests cover attempt exhaustion, stale processing-lease recovery,
and bounded operator requeue behavior.


Worker completion is fenced by the exact lease timestamp acquired at claim
time. If a slow worker's lease is reclaimed by another worker, the stale
worker cannot overwrite the newer worker's processing state or retry result.
Storage operations remain at-least-once across lease expiry, so storage
deletion must be idempotent for a missing object. The cleanup regression suite
covers a stale worker attempting to finalize after its lease has been replaced.


Queue inspection is available without running or mutating jobs:
`python manage.py run_moment_media_worker --status`. It reports thumbnail
and cleanup counts by state, immediately eligible work, and processing leases
older than the 15-minute recovery threshold. The output contains queue
aggregates only; object keys and user content are not printed.


Moment media worker concurrency: the cleanup worker claims one job under a
short database transaction and performs storage deletion after releasing the
row lock. A fresh processing lease prevents another worker from claiming the
same job; stale leases can be reclaimed after 15 minutes. Completion is fenced
by the exact lease timestamp, so an older worker cannot overwrite a newer
claim. A transaction-level regression test runs two worker threads with
separate database connections and verifies that the second worker skips a job
while the first holds an active lease. PostgreSQL CI is required to validate
the production row-lock behavior.


Moment deletion versus thumbnail generation: thumbnail processing and Moment
deletion serialize on the same Moment database row. If thumbnail generation
holds the lock first, deletion waits and then queues cleanup for both the
original object and the newly committed thumbnail. If deletion wins first, the
processor observes the soft-deleted Moment and does not create a thumbnail.
A transaction-level regression test exercises the first ordering with separate
database connections and verifies that both storage objects enter the cleanup
outbox. PostgreSQL CI is required to validate this row-lock guarantee.


Cleanup acknowledgement recovery: object deletion is at-least-once. A worker
can successfully delete an object and lose its database completion update; the
expired lease is then reclaimed and deletion is attempted again. The Firebase
storage adapter treats the provider's object-not-found response as successful
deletion, while other provider failures remain errors and enter the retry
backoff. This makes a retry safe after the object was already removed without
masking transient storage failures. Regression tests cover missing-object
deletion, normal deletion, provider errors, and a lost worker completion
acknowledgement followed by lease recovery.



Thumbnail upload acknowledgement recovery: thumbnail objects use a deterministic
per-Moment key in the `dating/moment-thumbnails` namespace. If the storage upload
succeeds but the database transaction fails before `thumbnail_key` is committed,
the next processing attempt writes the same object key rather than creating an
orphaned second object. This relies on the storage provider's upload operation
replacing the object at that key. A regression test simulates a database failure
after upload, retries processing, and verifies both attempts target the same
namespace/key with identical thumbnail bytes. This does not make the storage
write and database transaction atomic; it makes the external write repeatable.



Media worker lifecycle guard: a Moment can be deleted after a thumbnail job is claimed
but before processing finishes. The deletion flow soft-deletes both the Moment and its
media job. The worker completion/failure update is fenced by the job lease and excludes
soft-deleted jobs, so a late worker cannot restore a deleted job to completed or queued.
A regression test simulates deletion during processing and verifies the job remains
soft-deleted rather than being resurrected.


Thumbnail processing recovery: transient processing failures return the job to
the queued state with exponential backoff (starting at 30 seconds and capped at
one hour). After five attempts the job is marked failed and is no longer
automatically claimed. Operators can inspect the failure and requeue a bounded
batch with
`python manage.py run_moment_media_worker --retry-failed-thumbnails --limit 100`.
The command resets attempts, error, lease, and completion metadata, then makes
the job immediately eligible for the normal thumbnail worker. It excludes
soft-deleted jobs and jobs whose Moment has been soft-deleted. This is an
operator-only recovery path; it does not expose a public retry endpoint.
Regression tests cover transient backoff, attempt exhaustion, bounded recovery,
and exclusion of deleted content.


If media upload to object storage succeeds but Moment creation or its
moderation/media-job transaction fails, the API now persists a cleanup-outbox
entry for the uploaded object. The generated Moment UUID is retained as the
cleanup source identifier even though the Moment row rolled back. The normal
cleanup worker can then delete the orphaned object with the same retry,
lease-fencing, and operator-recovery behavior as ordinary Moment deletion. A
synchronous storage delete is only a fallback if persisting the cleanup intent
also fails.


Moment composer submission state: while a create request is in flight, the mobile composer locks its caption, media selection, URL, visibility, and collapse controls. This prevents edits made during an upload from being cleared by the earlier request's success handler. The submit control exposes its busy state to assistive technology. If a request fails, the draft remains available for correction or retry. Backend regression coverage also verifies the synchronous object-delete fallback when the cleanup outbox itself is unavailable.


Discovery swipe submission safety: button and pan-gesture swipes share a synchronous in-flight guard, so a second gesture cannot submit a duplicate action while the first card animation or API request is running. If an animation is interrupted before its request starts, the guard and card position are reset. Backend discovery regression tests cover exclusion of previously swiped, blocked, and disabled profiles, plus mutual age-preference eligibility (both participants' configured ranges must accept each other).


## Profile and Discovery preference validation

Profile updates enforce mutual age preferences and accept maximum distance only as a whole number from 1 to 500 km. The Discovery query uses the same bounds. When precise coordinates are unavailable, a candidate passes the radius fallback only when both profiles have the same non-empty city; missing or different cities do not silently bypass the configured radius. If the signed-in profile has no city or coordinates, the radius cannot be evaluated and the existing unlocated-candidate behavior remains unchanged.

After a profile preference save succeeds, the mobile client invalidates cached Discovery pages so recommendations use server-confirmed age, visibility, and distance preferences. The profile form and Discovery distance filter validate whole-number ranges before sending requests.


## Account security screen

The mobile Profile screen now links to an account-security view backed by
`GET /api/v1/dating/account/security/`. It displays the signed-in account's
status, the available account-risk level, and the ten most recent security
events. The view does not expose internal risk scores, reviewer signals,
security-event metadata, or other users' records. Risk level is informational
in this screen; it is not an enforcement decision or a guarantee that an
account is free from abuse.


## Moment moderation appeals (member flow)

A member can submit one appeal for each of their own rejected Moments directly
from the rejected Moment card. The mobile form requires a non-empty explanation
of at least 10 characters and caps it at 2,000 characters. The backend remains
authoritative: it accepts appeals only for the authenticated author's rejected,
non-deleted Moment and enforces one appeal per Moment. Members can open the
appeal history to see their submission status and the moderator's response;
private moderation metadata and other members' appeals are not exposed.


## Notifications

The in-app notification list supports individual read state as well as a
separate mark-all-read action. Opening one notification marks only that
notification as read; the server scopes the mutation to the authenticated
recipient and returns not-found for another user's notification. Notification
routing is type-aware: messages open their conversation, matches open Matches,
social activity opens Moments, Date Plan activity opens Date Planner, and
safety notices open Account Security. Unknown or incomplete payloads remain
in the inbox without guessing a destination.


## Member account safety

Account Security links to the member's own report history and blocked-account
list. The report-history endpoint is scoped to the authenticated reporter and
returns only report category, public workflow status, and timestamps; it never
returns submitted private details, moderator resolution notes, assignee data,
or another member's report. The blocked-account screen uses the existing
authenticated block-list and unblock endpoints, and refreshes Discovery and
Matches after an unblock.


## Profile media consistency

Profile media writes are serialized by the profile row lock. The API assigns
contiguous sort positions on upload rather than trusting client-provided order,
keeps one primary photo whenever the gallery is non-empty, promotes a remaining
photo when the current primary is unset or deleted, and compacts sort positions
after deletion. The profile-level photo URL is reconciled to the selected
primary item. Regression tests cover initial primary selection, primary
replacement, and order compaction.



## Member-facing Trust & Safety history

Reports submitted from a member profile, a conversation, or a Moment are
recorded in the same reporter-owned safety history. The mobile Account Security
area links to the private report-history screen and the blocked-account list.
The report-history API returns only the signed-in member's own report ID,
reason, public status, submission time, and review timestamp; it does not expose
submitted details, moderator resolution notes, assignee information, or reports
submitted by other members. Blocking and unblocking remain scoped to the
signed-in member, and the mobile client refreshes Discovery and Matches after
an unblock so newly eligible profiles can be fetched from the server.


## Block lifecycle and relationship isolation

Blocking is bilateral for discovery and interaction checks: either member's
block hides the other profile from Discovery and rejects new swipes. Existing
matches and conversations are deactivated when the block is created, and active
presence is cleared. Removing a block does not restore an old match or reopen
its conversation; members must establish a new eligible relationship through
the normal Discovery flow. Backend regression coverage exercises both block
directions and verifies that stale conversations cannot be reopened or used to
send messages after the block is removed.


## Conversation cycle isolation

A match record may be reactivated after the members independently establish a
new mutual-like cycle. Each cycle receives a new conversation ID. Previous
conversations and messages are retained for audit/data-retention purposes but
remain inactive and are not returned by active conversation detail or history
endpoints. The mobile Matches and Chats screens resolve the current conversation
through the API instead of reusing a potentially stale cached conversation ID.
Block and unmatch actions write a safety-audit event with the acting account,
relationship identifiers, and state transition metadata; the event does not
copy message content or report details. PostgreSQL CI must validate the
migration and transaction/locking behavior before release.


### Rematch conversation-cycle integration

- The rematch schema migration is named `0026_conversation_cycles` so it does not collide with `0025_dating_message_idempotency` from the message-delivery branch.
- Both migrations intentionally depend on `0024_dating_moment_media_cleanup`: they modify independent models/fields and can be applied as sibling migrations.
- `DatingConversation.match` is a foreign key, allowing one match record to retain multiple historical conversation cycles. Only one cycle is active at a time; a rematch creates a fresh conversation ID and does not reactivate prior message history.
- Before release, run the complete Django migration graph and PostgreSQL CI with the message-idempotency and rematch changes present together. This repository connector update does not itself execute those tests.

- The database enforces at most one active conversation per match with a conditional unique constraint. The service also serializes conversation creation by locking the match row; the database constraint is the final integrity guard against duplicate active cycles.


## Rematch and idempotent message integration

Conversation identity is scoped to a relationship cycle, while a client retry key is scoped to a conversation and sender. A rematch creates a new conversation ID; a retry key used in the previous cycle therefore cannot resolve to or overwrite a message in the new cycle.

The message API accepts an optional UUID `client_message_id`. Repeating the same key and body in the same conversation returns the existing message and does not dispatch a duplicate notification. Reusing the key with different content is rejected. Legacy clients may omit the key.

The schema retains the nullable message key and its conditional uniqueness constraint while changing the conversation-to-match relation from one-to-one to a foreign key. The conversation-cycle migration remains `0026_conversation_cycles`, alongside `0025_dating_message_idempotency`; both are based on the shared `0024_dating_moment_media_cleanup` state. Validate the full migration graph and PostgreSQL row-lock behavior before release.

Regression tests cover duplicate retries, mismatched retry content, legacy clients, one-active-conversation enforcement, fresh conversation IDs after rematch, and retry-key isolation between conversation cycles.

The rematch/idempotency integration retains the existing inbox and history regression suite: active-only inbox results, counterpart account identity, blocked-relationship exclusion, unread-count clearing after read receipts, and stable cursor pagination when messages share a timestamp. These checks are kept alongside the new cycle-isolation and retry-key tests so the integration does not reduce coverage from earlier chat stages.


### Integrated Rematch-safe realtime messaging

- Rematch creates a new active conversation cycle; old conversations and their message histories remain isolated and inactive.
- Mobile drafts and pending sends are stored per conversation ID. A pending payload from an old cycle is never redirected to a new conversation.
- Client message IDs are stable across retries and are deduplicated by the backend per conversation and sender.
- Native mobile chat uses authenticated WebSocket events for new messages, receipts, typing, and presence. REST remains authoritative; polling is retained as fallback.
- Firebase sessions are revalidated during long-lived sockets. Block/unmatch revokes socket access, while the UI stops reconnecting after access or identity revocation.
- Production realtime is feature-gated and requires ASGI + shared Redis. Presence cleanup requires a scheduled management command; it is not automatically scheduled.


### Realtime regression coverage

Backend regression tests now cover multi-runtime presence, stale heartbeat expiry, transaction-committed message/read-receipt fan-out, safety-triggered socket revocation, and authorization checks before event delivery. Realtime remains best-effort; HTTP APIs and polling are retained as the durable fallback.


## Moments feed cursor pagination

The authenticated feed combines approved public Moments with the current user's own
Moments (including private and moderation-pending/rejected items). Public visibility
continues to enforce active-account, discovery-enabled, and block exclusions. Feed
pages use a signed 30-day cursor over descending (created_at, id) ordering; the UUID
is the deterministic tie-breaker when multiple Moments share a timestamp. The API
returns limit+1 rows to determine whether another page exists and rejects malformed
or expired cursors with HTTP 400. Regression tests cover equal-timestamp page
boundaries, duplicate-free traversal, cursor tampering, and private owner visibility.
The mobile screen uses TanStack infinite queries with 20 items per page, a retryable
load-more control, and cache-wide optimistic like/unlike reconciliation.


## Central Nexora identity security

The Day-Date Account Security screen also consumes the shared Nexora Identity device and login-history APIs. The mobile API client sends a stable opaque device identifier only in the explicit authenticated device-registration request; native clients persist it in SecureStore, while web uses a runtime-scoped identifier. The raw identifier is not exposed by the API and the identity service stores only a salted HMAC fingerprint. Members can explicitly register the current device and review registered devices and recent verified sign-in/device events. Session revocation is not exposed in the mobile UI yet because the product still needs a complete Firebase reauthentication/sign-in recovery flow; the underlying Firebase revocation endpoint is account-wide and affects every device, not one isolated device. Login history does not use IP geolocation or infer physical location.


## Profile & Discovery eligibility

Discovery now applies a server-side minimum profile gate before returning candidates.
Both the browsing account and each candidate must have an adult birth date (18+),
a non-empty display name and bio, a supported relationship intent, and at least
one active profile image (managed media or the legacy photo URL). Missing birth
dates and underage profiles are excluded even if older records bypassed the
current profile serializer. Optional education, occupation, interests and exact
coordinates are not required for eligibility.

Search distance continues to use coordinates only when both profiles already
have them. Coordinates are not exposed in the profile serializer or collected by
this flow. If either coordinate pair is unavailable, the API permits only a
same-city fallback when both city values are present; it never treats missing
location as unlimited distance. City is coarse location metadata, not a precise
location signal.

The mobile profile editor already synchronizes relationship intent, age range,
interests, education, occupation, city, discovery visibility and maximum
distance with the profile API. The Discovery filter maps its distance control
to the backend's `max_distance_km` contract; saved profile preferences remain
the default when no one-off distance filter is supplied. Profile media supports
up to six images, upload or URL registration, primary-photo selection, ordering
and removal. Uploaded bytes are checked against the declared image format and
a 40-megapixel dimension ceiling before storage. Birth date is owned by Nexora
Identity: onboarding writes the canonical value, while an existing value is
read-only in the profile editor and can only be corrected through the Identity
review request flow. The backend remains authoritative for adult-age and
discovery eligibility checks.

Remaining release hardening: connect a first-party recent Firebase
reauthentication action to the shared Nexora Core session flow, add mobile
end-to-end coverage for correction submission/status, and test profile
save/media mutations followed by Discovery visibility changes. Do not enable
Discovery in production until required onboarding fields are populated and
current-head CI is green.


### Discovery opt-in enforcement

The API also validates the opt-in itself: a client cannot set
`discovery_enabled=true` unless the profile already has an adult birth date,
display name, bio, supported relationship intent, and an active profile photo.
The rule is enforced by the profile serializer, not only by the mobile switch.
The feed, profile-detail endpoint, and swipe endpoint independently apply the
same eligibility policy to prevent direct API bypasses.

Regression coverage now includes feed-level filtering, invalid distance
parameters, direct detail/swipe access, and attempts to enable Discovery through
the profile API while the profile is incomplete.


### Profile-to-Discovery cache consistency

Saving profile preferences now resets the Discovery card index and invalidates
the Discovery feed and profile-media query caches. Uploading, adding by URL,
reordering, changing the primary photo, or removing profile media triggers the
same refresh path and also refreshes profile completion data. This prevents
stale cards, media ordering, or eligibility state from surviving a profile edit.

Additional backend regression cases cover reciprocal age preferences (both
people's age ranges must accept the other person) and coordinate-based radius
filtering when both profiles already have coordinates. The implementation
continues to avoid requesting device location; coordinates are optional profile
data and city fallback remains coarse-grained.


### Primary photo consistency across Discovery, Matches and Chats

The profile serializer now resolves photo_url from the active primary gallery
item before falling back to the legacy profile URL. For managed object-storage
media, it uses the same short-lived access-reference mechanism as the profile
media endpoint. Discovery continues to load the full ordered gallery from the
media endpoint, while Matches, Chats and conversation details can use the
resolved primary avatar from the shared profile payload.

Profile and media mutations invalidate the Matches and conversation-inbox
queries as well as Profile and Discovery, so a primary-photo change is reflected
across the app without waiting for a later periodic refresh.

### Birth-date integrity and Identity dependency

Day-Date accepts the initial birth date during profile onboarding. An already
populated date is read-only in the dating profile API; account owners submit
corrections through the Nexora Identity birth-date endpoint and the profile
screen. Recent Firebase reauthentication is required before a correction request
is accepted.

The canonical birth date is owned by Nexora Identity. Existing dating profile
dates are imported during migration and retained as a compatibility mirror.
Correction requests are reviewed by an authorized Control Plane security
administrator; the reviewer cannot approve their own request. A manual review is
not proof-based identity verification: approved values are marked
`reviewed_correction`, and `birth_date_verified_at` remains unset until a
future trusted verification process exists.

The owner status endpoint returns the latest request outcome. Day-Date polls
while a request is pending and refreshes profile, Discovery, Matches, and inbox
caches when the canonical date changes. If an approved correction makes the
account younger than 18, Discovery visibility is disabled, all active matches
and conversations involving that account are deactivated, conversation presence
is cleared, pending date plans and reminders are cancelled, and connected realtime sockets receive an access-revocation event.
The dating REST permission and WebSocket access checks also enforce the adult
age gate; the Identity status and correction endpoints remain available so the
account owner can review or correct their canonical date; the owner can still read
their own profile for this recovery flow, while other Day-Date REST actions are denied. Exact birth dates
remain private to the authenticated account owner.

Evidence upload, document retention policy, and specialist verification
integration remain future work.
 
### Nexora Identity birth-date ownership

The initial birth date is written once to the canonical NexoraUser identity
during Day-Date onboarding. The migration imports existing dating profile dates
into the identity record while preserving DatingProfile.birth_date as a
compatibility mirror for current discovery and age-filter logic.

The mobile profile screen exposes an initial date field only when the identity
has no birth date. It stores the accurate date even when the account is under 18;
in that case Discovery is forced off and dating actions are denied. The owner can
still read their own profile and access Nexora Identity correction status. After
saving, the date is read-only in Day-Date. A user can
submit a correction request from the same section; recent Firebase
reauthentication is required and the request does not change the date until
reviewed by a Control Plane security administrator. Pending requests are shown
to the user.

The internal review queue is protected by the Control Plane security.manage
permission. A reviewer cannot approve their own request. Approval updates the
canonical identity date and the Day-Date mirror atomically and records the
reviewer and review note. The value is marked `reviewed_correction`, not
independently verified; `birth_date_verified_at` remains empty until a trusted
verification provider or evidence workflow exists. If the approved date makes
the account under 18, Discovery is disabled and the dating suspension workflow
revokes active dating relationships. Legacy-imported and self-declared dates
also remain unverified. The API exposes the full date only
to the authenticated account owner and does not add it to general identity
session payloads.

This is a manual internal review workflow, not automated government-ID or
document verification. Evidence upload, document retention policy, and
specialist verification integration remain separate future work.


Exact birth dates are now redacted from public profile, Discovery, Matches,
Chats, and conversation counterpart serializers. The full value is returned
only by the authenticated user's own profile endpoint and the dedicated
Identity birth-date endpoint. Other users receive the calculated age only.

The mobile client currently submits the request with its existing Nexora session;
it does not yet provide an in-place Firebase reauthentication screen. The API
enforces the 10-minute `auth_time` requirement and returns a clear authorization
error for stale sessions. The profile screen also withholds onboarding/correction
inputs and disables profile saving until the Identity status request succeeds,
so a temporary Identity API failure cannot be mistaken for an account with no
birth date. A dedicated reauthentication action must be supplied by the shared
Nexora Core account/session flow before release.
