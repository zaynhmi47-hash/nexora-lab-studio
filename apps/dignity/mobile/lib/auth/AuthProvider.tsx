import React, { createContext, PropsWithChildren, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { AuthPort, AuthSession, NexoraIdentity, RegisterInput } from './types';

export interface AuthContextValue extends AuthSession {
  signIn(email: string, password: string): Promise<void>;
  signInWithGoogle(): Promise<void>;
  register(input: RegisterInput): Promise<void>;
  sendPasswordReset(email: string): Promise<void>;
  signOut(): Promise<void>;
}

const initialSession: AuthSession = {
  status: 'loading',
  identity: null,
};

function createUnavailableAuthPort(): AuthPort {
  return {
    async getSession() {
      return { status: 'unavailable', identity: null };
    },
    async signIn() {
      throw new Error('Authentication provider is not configured yet.');
    },
    async signInWithGoogle() {
      throw new Error('Authentication provider is not configured yet.');
    },
    async register() {
      throw new Error('Authentication provider is not configured yet.');
    },
    async sendPasswordReset() {
      throw new Error('Authentication provider is not configured yet.');
    },
    async signOut() {
      return undefined;
    },
  };
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children, port }: PropsWithChildren<{ port?: AuthPort }>) {
  const authPort = useMemo(() => port ?? createUnavailableAuthPort(), [port]);
  const [session, setSession] = useState<AuthSession>(
    port ? initialSession : { status: 'unavailable', identity: null }
  );

  useEffect(() => {
    let active = true;
    const publish = (nextSession: AuthSession) => {
      if (active) setSession(nextSession);
    };

    if (authPort.subscribe) {
      const unsubscribe = authPort.subscribe(publish);
      return () => {
        active = false;
        unsubscribe();
      };
    }

    void authPort.getSession()
      .then(publish)
      .catch((error: unknown) => {
        publish({
          status: 'error',
          identity: null,
          error: error instanceof Error ? error.message : 'Unable to restore authentication session.',
        });
      });

    return () => {
      active = false;
    };
  }, [authPort]);

  const signIn = useCallback(async (email: string, password: string) => {
    const nextSession = await authPort.signIn(email, password);
    setSession(nextSession);
  }, [authPort]);

  const signInWithGoogle = useCallback(async () => {
    const nextSession = await authPort.signInWithGoogle();
    setSession(nextSession);
  }, [authPort]);

  const register = useCallback(async (input: RegisterInput) => {
    const nextSession = await authPort.register(input);
    setSession(nextSession);
  }, [authPort]);

  const sendPasswordReset = useCallback(async (email: string) => {
    await authPort.sendPasswordReset(email);
  }, [authPort]);

  const signOut = useCallback(async () => {
    await authPort.signOut();
    setSession({ status: 'signed_out', identity: null });
  }, [authPort]);

  const value = useMemo<AuthContextValue>(
    () => ({
      ...session,
      signIn,
      signInWithGoogle,
      register,
      sendPasswordReset,
      signOut,
    }),
    [session, signIn, signInWithGoogle, register, sendPasswordReset, signOut]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used inside an AuthProvider.');
  }
  return context;
}

export function identityToSession(identity: NexoraIdentity | null): AuthSession {
  return identity
    ? { status: 'signed_in', identity }
    : { status: 'signed_out', identity: null };
}
