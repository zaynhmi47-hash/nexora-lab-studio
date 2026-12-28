import AsyncStorage from "@react-native-async-storage/async-storage";
import { createGameSessionStore, type SessionLoadResult } from "@nexora/game-core";

const store = createGameSessionStore(AsyncStorage, {
  schemaVersion: 1,
  keyPrefix: "@nexora/cpns-battle/session",
});

export type GameSessionLoadResult<T> = SessionLoadResult<T>;

export const loadGameSession = store.load;
export const saveGameSession = store.save;
export const clearGameSession = store.clear;
