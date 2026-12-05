import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Platform } from 'react-native';
import { useDatingSession } from '@/src/auth/session';

export type DatingRealtimeEvent =
  | { type: 'message.created'; message: { id: string; senderId: string; body: string; createdAt: string; readAt: string | null } }
  | { type: 'receipt.read'; readerId: string }
  | { type: 'typing'; userId: string; active: boolean }
  | { type: 'presence'; userId: string; online: boolean }
  | { type: 'pong' }
  | { type: 'error'; code: string };

type SocketConstructor = new (
  url: string,
  protocols?: string[],
  options?: { headers: Record<string, string> },
) => WebSocket;

export function useDatingRealtime(conversationId: string, onEvent: (event: DatingRealtimeEvent) => void) {
  const { token } = useDatingSession();
  const [connected, setConnected] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);
  const typingTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const callbackRef = useRef(onEvent);
  callbackRef.current = onEvent;

  useEffect(() => {
    if (Platform.OS === 'web' || !token || !conversationId) {
      setConnected(false);
      return;
    }
    let disposed = false;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    let pingTimer: ReturnType<typeof setInterval> | undefined;
    let socket: WebSocket | null = null;
    let attempts = 0;
    let appActive = AppState.currentState === 'active';
    const apiUrl = process.env.EXPO_PUBLIC_NEXORA_API_URL ?? '';
    const endpoint = apiUrl.replace(/^http:/, 'ws:').replace(/^https:/, 'wss:').replace(/\/$/, '');
    if (!endpoint.startsWith('ws://') && !endpoint.startsWith('wss://')) return;
    const Socket = WebSocket as unknown as SocketConstructor;

    const connect = () => {
      if (disposed || !appActive) return;
      try {
        socket = new Socket(
          endpoint + `/ws/v1/dating/conversations/${encodeURIComponent(conversationId)}/`,
          [],
          { headers: { Authorization: `Bearer ${token}` } },
        );
        socketRef.current = socket;
        socket.onopen = () => {
          attempts = 0;
          setConnected(true);
          socket?.send(JSON.stringify({ type: 'ping' }));
          if (pingTimer) clearInterval(pingTimer);
          pingTimer = setInterval(() => {
            if (socket?.readyState === WebSocket.OPEN) {
              socket.send(JSON.stringify({ type: 'ping' }));
            }
          }, 30_000);
        };
        socket.onmessage = (message) => {
          try {
            const event = JSON.parse(String(message.data)) as DatingRealtimeEvent;
            callbackRef.current(event);
          } catch {
            // Ignore malformed or unknown transport frames.
          }
        };
        socket.onerror = () => setConnected(false);
        socket.onclose = (event) => {
          if (pingTimer) clearInterval(pingTimer);
          pingTimer = undefined;
          setConnected(false);
          if (typingTimer.current) clearTimeout(typingTimer.current);
          typingTimer.current = null;
          if (event.code === 4403) {
            callbackRef.current({ type: 'error', code: 'access_revoked' });
          } else if (event.code === 4401) {
            callbackRef.current({ type: 'error', code: 'session_revoked' });
          }
          if (!disposed && appActive && event.code !== 4401 && event.code !== 4403 && event.code !== 4404) {
            const delay = Math.min(10000, 500 * (2 ** Math.min(attempts, 5)));
            attempts += 1;
            retryTimer = setTimeout(connect, delay);
          }
        };
      } catch {
        setConnected(false);
        if (!disposed && appActive) {
          retryTimer = setTimeout(connect, Math.min(10000, 500 * (2 ** Math.min(attempts++, 5))));
        }
      }
    };
    connect();
    const subscription = AppState.addEventListener('change', (state) => {
      appActive = state === 'active';
      if (!appActive) {
        if (retryTimer) clearTimeout(retryTimer);
        if (pingTimer) clearInterval(pingTimer);
        pingTimer = undefined;
        if (typingTimer.current) clearTimeout(typingTimer.current);
        socket?.close();
        socket = null;
        socketRef.current = null;
        setConnected(false);
      } else if (!socket || socket.readyState > WebSocket.OPEN) {
        connect();
      }
    });
    return () => {
      disposed = true;
      if (retryTimer) clearTimeout(retryTimer);
      if (pingTimer) clearInterval(pingTimer);
      pingTimer = undefined;
      if (typingTimer.current) clearTimeout(typingTimer.current);
      subscription.remove();
      socket?.close();
      socketRef.current = null;
      setConnected(false);
    };
  }, [conversationId, token]);

  const sendTyping = useCallback((active: boolean) => {
    const socket = socketRef.current;
    if (active) {
      // Emit one "typing" frame at the start of a typing burst, not for
      // every keystroke. Keep extending the local expiry window.
      if (!typingTimer.current && socket?.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: 'typing', active: true }));
      }
      if (typingTimer.current) clearTimeout(typingTimer.current);
      typingTimer.current = setTimeout(() => {
        if (socketRef.current?.readyState === WebSocket.OPEN) {
          socketRef.current.send(JSON.stringify({ type: 'typing', active: false }));
        }
        typingTimer.current = null;
      }, 1800);
      return;
    }
    if (typingTimer.current) {
      clearTimeout(typingTimer.current);
      typingTimer.current = null;
      if (socket?.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: 'typing', active: false }));
      }
    }
  }, []);

  return { connected, sendTyping };
}
