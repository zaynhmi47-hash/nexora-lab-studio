# API v1 route registry

The API version root is intentionally small. Domain route modules own their URL
prefixes and are included from `urls.py`.

- `urls_platform.py`: health, identity, and application state.
- `urls_health.py`: health profiles and medical records.
- `urls_learning.py`: learning and gamification.
- `urls_islamic.py`: Quran and related Islamic product domains.
- `urls_platform_domains.py`: Nexverse, profile, knowledge, places, organizations, and catalog.
- `urls_social.py`: dating and social-professional features.
- `urls_finance.py`: organization-scoped finance reporting and planning endpoints.

When adding a domain endpoint, add it to the domain-owned URL module. Do not
import individual domain views into the central version registry.

Existing public URL paths are preserved during this refactor.
