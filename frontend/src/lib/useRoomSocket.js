// WebSocket for one game room: /ws/{room}?token=<accessToken> (events: WORKSPLIT.md, "WebSocket events").
//
//   const { status, round, lastResult, subscribe } = useRoomSocket('sky', { onEvent: (ev) => ... });
//
// - Reconnects with backoff (1s, 2s, 4s ... 30s, with jitter), and at once when the tab becomes visible
//   or the network comes back.
// - The server sends `tick` every second; 5s of silence counts as a dead socket and reconnects.
// - Every `serverNow` (hello, tick) feeds serverClock, so countdowns follow the server, not the phone's clock.
// - Close code 4401 from the server means "bad or expired token": the next attempt refreshes it first.

import { useEffect, useRef, useState } from 'react';
import { auth, getAccessToken, refreshTokens } from './api.js';

export const WS_AUTH_FAILED = 4401;
const BACKOFF = [1000, 2000, 4000, 8000, 15000, 30000];
const STALE_MS = 5000;

// ---------------------------------------------------------------- server clock

const SAMPLES = 10;
const samples = [];
let offset = 0;
const clockListeners = new Set();

export const serverClock = {
  /** Server time in epoch ms. */
  now: () => Date.now() + offset,
  offset: () => offset,
  /** Record a server timestamp that arrived just now. Network delay only makes a sample smaller, so the
   *  largest of the last few samples is the best estimate. */
  sample(serverNow) {
    if (typeof serverNow !== 'number' || !Number.isFinite(serverNow)) return;
    samples.push(serverNow - Date.now());
    if (samples.length > SAMPLES) samples.shift();
    const next = Math.max(...samples);
    if (Math.abs(next - offset) >= 1) {
      offset = next;
      clockListeners.forEach((fn) => fn(offset));
    }
  },
  subscribe(fn) {
    clockListeners.add(fn);
    return () => clockListeners.delete(fn);
  },
};

/** Server time, re-rendered on every whole server second (so countdowns flip on time). */
export function useServerNow() {
  const [now, setNow] = useState(serverClock.now);
  useEffect(() => {
    let timer;
    const tick = () => {
      setNow(serverClock.now());
      timer = setTimeout(tick, 1000 - (serverClock.now() % 1000) + 5);
    };
    tick();
    const off = serverClock.subscribe(() => setNow(serverClock.now()));
    return () => { clearTimeout(timer); off(); };
  }, []);
  return now;
}

// ---------------------------------------------------------------- room socket

function wsUrl(room, token) {
  const { protocol, host } = window.location;
  const base = `${protocol === 'https:' ? 'wss' : 'ws'}://${host}/ws/${encodeURIComponent(room)}`;
  return token ? `${base}?token=${encodeURIComponent(token)}` : base;
}

// Keep the round object stable while nothing changes, so ticks do not re-render consumers.
function mergeRound(prev, ev) {
  const next = {
    period: ev.period,
    startsAt: ev.startsAt ?? (prev?.period === ev.period ? prev.startsAt : undefined),
    endsAt: ev.endsAt,
    lockAt: ev.lockAt,
    seedHash: ev.seedHash ?? (prev?.period === ev.period ? prev.seedHash : undefined),
  };
  if (prev && Object.keys(next).every((k) => prev[k] === next[k])) return prev;
  return next;
}

/**
 * @param {string} room        room id; falsy = no socket
 * @param {{enabled?: boolean, onEvent?: (ev) => void}} opts
 * @returns {{status: 'idle'|'connecting'|'open'|'reconnecting', round: object|null, lastResult: object|null,
 *            subscribe: (fn) => () => void, serverNow: () => number}}
 */
export function useRoomSocket(room, { enabled = true, onEvent } = {}) {
  const [state, setState] = useState({ status: 'idle', round: null, lastResult: null });
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;
  const listeners = useRef(new Set());
  const [subscribe] = useState(() => (fn) => {
    listeners.current.add(fn);
    return () => listeners.current.delete(fn);
  });

  // Reconnect when the player logs in or out (a token refresh alone does not need a new socket).
  const [identity, setIdentity] = useState(() => auth.get()?.mobile ?? (auth.get() ? 'user' : null));
  useEffect(() => auth.onChange((t) => setIdentity(t ? t.mobile ?? 'user' : null)), []);

  useEffect(() => {
    if (!enabled || !room) {
      setState({ status: 'idle', round: null, lastResult: null });
      return undefined;
    }
    setState({ status: 'connecting', round: null, lastResult: null });
    let disposed = false;
    let ws = null;
    let pending = false; // waiting for a token before opening
    let attempt = 0;
    let forceRefresh = false;
    let retryTimer = null;
    let staleTimer = null;

    const setStatus = (status) => setState((s) => (s.status === status ? s : { ...s, status }));
    const armStale = (sock) => {
      clearTimeout(staleTimer);
      staleTimer = setTimeout(() => sock.close(4000, 'stale'), STALE_MS);
    };

    async function connect() {
      if (disposed || ws || pending) return;
      clearTimeout(retryTimer);
      pending = true;
      setStatus(attempt ? 'reconnecting' : 'connecting');
      let token = null;
      if (identity) {
        if (forceRefresh) {
          forceRefresh = false;
          token = await refreshTokens().then((t) => t?.accessToken, () => auth.get()?.accessToken ?? null);
        } else {
          token = await getAccessToken();
        }
      }
      pending = false;
      if (disposed) return;

      const sock = new WebSocket(wsUrl(room, token));
      ws = sock;
      sock.onopen = () => armStale(sock);
      sock.onmessage = (e) => {
        if (ws !== sock) return;
        armStale(sock);
        let ev;
        try { ev = JSON.parse(e.data); } catch { return; }
        if (!ev || typeof ev.type !== 'string') return;
        if (ev.serverNow !== undefined) serverClock.sample(ev.serverNow);
        if (ev.type === 'hello') {
          attempt = 0;
          setState((s) => ({ ...s, status: 'open', round: mergeRound(s.round, ev) }));
        } else if (ev.type === 'tick' || (ev.type === 'round_new' && ev.room === room)) {
          setState((s) => {
            const round = mergeRound(s.round, ev);
            return round === s.round ? s : { ...s, round };
          });
        } else if (ev.type === 'result' && ev.room === room) {
          setState((s) => ({ ...s, lastResult: ev }));
        }
        onEventRef.current?.(ev);
        listeners.current.forEach((fn) => fn(ev));
      };
      sock.onclose = (e) => {
        if (ws !== sock) return;
        clearTimeout(staleTimer);
        ws = null;
        if (disposed) return;
        if (e.code === WS_AUTH_FAILED) forceRefresh = true;
        setStatus('reconnecting');
        const base = BACKOFF[Math.min(attempt, BACKOFF.length - 1)];
        attempt += 1;
        retryTimer = setTimeout(connect, base * (0.75 + Math.random() * 0.5));
      };
    }

    // Back in the foreground or back online: skip the remaining backoff.
    const wake = () => {
      if (disposed || ws || pending || document.visibilityState !== 'visible') return;
      attempt = 0;
      connect();
    };
    document.addEventListener('visibilitychange', wake);
    window.addEventListener('online', wake);
    connect();

    return () => {
      disposed = true;
      clearTimeout(retryTimer);
      clearTimeout(staleTimer);
      document.removeEventListener('visibilitychange', wake);
      window.removeEventListener('online', wake);
      const sock = ws;
      ws = null;
      if (sock) sock.close(1000, 'unmount');
    };
  }, [room, enabled, identity]);

  return { ...state, subscribe, serverNow: serverClock.now };
}
