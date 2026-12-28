import type { SessionLoadResult } from "./session-persistence.ts";

export type SessionLifecycleStore<T> = {
  load(gameId: string, isValid: (state: unknown) => state is T): Promise<SessionLoadResult<T>>;
  save(gameId: string, state: T): Promise<void>;
};

/**
 * Coordinates the screen-level lifecycle around the durable session store.
 * Hydration gates all writes; failed writes are reported as false and do not
 * prevent later checkpoints from being attempted.
 */
export function createGameSessionLifecycle<T>(
  gameId: string,
  store: SessionLifecycleStore<T>,
  isValid: (state: unknown) => state is T,
) {
  let hydrated = false;

  const hydrate = async (
    onRestore?: (result: SessionLoadResult<T>) => void | Promise<void>,
  ): Promise<SessionLoadResult<T>> => {
    let result: SessionLoadResult<T>;
    try {
      result = await store.load(gameId, isValid);
    } catch {
      result = { status: "unavailable" };
    }
    try {
      await onRestore?.(result);
    } finally {
      hydrated = true;
    }
    return result;
  };

  const persist = async (state: T): Promise<boolean> => {
    if (!hydrated) return false;
    try {
      await store.save(gameId, state);
      return true;
    } catch {
      return false;
    }
  };

  return {
    hydrate,
    persist,
    saveOnBackground: persist,
    replace: persist,
    isHydrated: () => hydrated,
  };
}
