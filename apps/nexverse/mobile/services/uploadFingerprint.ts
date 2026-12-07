import { sha256 } from '@noble/hashes/sha256';

export const FINGERPRINT_READ_CHUNK_BYTES = 1024 * 1024;

export type RandomAccessByteReader = (offset: number, length: number) => Promise<Uint8Array>;

/** Compute full-file SHA-256 incrementally with memory bounded to one read chunk. */
export async function calculateSha256(
  sizeBytes: number,
  readBytes: RandomAccessByteReader,
): Promise<string> {
  if (!Number.isSafeInteger(sizeBytes) || sizeBytes < 0) {
    throw new Error('Ukuran berkas tidak valid untuk fingerprint.');
  }

  const hash = sha256.create();
  let offset = 0;
  while (offset < sizeBytes) {
    const length = Math.min(FINGERPRINT_READ_CHUNK_BYTES, sizeBytes - offset);
    const chunk = await readBytes(offset, length);
    if (chunk.byteLength !== length) {
      throw new Error('Berkas berubah atau terpotong saat menghitung fingerprint.');
    }
    hash.update(chunk);
    offset += chunk.byteLength;
  }

  return Array.from(hash.digest(), byte => byte.toString(16).padStart(2, '0')).join('');
}
