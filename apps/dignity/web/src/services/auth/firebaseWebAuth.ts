import { getApp, getApps, initializeApp, type FirebaseApp } from 'firebase/app';
import {
  createUserWithEmailAndPassword,
  getAuth,
  onIdTokenChanged,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signOut,
  updateProfile,
  type Auth,
  type User as FirebaseUser,
} from 'firebase/auth';

export interface WebIdentity {
  id: string;
  displayName: string | null;
  email: string | null;
  photoUrl: string | null;
}

export interface WebAuthSession {
  status: 'signed_in' | 'signed_out' | 'error';
  identity: WebIdentity | null;
  error?: string;
}

export interface WebAuthPort {
  subscribe(listener: (session: WebAuthSession) => void): () => void;
  signIn(email: string, password: string): Promise<WebAuthSession>;
  register(name: string, email: string, password: string): Promise<WebAuthSession>;
  resetPassword(email: string): Promise<void>;
  signOut(): Promise<void>;
}

const config = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY?.trim(),
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN?.trim(),
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID?.trim(),
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET?.trim(),
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID?.trim(),
  appId: import.meta.env.VITE_FIREBASE_APP_ID?.trim(),
};

const apiBaseUrl = import.meta.env.VITE_NEXORA_API_BASE_URL?.trim().replace(/\/$/, '');

function getFirebaseAuth(): Auth {
  const missing = ['apiKey', 'projectId', 'appId'].filter((key) => !config[key as keyof typeof config]);
  if (missing.length) {
    throw new Error(`Firebase web configuration is missing: ${missing.join(', ')}. Set VITE_FIREBASE_* environment variables.`);
  }
  if (!apiBaseUrl) {
    throw new Error('VITE_NEXORA_API_BASE_URL is required to resolve the Nexora identity.');
  }

  const app: FirebaseApp = getApps().length ? getApp() : initializeApp(config);
  return getAuth(app);
}

async function resolveIdentity(user: FirebaseUser): Promise<WebAuthSession> {
  if (!apiBaseUrl) throw new Error('VITE_NEXORA_API_BASE_URL is not configured.');
  const token = await user.getIdToken();
  const response = await fetch(`${apiBaseUrl}/api/v1/identity/session/`, {
    method: 'GET',
    headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
  });
  if (!response.ok) {
    throw new Error(response.status === 401 || response.status === 403
      ? 'Nexora Identity rejected this session.'
      : `Unable to resolve Nexora identity (HTTP ${response.status}).`);
  }

  const payload = await response.json() as { data?: WebIdentity };
  if (!payload.data?.id) throw new Error('Nexora Identity returned an invalid identity payload.');
  return { status: 'signed_in', identity: payload.data };
}

function toErrorSession(error: unknown): WebAuthSession {
  return {
    status: 'error',
    identity: null,
    error: error instanceof Error ? error.message : 'Authentication request failed.',
  };
}

export function createFirebaseWebAuthPort(): WebAuthPort {
  return {
    subscribe(listener) {
      let generation = 0;
      let unsubscribe = () => undefined;
      try {
        unsubscribe = onIdTokenChanged(getFirebaseAuth(), async (user) => {
          const current = ++generation;
          if (!user) {
            listener({ status: 'signed_out', identity: null });
            return;
          }
          try {
            const session = await resolveIdentity(user);
            if (current === generation) listener(session);
          } catch (error) {
            if (current === generation) listener(toErrorSession(error));
          }
        });
      } catch (error) {
        listener(toErrorSession(error));
      }
      return () => {
        generation += 1;
        unsubscribe();
      };
    },
    async signIn(email, password) {
      try {
        const credential = await signInWithEmailAndPassword(getFirebaseAuth(), email.trim(), password);
        return await resolveIdentity(credential.user);
      } catch (error) {
        return toErrorSession(error);
      }
    },
    async register(name, email, password) {
      try {
        const credential = await createUserWithEmailAndPassword(getFirebaseAuth(), email.trim(), password);
        await updateProfile(credential.user, { displayName: name.trim() });
        return await resolveIdentity(credential.user);
      } catch (error) {
        return toErrorSession(error);
      }
    },
    async resetPassword(email) {
      await sendPasswordResetEmail(getFirebaseAuth(), email.trim());
    },
    async signOut() {
      await signOut(getFirebaseAuth());
    },
  };
}

export async function getFirebaseWebIdToken(): Promise<string | null> {
  const user = getFirebaseAuth().currentUser;
  return user ? user.getIdToken() : null;
}
