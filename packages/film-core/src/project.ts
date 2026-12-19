import { FILM_PROJECT_SCHEMA_VERSION, type FilmProjectManifest } from "./types.js";

export function createEmptyFilmProject(
  input: { id: string; name: string; ownerId?: string; now?: Date },
): FilmProjectManifest {
  const timestamp = (input.now ?? new Date()).toISOString();
  return {
    schemaVersion: FILM_PROJECT_SCHEMA_VERSION,
    project: {
      id: input.id,
      name: input.name.trim(),
      ...(input.ownerId ? { ownerId: input.ownerId } : {}),
      createdAt: timestamp,
      updatedAt: timestamp,
    },
    assets: [],
  };
}

export function validateFilmProjectManifest(
  value: unknown,
): value is FilmProjectManifest {
  if (!value || typeof value !== "object") return false;
  const manifest = value as Partial<FilmProjectManifest>;
  if (manifest.schemaVersion !== FILM_PROJECT_SCHEMA_VERSION) return false;
  if (!manifest.project || typeof manifest.project !== "object") return false;
  if (!Array.isArray(manifest.assets)) return false;

  const project = manifest.project;
  if (
    typeof project.id !== "string" ||
    !project.id.trim() ||
    typeof project.name !== "string" ||
    !project.name.trim() ||
    typeof project.createdAt !== "string" ||
    typeof project.updatedAt !== "string"
  ) return false;

  const ids = new Set<string>();
  for (const asset of manifest.assets) {
    if (!asset || typeof asset !== "object") return false;
    if (
      typeof asset.id !== "string" ||
      !asset.id.trim() ||
      ids.has(asset.id) ||
      asset.projectId !== project.id ||
      typeof asset.name !== "string" ||
      typeof asset.byteSize !== "number" ||
      !Number.isFinite(asset.byteSize) ||
      asset.byteSize <= 0 ||
      typeof asset.sourceRef !== "string" ||
      !asset.sourceRef.trim()
    ) return false;
    ids.add(asset.id);
  }
  return true;
}

export function serializeFilmProject(manifest: FilmProjectManifest): string {
  if (!validateFilmProjectManifest(manifest)) {
    throw new Error("Invalid Nexora Film Studio project manifest.");
  }
  return JSON.stringify(manifest, null, 2);
}

export function parseFilmProject(serialized: string): FilmProjectManifest {
  let value: unknown;
  try {
    value = JSON.parse(serialized);
  } catch {
    throw new Error("Project file is not valid JSON.");
  }
  if (!validateFilmProjectManifest(value)) {
    throw new Error("Unsupported or invalid project manifest.");
  }
  return value;
}