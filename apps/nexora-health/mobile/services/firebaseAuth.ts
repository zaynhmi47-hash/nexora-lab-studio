import AsyncStorage from '@react-native-async-storage/async-storage';
import { Platform } from 'react-native';
import { getApp, getApps, initializeApp } from 'firebase/app';
import * as FirebaseAuth from 'firebase/auth';
import { getAuth, initializeAuth, type Auth, type Persistence } from 'firebase/auth';

const firebaseConfig = {
  apiKey: process.env.EXPO_PUBLIC_FIREBASE_API_KEY?.trim() ?? '',
  authDomain: process.env.EXPO_PUBLIC_FIREBASE_AUTH_DOMAIN?.trim() ?? '',
  projectId: process.env.EXPO_PUBLIC_FIREBASE_PROJECT_ID?.trim() ?? '',
  appId: process.env.EXPO_PUBLIC_FIREBASE_APP_ID?.trim() ?? '',
};

const getReactNativePersistence = (
  FirebaseAuth as typeof FirebaseAuth & {
    getReactNativePersistence: (storage: typeof AsyncStorage) => Persistence;
  }
).getReactNativePersistence;

let authInstance: Auth | null = null;

function getNexoraFirebaseAuth(): Auth {
  if (authInstance) return authInstance;

  const configured = Boolean(firebaseConfig.apiKey && firebaseConfig.projectId && firebaseConfig.appId);
  const existingApp = getApps().find((candidate) => candidate.name === '[DEFAULT]');
  if (!existingApp && !configured) {
    throw new Error('Konfigurasi Firebase Nexora belum lengkap.');
  }

  const app = existingApp ?? initializeApp(firebaseConfig);
  if (firebaseConfig.projectId && app.options.projectId !== firebaseConfig.projectId) {
    throw new Error('Firebase project mismatch. Nexora Health dan Nexora Core harus menggunakan project identitas yang sama.');
  }

  if (Platform.OS === 'web') {
    authInstance = getAuth(app);
    return authInstance;
  }

  try {
    authInstance = initializeAuth(app, {
      persistence: getReactNativePersistence(AsyncStorage),
    });
  } catch (error) {
    if (
      typeof error === 'object' &&
      error !== null &&
      'code' in error &&
      (error as { code?: string }).code === 'auth/already-initialized'
    ) {
      authInstance = getAuth(app);
    } else {
      throw error;
    }
  }
  return authInstance;
}

/**
 * Reads the active Nexora Core Firebase session on demand.
 * No credentials or ID tokens are persisted by this adapter.
 */
export async function getNexoraHealthAccessToken(): Promise<string | null> {
  const user = getNexoraFirebaseAuth().currentUser;
  return user ? user.getIdToken() : null;
}
