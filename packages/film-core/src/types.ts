export const FILM_PROJECT_SCHEMA_VERSION = 1 as const;

export type FilmPlatform = "android" | "ios" | "web" | "desktop";
export type AssetKind =
  | "character"
  | "environment"
  | "outfit"
  | "prop"
  | "animation"
  | "texture"
  | "audio"
  | "other";

export type InterchangeFormat =
  | "glb"
  | "gltf"
  | "fbx"
  | "usd"
  | "usdz"
  | "blend"
  | "png"
  | "jpg"
  | "jpeg"
  | "webp"
  | "wav"
  | "mp3"
  | "ogg"
  | "unknown";

export type AssetImportStatus =
  | "queued"
  | "validating"
  | "ready"
  | "needs_conversion"
  | "rejected"
  | "failed";

export interface FilmProjectSummary {
  id: string;
  name: string;
  description?: string;
  createdAt: string;
  updatedAt: string;
  ownerId?: string;
}

export interface AssetCapabilities {
  hasMesh?: boolean;
  hasSkeleton?: boolean;
  hasSkinning?: boolean;
  animationClipCount?: number;
  materialCount?: number;
  textureCount?: number;
  sceneNodeCount?: number;
  /** Set only after a parser/inspector has verified the property. */
  verifiedBy?: string;
}

export interface FilmAssetRecord {
  id: string;
  projectId: string;
  name: string;
  kind: AssetKind;
  format: InterchangeFormat;
  mimeType?: string;
  byteSize: number;
  importStatus: AssetImportStatus;
  /** Opaque storage key; never a public URL or local absolute path. */
  sourceRef: string;
  /** Optional references to generated previews/optimized derivatives. */
  previewRef?: string;
  checksumSha256?: string;
  capabilities?: AssetCapabilities;
  createdAt: string;
  updatedAt: string;
}

export interface FilmProjectManifest {
  schemaVersion: typeof FILM_PROJECT_SCHEMA_VERSION;
  project: FilmProjectSummary;
  assets: FilmAssetRecord[];
  /** Reserved for forward-compatible, namespaced feature data. */
  extensions?: Record<string, unknown>;
}

export interface AssetImportCandidate {
  fileName: string;
  byteSize: number;
  mimeType?: string;
  kind: AssetKind;
}

export interface AssetImportPolicy {
  maxBytes: number;
  allowedFormats: readonly InterchangeFormat[];
}

export type AssetValidationCode =
  | "EMPTY_NAME"
  | "INVALID_SIZE"
  | "FILE_TOO_LARGE"
  | "UNSUPPORTED_FORMAT"
  | "MIME_MISMATCH"
  | "UNKNOWN_FORMAT";

export interface AssetValidationIssue {
  code: AssetValidationCode;
  message: string;
}

export interface AssetValidationResult {
  accepted: boolean;
  format: InterchangeFormat;
  issues: AssetValidationIssue[];
}