export type AuthStatus = 'signed_out' | 'signed_in' | 'loading' | 'error' | 'unavailable';

export interface NexoraIdentity {
  id: string;
  displayName: string | null;
  email: string | null;
  photoUrl: string | null;
}

export interface AuthSession {
  status: AuthStatus;
  identity: NexoraIdentity | null;
  error?: string;
}

export interface RegisterInput {
  displayName: string;
  email: string;
  password: string;
}

export interface AuthPort {
  getSession(): Promise<AuthSession>;
  signIn(email: string, password: string): Promise<AuthSession>;
  signInWithGoogle(): Promise<AuthSession>;
  register(input: RegisterInput): Promise<AuthSession>;
  sendPasswordReset(email: string): Promise<void>;
  signOut(): Promise<void>;
  subscribe?(listener: (session: AuthSession) => void): () => void;
}
