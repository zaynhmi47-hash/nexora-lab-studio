# Nexora Film Studio — Foundation Architecture

## Product boundary
Nexora Film Studio is the 3D character and cinematic production product. It is separate from `apps/nexora-studio`, the existing agency/service-delivery workspace.

## Multiplatform strategy
- Android/iOS: Expo + React Native. Project management, asset library, lightweight preview, and later remote character controls.
- Web: React workspace for asset/project management and browser-based preview.
- Desktop: desktop shell for local file access and advanced production workflows.
- Shared domain: `@nexora/film-core`.
- Initial 3D preview runtime: Three.js / React Three Fiber behind an engine adapter.
- Advanced production runtime: Unreal Engine integration behind a separate adapter.
- Asset authoring: Blender; GLB/glTF is the first exchange format.

The platforms share domain contracts and project files, not necessarily identical rendering capabilities.

## Domain model
A project manifest is versioned and stores project metadata plus asset records. Asset records refer to binary data using opaque `sourceRef` values. Binary assets are not embedded in manifests or Firestore documents.

An asset records its kind, interchange format, size, import status, optional checksum, and verified capabilities such as skeleton presence or animation clip count. Capabilities are unknown until a parser/inspector verifies them.

## Import pipeline
1. User explicitly selects a file.
2. Platform adapter obtains file name, MIME hint, size, and binary handle.
3. `validateAssetCandidate` performs preflight validation.
4. A format-specific parser validates actual file contents and extracts metadata.
5. Binary source is stored unchanged through `FilmAssetStorage`.
6. Optional previews/optimized derivatives are stored separately.
7. Manifest metadata is saved through `FilmProjectRepository`.

The current core implements steps 2–3 contracts and project serialization. It does not yet parse GLB internals, generate previews, or upload files.

## Format policy
Default initial import accepts GLB/glTF and common image/audio formats up to 250 MiB per file. FBX, USD/USDZ, and BLEND are recognized but require conversion adapters before acceptance. File extension and MIME hints are not proof of file validity.

## Storage strategy
- Local-first for project work and large files.
- Cloud metadata synchronization is optional.
- Large binary assets use object storage or local filesystem adapters, never Firestore documents.
- No silent uploads. Cloud upload and paid compute require explicit user action.
- Originals are immutable; previews and optimized derivatives are separate assets.

## Monetization boundaries
Subscription/feature entitlements are represented by a port. The domain core does not know about Google Play Billing, Apple StoreKit, or web payment providers. Platform billing adapters resolve entitlements and expose them to the app. Ads must not interrupt editing or appear in production previews.

## Next implementation stages
1. Add platform adapters and app shells (mobile, web, desktop).
2. Implement GLB/glTF parser inspection and preview generation.
3. Implement local project and binary asset repositories per platform.
4. Add character/outfit/animation registries and capability-aware compatibility checks.
5. Add account sync and billing adapters only after local-first flows are stable.
6. Add Unreal bridge and cinematic timeline after the basic asset workflow is tested.