# Nexora Film Studio

Nexora Film Studio is the multiplatform 3D character and cinematic production product. It is intentionally separate from the existing Nexora Studio agency workspace.

## Platform plan
- Android and iOS: Expo / React Native for project and asset management, lightweight 3D preview, and remote controls.
- Web: React-based workspace for project management, asset inspection, and browser preview.
- Desktop: desktop shell around the web workspace, with local file access and later production-engine integration.
- Shared domain: `@nexora/film-core`.

## First implementation milestone
1. Versioned project and asset contracts.
2. Engine-neutral ports for project storage, asset storage, and 3D runtime adapters.
3. Import validation and metadata extraction boundary.
4. Local-first storage, with optional cloud synchronization later.

## Important boundary
This foundation does not claim to parse or render every 3D format. GLB/glTF is the first interchange target. FBX/USD/BLEND support will be added through dedicated adapters or conversion workflows.

## Development
See `../../docs/architecture/nexora-film-studio-foundation.md` and the package README for the current contracts.