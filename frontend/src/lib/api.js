// HTTP client for the ColorRush API (see WORKSPLIT.md, "API conventions").
//
//   const me = await api.get('/api/me');
//   await api.post('/api/bets', { room, selection, amount });
//   api.get('/api/bets', { query: { page: 1, size: 25 } });
//
// - Player tokens live in localStorage["cr_player_auth"] (shared by every tab).
// - A request that gets 401 TOKEN_EXPIRED refreshes once and is retried once.
// - Refresh tokens rotate and reusing an old one logs the user out everywhere, so only one refresh runs at a
//   time across ALL tabs (Web Locks), and a tab first checks whether another tab already refreshed.
// - Errors are thrown as ApiError { status, code, message, details }; `message` is safe to show the player.

export const AUTH_KEY = 'cr_player_auth';
const BASE = import.meta.env?.VITE_API_BASE ?? ''; // '' = same origin (Vite proxy in dev)
const REFRESH_LOCK = 'cr_player_refresh';

export class ApiError extends Error {
  constructor(status, code, message, details = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

/** Text for the player: the server's message, or a generic one for unexpected failures. */
export function errorText(e) {
  // 422 messages look like "whatsapp: Enter a valid WhatsApp number"; players only need the sentence.
  if (e instanceof ApiError && e.code === 'VALIDATION_ERROR') return e.message.replace(/^[\w.]+: /, '');
  if (e instanceof ApiError) return e.message;
  return 'Something went wrong, please try again';
}

// ---------------------------------------------------------------- token storage

function readStored() {
  try {
    const t = JSON.parse(localStorage.getItem(AUTH_KEY) || 'null');
    return t && t.accessToken && t.refreshToken ? t : null;
  } catch {
    return null;
  }
}

let tokens = readStored();
const listeners = new Set();
const notify = (reason) => listeners.forEach((fn) => fn(tokens, reason));

export const auth = {
  /** { accessToken, refreshToken, expiresAt, mobile } or null */
  get: () => tokens,
  isLoggedIn: () => !!tokens,
  /** Save a token response from login / register / refresh. `extra` keeps fields such as mobile. */
  set(res, extra = {}) {
    tokens = {
      ...(tokens || {}),
      ...extra,
      accessToken: res.accessToken,
      refreshToken: res.refreshToken,
      expiresAt: Date.now() + (Number.isFinite(res.expiresIn) ? res.expiresIn : 900) * 1000,
    };
    try { localStorage.setItem(AUTH_KEY, JSON.stringify(tokens)); } catch { /* storage unavailable */ }
    notify('login');
  },
  /** Forget the session. reason: 'logout' | 'expired' | 'revoked' | 'disabled' */
  clear(reason = 'logout') {
    if (!tokens) return;
    tokens = null;
    try { localStorage.removeItem(AUTH_KEY); } catch { /* storage unavailable */ }
    notify(reason);
  },
  /** fn(tokens, reason) after every change, including changes made by other tabs. Returns unsubscribe. */
  onChange(fn) {
    listeners.add(fn);
    return () => listeners.delete(fn);
  },
};

// Another tab logged in, refreshed or logged out.
if (typeof window !== 'undefined') {
  window.addEventListener('storage', (e) => {
    if (e.key !== AUTH_KEY && e.key !== null) return;
    const next = readStored();
    if (next?.accessToken === tokens?.accessToken) return;
    tokens = next;
    notify(next ? 'sync' : 'logout');
  });
}

// ---------------------------------------------------------------- refresh (one at a time, all tabs)

let refreshing = null;

function withCrossTabLock(fn) {
  const locks = typeof navigator !== 'undefined' ? navigator.locks : undefined;
  return locks?.request ? locks.request(REFRESH_LOCK, fn) : fn();
}

/**
 * Get a new token pair. `failedToken` is the access token the server just rejected: if storage already holds a
 * different one, another tab refreshed meanwhile and we use its tokens instead of spending the refresh token again.
 */
export function refreshTokens(failedToken = tokens?.accessToken) {
  if (refreshing) return refreshing;
  refreshing = withCrossTabLock(async () => {
    const stored = readStored();
    if (!stored) {
      auth.clear('expired');
      throw new ApiError(401, 'UNAUTHORIZED', 'Please log in');
    }
    if (stored.accessToken !== failedToken) {
      tokens = stored; // another tab won the race
      return tokens;
    }
    try {
      const res = await send('POST', '/api/auth/refresh', { body: { refreshToken: stored.refreshToken } });
      auth.set(res, { mobile: stored.mobile });
      return tokens;
    } catch (e) {
      if (e instanceof ApiError && (e.status === 401 || e.status === 403)) auth.clear('expired');
      throw e;
    }
  }).finally(() => { refreshing = null; });
  return refreshing;
}

/** A valid access token for places that cannot retry on 401 (the WebSocket URL). Null when logged out. */
export async function getAccessToken({ minValidMs = 30000 } = {}) {
  if (!tokens) return null;
  if (tokens.expiresAt - Date.now() > minValidMs) return tokens.accessToken;
  try {
    return (await refreshTokens(tokens.accessToken))?.accessToken ?? null;
  } catch {
    return tokens?.accessToken ?? null; // offline: let the caller try; it will retry later
  }
}

// ---------------------------------------------------------------- requests

const HTTP_CODES = { 400: 'BAD_REQUEST', 401: 'UNAUTHORIZED', 403: 'FORBIDDEN', 404: 'NOT_FOUND', 409: 'CONFLICT', 422: 'VALIDATION_ERROR', 429: 'RATE_LIMITED', 503: 'MAINTENANCE' };

function buildUrl(path, query) {
  if (!query) return BASE + path;
  const qs = new URLSearchParams();
  Object.entries(query).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') qs.append(k, String(v)); });
  const s = qs.toString();
  return s ? `${BASE}${path}?${s}` : BASE + path;
}

async function send(method, path, { body, query, token, signal } = {}) {
  const headers = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;
  let res;
  try {
    res = await fetch(buildUrl(path, query), { method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal });
  } catch (e) {
    if (e?.name === 'AbortError') throw e;
    throw new ApiError(0, 'NETWORK', 'Network error, please check your connection');
  }
  if (res.status === 204) return null;
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { /* not JSON (proxy error page) */ }
  if (res.ok) return data;
  const err = data?.error;
  if (err?.code) throw new ApiError(res.status, err.code, err.message || 'Request failed', err.details || {});
  const message = res.status >= 500 ? 'Server is unavailable, please try again shortly' : `Request failed (${res.status})`;
  throw new ApiError(res.status, HTTP_CODES[res.status] || 'HTTP_ERROR', message);
}

/**
 * opts: { body, query, signal, auth = true }
 * auth: true sends the player's token and refreshes once on TOKEN_EXPIRED. Use auth: false for login/register.
 */
export async function request(method, path, opts = {}) {
  const useAuth = opts.auth !== false;
  const token = useAuth ? tokens?.accessToken : undefined;
  try {
    return await send(method, path, { ...opts, token });
  } catch (e) {
    if (!(e instanceof ApiError) || !token) throw e;
    if (e.status === 401 && e.code === 'TOKEN_EXPIRED') {
      const fresh = await refreshTokens(token);
      return send(method, path, { ...opts, token: fresh.accessToken }); // retried once, never loops
    }
    // The session itself is no longer valid (password changed, forced logout, account disabled).
    // Player endpoints use 401 only for session problems (a wrong old password is a 400), so this is safe.
    if (e.status === 401) auth.clear('revoked');
    else if (e.code === 'ACCOUNT_DISABLED') auth.clear('disabled');
    throw e;
  }
}

export const api = {
  get: (path, opts) => request('GET', path, opts),
  post: (path, body, opts) => request('POST', path, { ...opts, body }),
  put: (path, body, opts) => request('PUT', path, { ...opts, body }),
  patch: (path, body, opts) => request('PATCH', path, { ...opts, body }),
  del: (path, opts) => request('DELETE', path, opts),
};
