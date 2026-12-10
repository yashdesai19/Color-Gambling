/*
 * LEGACY MOCK, admin panel only: frozen copy of src/lib/game.js (2026-12-10).
 * Owned by Chat 1 (see WORKSPLIT.md). Step 9b moves the admin panel to the admin API and deletes src/admin/legacy/.
 * Player code must not import from here.
 */
// Game rules + mock round engine. The backend will replace mockResult()
// with a provably fair HMAC(server_seed, period) result.
// Values below are LIVE bindings: applySettings() (admin → Settings) updates them everywhere.

export const ROUND_SEC = 180; // fixed: period IDs depend on it (480 rounds/day)

export const DEFAULT_SETTINGS = {
  fee: 0.02,
  lockSec: 30,
  dailyBonus: 1000,
  inviteBonus: 200,
  signBase: 40,
  signStep: 10,
  signMax: 200,
  freeDraws: 1,
  drawPerBets: 5,
  minBet: 10,
  maxBet: 100000,
  envelopeMin: 10,
  multColor: 2,
  multColorHalf: 1.5,
  multViolet: 4.5,
  multNumber: 9,
  maintenance: false,
  vipLevels: [0, 1000, 10000, 50000, 200000, 1000000],
  alertBigWin: 5000,
  alertBetsPerPeriod: 20,
  rooms: {
    sky: { name: 'Sky', enabled: true },
    ember: { name: 'Ember', enabled: true },
    ocean: { name: 'Ocean', enabled: true },
    nova: { name: 'Nova', enabled: true },
  },
};

export let SETTINGS = DEFAULT_SETTINGS;
export let FEE = DEFAULT_SETTINGS.fee;
export let LOCK_SEC = DEFAULT_SETTINGS.lockSec;
export let DAILY_BONUS = DEFAULT_SETTINGS.dailyBonus;
export let ALL_ROOMS = Object.entries(DEFAULT_SETTINGS.rooms).map(([id, r]) => ({ id, ...r }));
export let ROOMS = ALL_ROOMS;

export function applySettings(s) {
  const merged = { ...DEFAULT_SETTINGS, ...(s || {}), rooms: { ...DEFAULT_SETTINGS.rooms, ...((s && s.rooms) || {}) } };
  SETTINGS = merged;
  FEE = merged.fee;
  LOCK_SEC = merged.lockSec;
  DAILY_BONUS = merged.dailyBonus;
  ALL_ROOMS = Object.entries(merged.rooms).map(([id, r]) => ({ id, ...r }));
  const on = ALL_ROOMS.filter((r) => r.enabled);
  ROOMS = on.length ? on : ALL_ROOMS.slice(0, 1);
}

// THEME: classic palette (same as reference). For custom colours, swap to
// teal '#0d9488' / amber '#f59e0b' / indigo '#6366f1' and rename labels.
export const COLORS = {
  teal: { label: 'Green', hex: '#4caf50' },
  amber: { label: 'Red', hex: '#f44336' },
  indigo: { label: 'Violet', hex: '#9c27b0' },
};

// 1,3,7,9 green | 2,4,6,8 red | 0 red+violet | 5 green+violet
export function colorsOf(n) {
  if (n === 0) return ['amber', 'indigo'];
  if (n === 5) return ['teal', 'indigo'];
  return n % 2 ? ['teal'] : ['amber'];
}

export function numberBg(n) {
  const c = colorsOf(n).map((k) => COLORS[k].hex);
  return c.length === 1 ? c[0] : `linear-gradient(135deg, ${c[1]} 50%, ${c[0]} 50%)`;
}

const IST = 5.5 * 3600 * 1000;
const DAY = 86400 * 1000;

// Round info for a given timestamp, in IST days: period = YYYYMMDD + NNN
export function roundAt(ts) {
  const t = ts + IST;
  const dayStart = Math.floor(t / DAY) * DAY;
  const idx = Math.floor((t - dayStart) / (ROUND_SEC * 1000)) + 1;
  const d = new Date(dayStart);
  const ymd = `${d.getUTCFullYear()}${String(d.getUTCMonth() + 1).padStart(2, '0')}${String(d.getUTCDate()).padStart(2, '0')}`;
  const startsAt = dayStart + (idx - 1) * ROUND_SEC * 1000 - IST;
  return { period: `${ymd}${String(idx).padStart(3, '0')}`, startsAt, endsAt: startsAt + ROUND_SEC * 1000 };
}

export function recentRounds(now, count) {
  const list = [];
  for (let k = 1; k <= count; k++) list.push(roundAt(now - k * ROUND_SEC * 1000));
  return list;
}

// MOCK ONLY: deterministic pseudo-random digit per room+period.
export function mockResult(room, period) {
  let h = 2166136261;
  const s = `${room}:${period}`;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0) % 10;
}

// selection: 'teal' | 'amber' | 'indigo' | 0..9
export function payoutFor(selection, amount, result) {
  const net = amount * (1 - FEE);
  const cols = colorsOf(result);
  let mult = 0;
  if (typeof selection === 'number') mult = selection === result ? SETTINGS.multNumber : 0;
  else if (selection === 'indigo') mult = cols.includes('indigo') ? SETTINGS.multViolet : 0;
  else if (cols.includes(selection)) mult = result === 0 || result === 5 ? SETTINGS.multColorHalf : SETTINGS.multColor;
  return Math.round(net * mult * 100) / 100;
}

export function selectionLabel(sel) {
  return typeof sel === 'number' ? `Number ${sel}` : COLORS[sel].label;
}

export function selectionBg(sel) {
  return typeof sel === 'number' ? numberBg(sel) : COLORS[sel].hex;
}

export const fmt = (n) => Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 });

// MOCK "price" shown in the record table; the result number is its last digit.
export function mockPrice(room, period, n) {
  const base = 15300 + ((mockResult(room + 'p', period) * 7 + mockResult(room + 'q', period)) % 6) * 10;
  return base + n;
}

// ---- Admin test overrides (dev only) ----
let OVERRIDES = {};
export const setOverrides = (o) => { OVERRIDES = o || {}; };
export function resultFor(room, period) {
  const v = OVERRIDES[room]?.[period];
  return v === undefined ? mockResult(room, period) : v;
}

// VIP level from lifetime stake (thresholds editable in admin settings)
export function vipOf(staked) {
  let lvl = 0;
  (SETTINGS.vipLevels || []).forEach((t, i) => { if (staked >= t) lvl = i; });
  return lvl;
}

export const DEFAULT_CONTENT = {
  welcomeTitle: 'Welcome Back',
  welcomeSub: 'Play · Predict · Win coins',
  bannerTitle: 'ColorRush',
  bannerSub: 'New round every 3 minutes',
  howToExtra: '',
  privacy: 'We store your mobile number and game history only to run your account. We never sell your data.',
  risk: 'ColorRush is free-to-play. Coins are virtual, have no monetary value, cannot be purchased and cannot be withdrawn. Results are random; past results do not predict future rounds.',
  support: 'Service: 10:00~17:00, Mon~Fri · about 1~5 business days',
};
