// Admin API client (Chat 1). Tokens live in sessionStorage["cr_admin_auth"] (per tab), separate from players.
// One refresh at a time: refresh tokens rotate and a reused one ends every session (see WORKSPLIT.md).
const KEY = 'cr_admin_auth';
let refreshing = null;
const listeners = new Set();

export class ApiError extends Error {
  constructor(status, code, message, details) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export const tokens = {
  get() {
    try { return JSON.parse(sessionStorage.getItem(KEY) || 'null'); } catch { return null; }
  },
  set(t) {
    try { sessionStorage.setItem(KEY, JSON.stringify(t)); } catch { /* storage unavailable */ }
    listeners.forEach((fn) => fn(t));
  },
  clear() {
    try { sessionStorage.removeItem(KEY); } catch { /* storage unavailable */ }
    listeners.forEach((fn) => fn(null));
  },
  onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); },
};

function qs(query) {
  const p = new URLSearchParams();
  Object.entries(query || {}).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') p.set(k, v); });
  const s = p.toString();
  return s ? `?${s}` : '';
}

async function send(method, path, { query, body, token, raw } = {}) {
  const res = await fetch(`/api/admin${path}${qs(query)}`, {
    method,
    headers: { ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (raw && res.ok) return res;
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) {
    const e = data?.error || {};
    throw new ApiError(res.status, e.code || 'HTTP_ERROR', e.message || `Request failed (${res.status})`, e.details);
  }
  return data;
}

async function refresh() {
  if (!refreshing) {
    refreshing = (async () => {
      const t = tokens.get();
      if (!t?.refreshToken) throw new ApiError(401, 'UNAUTHORIZED', 'Please log in');
      try {
        const n = await send('POST', '/auth/refresh', { body: { refreshToken: t.refreshToken } });
        tokens.set(n);
        return n;
      } catch (e) {
        tokens.clear();
        throw e;
      }
    })().finally(() => { refreshing = null; });
  }
  return refreshing;
}

/** Call an admin endpoint: api('GET', '/users', { query }) — refreshes once on TOKEN_EXPIRED. */
export async function api(method, path, opts = {}) {
  const t = tokens.get();
  try {
    return await send(method, path, { ...opts, token: t?.accessToken });
  } catch (e) {
    if (e.code === 'TOKEN_EXPIRED') {
      const n = await refresh();
      return send(method, path, { ...opts, token: n.accessToken });
    }
    if (e.status === 401) tokens.clear();
    throw e;
  }
}

export async function login(username, password) {
  tokens.set(await send('POST', '/auth/login', { body: { username, password } }));
}

export async function logout() {
  const t = tokens.get();
  tokens.clear();
  if (t?.refreshToken) await send('POST', '/auth/logout', { body: { refreshToken: t.refreshToken } }).catch(() => {});
}

/** Download a CSV/file endpoint with the admin token. */
export async function download(path, query, filename) {
  let t = tokens.get();
  let res;
  try {
    res = await send('GET', path, { query, token: t?.accessToken, raw: true });
  } catch (e) {
    if (e.code !== 'TOKEN_EXPIRED') throw e;
    t = await refresh();
    res = await send('GET', path, { query, token: t.accessToken, raw: true });
  }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(await res.blob());
  a.download = filename;
  a.click();
}
