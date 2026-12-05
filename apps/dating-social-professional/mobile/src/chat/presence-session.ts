import * as SecureStore from 'expo-secure-store';

const PRESENCE_SESSION_KEY = 'nexora.day-date.presence-session.v1';

function createUuid() {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (character) => {
    const random = Math.floor(Math.random() * 16);
    const value = character === 'x' ? random : (random & 0x3) | 0x8;
    return value.toString(16);
  });
}

/** Stable per app installation, scoped by the authenticated account on the server. */
export async function getPresenceSessionId(conversationId: string): Promise<string> {
  const key = `${PRESENCE_SESSION_KEY}.${conversationId}`;
  const existing = await SecureStore.getItemAsync(key);
  if (existing) return existing;
  const created = createUuid();
  await SecureStore.setItemAsync(key, created);
  return created;
}
