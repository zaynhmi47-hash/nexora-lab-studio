import type { FilmAssetRecord, FilmProjectManifest } from "./types.ts";

/** Platform adapter: local filesystem, browser storage, or native document provider. */
export interface FilmProjectRepository {
  get(projectId: string): Promise<FilmProjectManifest | null>;
  save(manifest: FilmProjectManifest): Promise<void>;
  list(): Promise<FilmProjectManifest["project"][]>;
  delete(projectId: string): Promise<void>;
}

/** Binary data is stored separately from project metadata. */
export interface FilmAssetStorage {
  put(input: {
    projectId: string;
    assetId: string;
    fileName: string;
    data: Blob | ArrayBuffer;
  }): Promise<{ sourceRef: string; checksumSha256?: string }>;
  get(sourceRef: string): Promise<Blob | ArrayBuffer | null>;
  remove(sourceRef: string): Promise<void>;
}

/** A rendering/preview engine implements this port without changing film-core. */
export interface FilmSceneEngineAdapter {
  readonly engineId: string;
  readonly supportedFormats: readonly string[];
  inspectAsset?(asset: FilmAssetRecord): Promise<FilmAssetRecord>;
  openProject?(manifest: FilmProjectManifest): Promise<void>;
  dispose?(): Promise<void> | void;
}

export interface FilmEntitlementPort {
  hasFeature(accountId: string, feature: string): Promise<boolean>;
}