import AsyncStorage from '@react-native-async-storage/async-storage';
import { getApp, getApps, initializeApp } from 'firebase/app';
import {
  browserLocalPersistence,
  getAuth,
  initializeAuth,
  type Auth,
} from 'firebase/auth';
// @ts-expect-error React Native runtime export missing from Firebase shared typings.
import { getReactNativePersistence } from 'firebase/auth';
import { Platform } from 'react-native';

import { getFirebaseConfig } from './config';

const hasExistingFirebaseApp = getApps().length > 0;
const firebaseApp = hasExistingFirebaseApp
  ? getApp()
  : initializeApp(getFirebaseConfig());

export const firebaseAuth: Auth = hasExistingFirebaseApp
  ? getAuth(firebaseApp)
  : initializeAuth(firebaseApp, {
      persistence:
        Platform.OS === 'web'
          ? browserLocalPersistence
          : getReactNativePersistence(AsyncStorage),
    });

export { firebaseApp };
