# @nexora/film-core

Engine- and platform-neutral domain contracts for Nexora Film Studio.

## Initial scope
- Versioned project manifest.
- Asset records and capability metadata.
- Import preflight validation.
- Project serialization and validation.
- Ports for project repositories, binary asset storage, scene engines, and feature entitlements.

## Import support
The initial default policy accepts GLB/glTF and common image/audio formats up to 250 MiB per file. FBX, USD/USDZ, and native Blender files are recognized as formats but require a conversion adapter and are not accepted by the default importer yet.

Preflight validation checks name, size, extension, configured allow-list, and MIME hints. A later parser adapter must inspect actual file contents before the asset can be marked ready.

## Storage rule
The project manifest stores metadata and opaque storage references only. Large binary data is stored through `FilmAssetStorage`; it must not be placed in Firestore documents.