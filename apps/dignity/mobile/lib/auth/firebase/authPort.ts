import {
  browserPopupRedirectResolver,
  createUserWithEmailAndPassword,
  getRedirectResult,
  GoogleAuthProvider,
  onIdTokenChanged,
  sendPasswordResetEmail,
  signInWithCredential,
  signInWithEmailAndPassword,
  signInWithPopup,
  signInWithRedirect,
  signOut as firebaseSignOut,
  updateProfile,
} from "firebase/auth";
import * as AuthSession from "expo-auth-session";
import * as WebBrowser from "expo-web-browser";
import { Platform } from "react-native";

import type { AuthPort, AuthSession as AppAuthSession, RegisterInput } from "../types";
import { createNexoraAuthAdapter } from "../createAuthAdapter";
import { createNexoraApiClient } from "@/lib/api/client";
import { firebaseAuth } from "./client";
import { createFirebaseNexoraIdentityPort } from "./identityPort";
import { createFirebaseTokenPort } from "./tokenPort";

WebBrowser.maybeCompleteAuthSession();

function mapFirebaseAuthError(error: unknown): Error {
  const code = (error as { code?: string })?.code;
  switch (code) {
    case "auth/email-already-in-use":
      return new Error("Email ini sudah terdaftar. Silakan masuk atau gunakan email lain.");
    case "auth/invalid-email":
      return new Error("Format alamat email tidak valid.");
    case "auth/weak-password":
      return new Error("Password terlalu lemah. Gunakan minimal 8 karakter.");
    case "auth/invalid-credential":
    case "auth/user-not-found":
    case "auth/wrong-password":
      return new Error("Email atau password salah.");
    case "auth/popup-closed-by-user":
      return new Error("Login Google dibatalkan.");
    case "auth/unauthorized-domain":
      return new Error("Domain ini belum diizinkan di Firebase Console (Authentication > Settings > Authorized domains).");
    case "auth/argument-error":
      return new Error("Gagal membuka popup Google di browser ini. Coba buka aplikasi di tab browser penuh (bukan preview iframe).");
    default:
      return error instanceof Error ? error : new Error("Terjadi kesalahan autentikasi.");
  }
}

export function createFirebaseAuthPort(baseUrl: string): AuthPort {
  const tokenPort = createFirebaseTokenPort();
  const identityPort = createFirebaseNexoraIdentityPort(baseUrl);
  const api = createNexoraApiClient(baseUrl, { tokenPort });
  const adapter = createNexoraAuthAdapter({ tokenPort, identityPort });

  if (Platform.OS === "web") {
    void getRedirectResult(firebaseAuth, browserPopupRedirectResolver).catch(() => undefined);
  }

  return {
    async getSession(): Promise<AppAuthSession> {
      return adapter.getSession();
    },

    async signIn(email: string, password: string): Promise<AppAuthSession> {
      try {
        const credential = await signInWithEmailAndPassword(firebaseAuth, email.trim(), password);
        await credential.user.getIdToken(true);
        return adapter.getSession();
      } catch (error) {
        throw mapFirebaseAuthError(error);
      }
    },

    async signInWithGoogle(): Promise<AppAuthSession> {
      try {
        if (Platform.OS === "web") {
          const provider = new GoogleAuthProvider();
          provider.setCustomParameters({ prompt: "select_account" });
          try {
            const credential = await signInWithPopup(firebaseAuth, provider, browserPopupRedirectResolver);
            await credential.user.getIdToken(true);
            return adapter.getSession();
          } catch (popupError) {
            const code = (popupError as { code?: string })?.code;
            if (code === "auth/popup-blocked" || code === "auth/operation-not-supported-in-this-environment") {
              await signInWithRedirect(firebaseAuth, provider, browserPopupRedirectResolver);
              return adapter.getSession();
            }
            throw popupError;
          }
        }

        const clientId = process.env.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID;
        if (!clientId) {
          throw new Error("Set EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID di file .env untuk login Google di perangkat mobile.");
        }

        const redirectUri = AuthSession.makeRedirectUri();
        const request = new AuthSession.AuthRequest({
          clientId,
          redirectUri,
          scopes: ["openid", "profile", "email"],
          responseType: AuthSession.ResponseType.IdToken,
          extraParams: { nonce: Math.random().toString(36).substring(2) },
        });

        const result = await request.promptAsync({
          authorizationEndpoint: "https://google.com",
        });

        if (result.type !== "success" || !result.params.id_token) {
          throw new Error("Login Google dibatalkan atau gagal mendapatkan token.");
        }

        const googleCredential = GoogleAuthProvider.credential(result.params.id_token);
        const userCredential = await signInWithCredential(firebaseAuth, googleCredential);
        await userCredential.user.getIdToken(true);
        return adapter.getSession();
      } catch (error) {
        throw mapFirebaseAuthError(error);
      }
    },

    async register({ displayName, email, password }: RegisterInput): Promise<AppAuthSession> {
      try {
        const credential = await createUserWithEmailAndPassword(firebaseAuth, email.trim(), password);
        await updateProfile(credential.user, { displayName: displayName.trim() });
        await credential.user.getIdToken(true);
        return adapter.getSession();
      } catch (error) {
        throw mapFirebaseAuthError(error);
      }
    },

    async sendPasswordReset(email: string): Promise<void> {
      try {
        await sendPasswordResetEmail(firebaseAuth, email.trim());
      } catch (error) {
        throw mapFirebaseAuthError(error);
      }
    },

    async signOut(): Promise<void> {
      const revokeCurrentSession = api.request("/api/v1/identity/session/logout/", { method: "POST" })
        .catch(() => undefined);
      await firebaseSignOut(firebaseAuth);
      await adapter.signOut();
      await revokeCurrentSession;
    },

    subscribe(listener): () => void {
      let generation = 0;
      const unsubscribe = onIdTokenChanged(firebaseAuth, async () => {
        const currentGeneration = ++generation;
        try {
          const nextSession = await adapter.getSession();
          if (currentGeneration === generation) listener(nextSession);
        } catch (error) {
          if (currentGeneration === generation) {
            listener({
              status: "error",
              identity: null,
              error: error instanceof Error
                ? error.message
                : "Unable to synchronize the Nexora identity session.",
            });
          }
        }
      });

      return () => {
        generation += 1;
        unsubscribe();
      };
    },
  };
}
