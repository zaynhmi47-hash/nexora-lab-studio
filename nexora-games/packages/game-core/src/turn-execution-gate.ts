export type TurnExecutionGate = {
  tryAcquire(): boolean;
  release(): void;
  isLocked(): boolean;
};

/**
 * Synchronous single-flight gate for delayed local turn effects.
 * It prevents duplicate execution across rerenders in one mounted game screen.
 */
export function createTurnExecutionGate(): TurnExecutionGate {
  let locked = false;
  return {
    tryAcquire() {
      if (locked) return false;
      locked = true;
      return true;
    },
    release() {
      locked = false;
    },
    isLocked() {
      return locked;
    },
  };
}
