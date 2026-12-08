import AsyncStorage from "@react-native-async-storage/async-storage";
import { getApp, getApps, initializeApp } from "firebase/app";
import * as FirebaseAuth from "firebase/auth";
import { getAuth, initializeAuth, type Auth, type Persistence } from "firebase/auth";
import { Platform } from "react-native";

const config = {
  apiKey: process.env.EXPO_PUBLIC_FIREBASE_API_KEY ?? "",
  authDomain: process.env.EXPO_PUBLIC_FIREBASE_AUTH_DOMAIN ?? "",
  projectId: process.env.EXPO_PUBLIC_FIREBASE_PROJECT_ID ?? "",
  appId: process.env.EXPO_PUBLIC_FIREBASE_APP_ID ?? "",
};

export const firebaseConfigured = Boolean(
  config.apiKey && config.projectId && config.appId,
);

let firebaseAuth: Auth | null = null;

if (firebaseConfigured) {
  const app = getApps().length ? getApp() : initializeApp(config);
  if (Platform.OS === "web") {
    firebaseAuth = getAuth(app);
  } else {
    // Firebase 12.19 exposes this from its React Native runtime entry,
    // but its published TypeScript declarations omit the named export.
    const getReactNativePersistence = (
      FirebaseAuth as unknown as {
        getReactNativePersistence: (storage: typeof AsyncStorage) => Persistence;
      }
    ).getReactNativePersistence;
    try {
      firebaseAuth = initializeAuth(app, {
        persistence: getReactNativePersistence(AsyncStorage),
      });
    } catch {
      // Fast Refresh may have initialized the Firebase Auth singleton already.
      firebaseAuth = getAuth(app);
    }
  }
}

export function getFirebaseAuth(): Auth {
  if (!firebaseAuth) {
    throw new Error("Firebase Auth belum dikonfigurasi. Periksa EXPO_PUBLIC_FIREBASE_*.");
  }
  return firebaseAuth;
}
