import AsyncStorage from "@react-native-async-storage/async-storage";

const STORAGE_SCHEMA_VERSION = 1;
const KEY_PREFIX = "@nexora/cpns-battle/session";
const writeQueues = new Map<string, Promise<void>>();

type SessionEnvelope<T> = {
  schemaVersion: number;
  gameId: string;
  updatedAt: number;
  state: T;
};

const storageKey = (gameId: string) => `${KEY_PREFIX}/${gameId}`;

export async function loadGameSession<T>(
  gameId: string,
  isValid: (value: unknown) => value is T,
): Promise<{ state: T; updatedAt: number } | null> {
  try {
    const raw = await AsyncStorage.getItem(storageKey(gameId));
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return null;
    const envelope = parsed as Partial<SessionEnvelope<unknown>>;
    if (
      envelope.schemaVersion !== STORAGE_SCHEMA_VERSION ||
      envelope.gameId !== gameId ||
      typeof envelope.updatedAt !== "number" ||
      !isValid(envelope.state)
    ) return null;
    return { state: envelope.state, updatedAt: envelope.updatedAt };
  } catch {
    // A corrupt or inaccessible local save must never prevent a new match.
    return null;
  }
}

export function saveGameSession<T>(gameId: string, state: T): Promise<void> {
  const key = storageKey(gameId);
  const previous = writeQueues.get(key) ?? Promise.resolve();
  const next = previous
    .catch(() => undefined)
    .then(async () => {
      const envelope: SessionEnvelope<T> = {
        schemaVersion: STORAGE_SCHEMA_VERSION,
        gameId,
        updatedAt: Date.now(),
        state,
      };
      await AsyncStorage.setItem(key, JSON.stringify(envelope));
    });
  writeQueues.set(key, next);
  void next.finally(() => {
    if (writeQueues.get(key) === next) writeQueues.delete(key);
  }).catch(() => undefined);
  return next;
}

export async function clearGameSession(gameId: string): Promise<void> {
  const key = storageKey(gameId);
  const pending = writeQueues.get(key);
  if (pending) await pending.catch(() => undefined);
  await AsyncStorage.removeItem(key);
}
