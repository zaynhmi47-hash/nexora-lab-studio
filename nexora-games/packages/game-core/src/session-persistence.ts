export type SessionStorageDriver = {
  getItem(key: string): Promise<string | null>;
  setItem(key: string, value: string): Promise<void>;
  removeItem(key: string): Promise<void>;
};

export type SessionLoadResult<T> =
  | { status: "restored"; state: T; updatedAt: number }
  | { status: "missing" }
  | { status: "invalid" }
  | { status: "unavailable" };

type SessionEnvelope<T> = {
  schemaVersion: number;
  gameId: string;
  updatedAt: number;
  state: T;
};

export type SessionStoreOptions = {
  schemaVersion?: number;
  keyPrefix?: string;
  now?: () => number;
};

export function isSessionEnvelope<T>(
  value: unknown,
  gameId: string,
  schemaVersion: number,
  isValid: (state: unknown) => state is T,
): value is SessionEnvelope<T> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return false;
  const envelope = value as Record<string, unknown>;
  return envelope.schemaVersion === schemaVersion &&
    envelope.gameId === gameId &&
    typeof envelope.updatedAt === "number" &&
    Number.isFinite(envelope.updatedAt) &&
    envelope.updatedAt > 0 &&
    Object.prototype.hasOwnProperty.call(envelope, "state") &&
    isValid(envelope.state);
}

export function createGameSessionStore(
  driver: SessionStorageDriver,
  options: SessionStoreOptions = {},
) {
  const schemaVersion = options.schemaVersion ?? 1;
  const keyPrefix = options.keyPrefix ?? "@nexora/session";
  const now = options.now ?? Date.now;
  const writeQueues = new Map<string, Promise<void>>();
  const keyFor = (gameId: string) => `${keyPrefix}/${gameId}`;

  const load = async <T>(
    gameId: string,
    isValid: (state: unknown) => state is T,
  ): Promise<SessionLoadResult<T>> => {
    let raw: string | null;
    try {
      raw = await driver.getItem(keyFor(gameId));
    } catch {
      return { status: "unavailable" };
    }
    if (raw === null) return { status: "missing" };
    let parsed: unknown;
    try {
      parsed = JSON.parse(raw);
    } catch {
      return { status: "invalid" };
    }
    try {
      if (!isSessionEnvelope(parsed, gameId, schemaVersion, isValid)) {
        return { status: "invalid" };
      }
      return { status: "restored", state: parsed.state, updatedAt: parsed.updatedAt };
    } catch {
      return { status: "invalid" };
    }
  };

  const save = <T>(gameId: string, state: T): Promise<void> => {
    const key = keyFor(gameId);
    const previous = writeQueues.get(key) ?? Promise.resolve();
    const next = previous.catch(() => undefined).then(async () => {
      const updatedAt = now();
      if (!Number.isFinite(updatedAt) || updatedAt <= 0) {
        throw new Error("Session clock must return a positive finite timestamp.");
      }
      const raw = JSON.stringify({ schemaVersion, gameId, updatedAt, state });
      if (typeof raw !== "string") throw new Error("Session state could not be serialized.");
      await driver.setItem(key, raw);
    });
    writeQueues.set(key, next);
    void next.finally(() => {
      if (writeQueues.get(key) === next) writeQueues.delete(key);
    }).catch(() => undefined);
    return next;
  };

  const clear = (gameId: string): Promise<void> => {
    const key = keyFor(gameId);
    const previous = writeQueues.get(key) ?? Promise.resolve();
    const next = previous.catch(() => undefined).then(() => driver.removeItem(key));
    writeQueues.set(key, next);
    void next.finally(() => {
      if (writeQueues.get(key) === next) writeQueues.delete(key);
    }).catch(() => undefined);
    return next;
  };

  return { load, save, clear, keyFor };
}
