import * as SecureStore from 'expo-secure-store';

const PREFIX = 'nexora.dating.message-outbox';
const CHUNK_SIZE = 400;
const MAX_CHUNKS = 10;

type StoredMessage = {
  clientMessageId: string | null;
  chunkCount: number;
  updatedAt: string;
};

export type RestoredMessageDraft = {
  body: string;
  clientMessageId: string | null;
  updatedAt: string;
};

function metadataKey(conversationId: string) {
  return `${PREFIX}.${conversationId}.meta`;
}

function chunkKey(conversationId: string, index: number) {
  return `${PREFIX}.${conversationId}.body.${index}`;
}

function parseMetadata(raw: string | null): StoredMessage | null {
  if (!raw) return null;
  try {
    const value = JSON.parse(raw) as Partial<StoredMessage>;
    if (
      !Number.isInteger(value.chunkCount) ||
      (value.chunkCount as number) < 0 ||
      (value.chunkCount as number) > MAX_CHUNKS ||
      (value.clientMessageId !== null && typeof value.clientMessageId !== 'string') ||
      typeof value.updatedAt !== 'string'
    ) return null;
    return value as StoredMessage;
  } catch {
    return null;
  }
}

export async function clearMessageDraft(conversationId: string): Promise<void> {
  await Promise.all(
    Array.from({ length: MAX_CHUNKS }, (_, index) =>
      SecureStore.deleteItemAsync(chunkKey(conversationId, index)),
    ),
  );
  await SecureStore.deleteItemAsync(metadataKey(conversationId));
}

export async function loadMessageDraft(conversationId: string): Promise<RestoredMessageDraft | null> {
  const raw = await SecureStore.getItemAsync(metadataKey(conversationId));
  if (!raw) return null;
  const metadata = parseMetadata(raw);
  if (!metadata) {
    await clearMessageDraft(conversationId);
    return null;
  }
  const chunks = await Promise.all(
    Array.from({ length: metadata.chunkCount }, (_, index) =>
      SecureStore.getItemAsync(chunkKey(conversationId, index)),
    ),
  );
  if (chunks.some((chunk) => chunk === null)) {
    await clearMessageDraft(conversationId);
    return null;
  }
  return {
    body: chunks.join(''),
    clientMessageId: metadata.clientMessageId,
    updatedAt: metadata.updatedAt,
  };
}

export async function saveMessageDraft(
  conversationId: string,
  body: string,
  clientMessageId: string | null,
): Promise<void> {
  if (body.length > 4000) throw new Error('Draft exceeds the supported message length.');
  const metadataStorageKey = metadataKey(conversationId);
  const previousRaw = await SecureStore.getItemAsync(metadataStorageKey);
  const previous = parseMetadata(previousRaw);
  if (previousRaw && !previous) await clearMessageDraft(conversationId);

  const characters = Array.from(body);
  const chunks = Array.from(
    { length: Math.ceil(characters.length / CHUNK_SIZE) },
    (_, index) => characters.slice(index * CHUNK_SIZE, (index + 1) * CHUNK_SIZE).join(''),
  );
  if (chunks.length > MAX_CHUNKS) throw new Error('Draft exceeds secure outbox capacity.');

  await Promise.all(
    chunks.map((chunk, index) =>
      SecureStore.setItemAsync(chunkKey(conversationId, index), chunk),
    ),
  );
  await SecureStore.setItemAsync(
    metadataStorageKey,
    JSON.stringify({
      clientMessageId,
      chunkCount: chunks.length,
      updatedAt: new Date().toISOString(),
    } satisfies StoredMessage),
  );

  if (previous) {
    await Promise.all(
      Array.from({ length: Math.max(0, previous.chunkCount - chunks.length) }, (_, offset) =>
        SecureStore.deleteItemAsync(chunkKey(conversationId, chunks.length + offset)),
      ),
    );
  }
}
