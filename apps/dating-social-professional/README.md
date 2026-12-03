# Dating Social Professional

Nexora's dating + professional-social product domain.

The product owns dating-specific profile, discovery, swipe, match, safety and future conversation workflows. Shared identity, authorization, notifications, audit, files and provider integrations remain owned by Nexora Core.

The product is implemented as a modular domain and is intended to remain service-ready without introducing a microservice prematurely.


## Date Planner device calendar

Accepted Date Plans can be synchronized to the device calendar. Concurrent sync
requests for the same plan are coalesced into one operation to avoid duplicate
events; different plans can synchronize independently. A settled operation
releases its per-plan lock so users can retry after a failure.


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
plans.


Calendar permission recovery: when device-calendar access is denied or revoked,
Date Planner keeps the stored event mapping and reports that calendar cleanup or
sync is incomplete. The affected alert offers a direct route to device settings;
users can grant access and retry without creating a replacement event blindly.
If settings cannot be opened by the operating system, the UI provides manual
instructions. SecureStore and unexpected Calendar API errors remain visible and
are not treated as proof that a saved event was deleted.
