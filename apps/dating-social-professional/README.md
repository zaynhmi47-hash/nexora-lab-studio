# Dating Social Professional

Nexora's dating + professional-social product domain.

The product owns dating-specific profile, discovery, swipe, match, safety and future conversation workflows. Shared identity, authorization, notifications, audit, files and provider integrations remain owned by Nexora Core.

The product is implemented as a modular domain and is intended to remain service-ready without introducing a microservice prematurely.


## Date Planner device calendar

Accepted Date Plans can be synchronized to the device calendar. Concurrent sync
requests for the same plan are coalesced into one operation to avoid duplicate
events; different plans can synchronize independently. A settled operation
releases its per-plan lock so users can retry after a failure.
