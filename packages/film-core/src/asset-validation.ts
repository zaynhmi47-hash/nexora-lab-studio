import type {
  AssetImportCandidate,
  AssetImportPolicy,
  AssetValidationIssue,
  AssetValidationResult,
  InterchangeFormat,
} from "./types.js";

const EXTENSION_FORMATS: Record<string, InterchangeFormat> = {
  glb: "glb",
  gltf: "gltf",
  fbx: "fbx",
  usd: "usd",
  usdz: "usdz",
  blend: "blend",
  png: "png",
  jpg: "jpg",
  jpeg: "jpeg",
  webp: "webp",
  wav: "wav",
  mp3: "mp3",
  ogg: "ogg",
};

const MIME_FORMATS: Record<string, InterchangeFormat[]> = {
  "model/gltf-binary": ["glb"],
  "model/gltf+json": ["gltf"],
  "image/png": ["png"],
  "image/jpeg": ["jpg", "jpeg"],
  "image/webp": ["webp"],
  "audio/wav": ["wav"],
  "audio/mpeg": ["mp3"],
  "audio/ogg": ["ogg"],
};

export const DEFAULT_ASSET_IMPORT_POLICY: AssetImportPolicy = {
  // Conservative initial cap for mobile/browser memory safety.
  maxBytes: 250 * 1024 * 1024,
  allowedFormats: ["glb", "gltf", "png", "jpg", "jpeg", "webp", "wav", "mp3", "ogg"],
};

export function inferInterchangeFormat(fileName: string): InterchangeFormat {
  const extension = fileName.trim().toLowerCase().split(".").pop();
  if (!extension || extension === fileName.trim().toLowerCase()) return "unknown";
  return EXTENSION_FORMATS[extension] ?? "unknown";
}

/**
 * Performs inexpensive preflight checks only. It does not parse model contents
 * and must not be treated as proof that a file is valid or safe to render.
 */
export function validateAssetCandidate(
  candidate: AssetImportCandidate,
  policy: AssetImportPolicy = DEFAULT_ASSET_IMPORT_POLICY,
): AssetValidationResult {
  const format = inferInterchangeFormat(candidate.fileName);
  const issues: AssetValidationIssue[] = [];

  if (!candidate.fileName.trim()) {
    issues.push({ code: "EMPTY_NAME", message: "Nama file tidak boleh kosong." });
  }
  if (!Number.isFinite(candidate.byteSize) || candidate.byteSize <= 0) {
    issues.push({ code: "INVALID_SIZE", message: "Ukuran file tidak valid." });
  } else if (candidate.byteSize > policy.maxBytes) {
    issues.push({ code: "FILE_TOO_LARGE", message: "Ukuran file melewati batas impor." });
  }
  if (format === "unknown") {
    issues.push({ code: "UNKNOWN_FORMAT", message: "Ekstensi file tidak dikenali." });
  } else if (!policy.allowedFormats.includes(format)) {
    issues.push({ code: "UNSUPPORTED_FORMAT", message: "Format belum didukung pada tahap ini." });
  }

  const normalizedMime = candidate.mimeType?.split(";")[0]?.trim().toLowerCase();
  const mimeFormats = normalizedMime ? MIME_FORMATS[normalizedMime] : undefined;
  if (mimeFormats && format !== "unknown" && !mimeFormats.includes(format)) {
    issues.push({ code: "MIME_MISMATCH", message: "Ekstensi dan petunjuk MIME file tidak cocok." });
  }

  return { accepted: issues.length === 0, format, issues };
}