# Nexora Film Studio — Agent Contract

## Mission
Nexora Film Studio is a multiplatform creative application for building reusable 3D characters, outfits, environments, scenes, and cinematic projects. It is separate from `apps/nexora-studio`, which remains the agency/service-delivery product.

## Product direction
- Platforms: Android, iOS, Web, and Desktop.
- Initial product: local-first project management, 3D asset import/library, metadata, and lightweight preview.
- Long-term: character performance, outfit simulation, animation, scene direction, motion capture, AI assistance, and cinematic rendering.
- Production engines such as Unreal Engine are adapters, not dependencies of the shared domain model.

## Architecture rules
- Keep project and asset contracts platform- and engine-neutral.
- Keep large binary assets out of Firestore and Git. Store files through local or object-storage adapters; synchronize metadata separately.
- Preserve original imported assets. Derivatives and optimized previews are separate artifacts.
- Use versioned project manifests and explicit migrations.
- Never assume an imported model is rigged, animation-ready, or safe to render. Record capability metadata and validation results.
- Cloud upload, AI processing, and paid rendering require explicit user action and clear cost/retention information.
- Keep monetization entitlement checks separate from project/asset domain logic.
- Reuse Nexora Core identity and billing capabilities when available; do not duplicate account truth.

## Import policy
Initial interchange target: GLB/glTF. Additional formats such as FBX, USD, and native BLEND files require an explicit conversion/import adapter. A file extension alone does not prove that a file is valid.

## Security and privacy
- Treat user assets as private intellectual property by default.
- Do not upload assets silently.
- Validate size, extension, MIME hints, and parser results.
- Do not execute scripts or embedded executable content from imported files.
- Keep file names and user-provided metadata out of unsafe HTML contexts.
- Scope cloud assets to their owning account/workspace/project.

## Definition of done
Every feature must define supported platforms, offline behavior, file limits, error states, migration behavior, permissions, privacy implications, and tests.