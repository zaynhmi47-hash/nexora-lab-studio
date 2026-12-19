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

export type GameSessionLoadResult<T> =
  | { status: "restored"; state: T; updatedAt: number }
  | { status: "missing" }
  | { status: "invalid" }
  | { status: "unavailable" };

const storageKey = (gameId: string) => `${KEY_PREFIX}/${gameId}`;

export async function loadGameSession<T>(
  gameId: string,
  isValid: (value: unknown) => value is T,
): Promise<GameSessionLoadResult<T>> {
  let raw: string | null;
  try {
    raw = await AsyncStorage.getItem(storageKey(gameId));
  } catch {
    return { status: "unavailable" };
  }
  if (raw === null) return { status: "missing" };

  try {
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return { status: "invalid" };
    }
    const envelope = parsed as Partial<SessionEnvelope<unknown>>;
    if (
      envelope.schemaVersion !== STORAGE_SCHEMA_VERSION ||
      envelope.gameId !== gameId ||
      typeof envelope.updatedAt !== "number" ||
      !Number.isFinite(envelope.updatedAt) ||
      envelope.updatedAt <= 0 ||
      !isValid(envelope.state)
    ) return { status: "invalid" };
    return { status: "restored", state: envelope.state, updatedAt: envelope.updatedAt };
  } catch {
    return { status: "invalid" };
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
