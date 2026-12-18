
import { getApp, getApps, initializeApp } from "firebase/app";
import * as FirebaseAuth from "firebase/auth";
import type { Auth } from "firebase/auth";
import {
  getFirestore,
  type Firestore,
} from "firebase/firestore";
import {
  getStorage,
  type FirebaseStorage,
} from "firebase/storage";
import { Platform } from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";

import {
  createFirebaseConfig,
  isFirebaseConfigured,
} from "./config";

const { getAuth, initializeAuth } = FirebaseAuth;

/**
 * Firebase's generic public type declaration does not expose
 * the React Native-only persistence function.
 *
 * Metro resolves the React Native conditional export at runtime.
 */
type ReactNativePersistenceFactory = (
  storage: typeof AsyncStorage
) => NonNullable<
  Parameters<typeof initializeAuth>[1]
>["persistence"];

const getReactNativePersistence = (
  FirebaseAuth as typeof FirebaseAuth & {
    getReactNativePersistence: ReactNativePersistenceFactory;
  }
).getReactNativePersistence;

export interface FirebaseServices {
  app: ReturnType<typeof initializeApp>;
  auth: Auth;
  db: Firestore;
  storage: FirebaseStorage;
}

let services: FirebaseServices | null = null;

export function getFirebaseServices(): FirebaseServices | null {
  if (services) {
    return services;
  }

  if (!isFirebaseConfigured()) {
    return null;
  }

  const app = getApps().length > 0
    ? getApp()
    : initializeApp(createFirebaseConfig());

  let auth: Auth;

  if (Platform.OS === "web") {
    // Web uses Firebase's browser persistence.
    auth = getAuth(app);
  } else {
    // Android and iOS use AsyncStorage persistence.
    try {
      auth = initializeAuth(app, {
        persistence: getReactNativePersistence(AsyncStorage),
      });
    } catch (error: unknown) {
      const alreadyInitialized =
        typeof error === "object" &&
        error !== null &&
        "code" in error &&
        error.code === "auth/already-initialized";

      if (!alreadyInitialized) {
        throw error;
      }

      auth = getAuth(app);
    }
  }

  services = {
    app,
    auth,
    db: getFirestore(app),
    storage: getStorage(app),
  };

  return services;
}
