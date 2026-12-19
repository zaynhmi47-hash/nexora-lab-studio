import test from "node:test";
import assert from "node:assert/strict";
import {
  createEmptyFilmProject,
  parseFilmProject,
  serializeFilmProject,
  validateAssetCandidate,
  validateFilmProjectManifest,
} from "../src/index.ts";

test("creates and round-trips an empty project manifest", () => {
  const manifest = createEmptyFilmProject({
    id: "project-001",
    name: "First Film",
    now: new Date("2026-12-19T00:00:00.000Z"),
  });
  assert.equal(manifest.schemaVersion, 1);
  assert.equal(manifest.project.name, "First Film");
  assert.deepEqual(parseFilmProject(serializeFilmProject(manifest)), manifest);
});

test("rejects duplicate asset ids and assets from another project", () => {
  const manifest = createEmptyFilmProject({ id: "p1", name: "Test" });
  const asset = {
    id: "a1",
    projectId: "p1",
    name: "character.glb",
    kind: "character",
    format: "glb",
    byteSize: 100,
    importStatus: "queued",
    sourceRef: "local://p1/a1",
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  };
  manifest.assets = [asset, { ...asset }];
  assert.equal(validateFilmProjectManifest(manifest), false);
  manifest.assets = [{ ...asset, projectId: "other" }];
  assert.equal(validateFilmProjectManifest(manifest), false);
});

test("accepts an in-policy GLB and rejects unsupported FBX by default", () => {
  assert.equal(validateAssetCandidate({
    fileName: "hero.glb",
    byteSize: 1024,
    mimeType: "model/gltf-binary",
    kind: "character",
  }).accepted, true);

  const fbx = validateAssetCandidate({
    fileName: "hero.fbx",
    byteSize: 1024,
    kind: "character",
  });
  assert.equal(fbx.accepted, false);
  assert.ok(fbx.issues.some((issue) => issue.code === "UNSUPPORTED_FORMAT"));
});

test("rejects files larger than the default import limit", () => {
  const result = validateAssetCandidate({
    fileName: "city.glb",
    byteSize: 251 * 1024 * 1024,
    kind: "environment",
  });
  assert.equal(result.accepted, false);
  assert.ok(result.issues.some((issue) => issue.code === "FILE_TOO_LARGE"));
});