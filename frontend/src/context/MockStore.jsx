import { useEffect, useState } from 'react';
import { DEFAULT_CONTENT, DEFAULT_SETTINGS, ROOMS, ROUND_SEC, SETTINGS, applySettings, payoutFor, recentRounds, resultFor, roundAt, setOverrides } from '../lib/game.js';

/*
 * MOCK multi-user database in localStorage, shaped like the backend:
 *   users{mobile}, ledger[], envelopes[], overrides{room:{period:n}}, settings{}, notices[], audit[]
 * Auth is a mock: no password is stored or checked. Used when VITE_DATA is not "api" (see AppState.jsx).
 *
 * Every action returns the same thing as in ApiStore.jsx: null on success or a message to show,
 * except createEnvelope / spin, which return { error } or their result.
 */
export const DB_KEY = 'colorrush_db_v3';
const DAY = 86400000;

export const DEFAULT_ADMINS = [{ id: 'a1', username: 'admin', password: 'admin123', role: 'super', active: true, createdAt: 0 }];
export const emptyDb = () => ({
  session: null, users: {}, ledger: [], envelopes: [], overrides: {}, settings: DEFAULT_SETTINGS, notices: [], audit: [],
  admins: DEFAULT_ADMINS, giftCodes: [], messages: [], content: DEFAULT_CONTENT,
});
export const newUser = (mobile, invitedBy = null) => ({
  mobile, invitedBy, nickname: '', coins: 0, createdAt: Date.now(), lastLogin: Date.now(), disabled: false, note: '',
  bets: [], lastBonus: 0, sign: { days: 0, last: 0, total: 0, today: 0 },
  redeemed: [], complaints: [], draws: [], drawUsed: { day: '', count: 0 },
  logins: [], tags: [], seenNotices: [],
});

export function loadDb() {
  try {
    const raw = localStorage.getItem(DB_KEY);
    return raw ? { ...emptyDb(), ...JSON.parse(raw) } : emptyDb();
  } catch {
    return emptyDb();
  }
}
function saveDb(db) {
  try {
    const s = JSON.stringify(db);
    if (localStorage.getItem(DB_KEY) !== s) localStorage.setItem(DB_KEY, s);
  } catch {
    /* storage unavailable */
  }
}

export const dayKey = (t = Date.now()) => new Date(t + 5.5 * 3600000).toISOString().slice(0, 10);
const r2 = (n) => Math.round(n * 100) / 100;
export const uid = () => `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;

// Mutating helper used inside setDb on a shallow copy: moves coins + writes a ledger row.
export function moveCoins(d, mobile, delta, type, ref = '') {
  const u = d.users[mobile];
  if (!u) return;
  const balance = r2(u.coins + delta);
  d.users[mobile] = { ...u, coins: balance };
  d.ledger = [{ id: uid(), at: Date.now(), mobile, delta: r2(delta), balance, type, ref }, ...d.ledger].slice(0, 20000);
}
export const copyDb = (p) => ({
  ...p, users: { ...p.users }, ledger: p.ledger, envelopes: [...p.envelopes], overrides: { ...p.overrides },
  notices: [...(p.notices || [])], audit: p.audit || [], settings: p.settings || DEFAULT_SETTINGS,
  admins: [...(p.admins || DEFAULT_ADMINS)], giftCodes: [...(p.giftCodes || [])], messages: [...(p.messages || [])], content: p.content || DEFAULT_CONTENT,
});
const userView = (u) => ({ ...newUser(u.mobile), ...u });

// Settle every user's pending bets whose round is over.
export function settleAll(d, now) {
  Object.keys(d.users).forEach((m) => {
    const u = d.users[m];
    if (!u.bets.some((b) => b.status === 'pending' && b.endsAt <= now)) return;
    const bets = u.bets.map((b) => {
      if (b.status !== 'pending' || b.endsAt > now) return b;
      const result = resultFor(b.room, b.period);
      const payout = payoutFor(b.selection, b.amount, result);
      return { ...b, status: payout > 0 ? 'won' : 'lost', result, payout, settledAt: now };
    });
    d.users[m] = { ...u, bets };
    bets.forEach((b, i) => {
      if (u.bets[i].status === 'pending' && b.status === 'won') moveCoins(d, m, b.payout, 'payout', `${b.room}:${b.period}`);
    });
  });
}

export function useNow(interval = 1000) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), interval);
    return () => clearInterval(t);
  }, [interval]);
  return now;
}

export function useMockStore() {
  const [db, setDb] = useState(loadDb);
  const now = useNow();
  setOverrides(db.overrides);
  applySettings(db.settings);

  useEffect(() => saveDb(db), [db]);
  useEffect(() => {
    const on = (e) => e.key === DB_KEY && setDb(loadDb());
    window.addEventListener('storage', on);
    return () => window.removeEventListener('storage', on);
  }, []);
  useEffect(() => {
    const due = Object.values(db.users).some((u) => u.bets.some((b) => b.status === 'pending' && b.endsAt <= now));
    if (due) setDb((p) => { const d = copyDb(p); settleAll(d, now); return d; });
  }, [now]);

  const me = db.session && db.users[db.session] ? userView(db.users[db.session]) : null;
  const user = me && !me.disabled ? me : null;
  const mutate = (fn) => setDb((p) => { const d = copyDb(p); fn(d, d.session); return d; });
  const patchMe = (patch) => mutate((d, m) => { d.users[m] = { ...d.users[m], ...patch(d.users[m]) }; });

  const S = SETTINGS;
  const s = user || newUser('');
  const signedToday = s.sign.last && dayKey(s.sign.last) === dayKey(now);
  const betsToday = s.bets.filter((b) => dayKey(b.createdAt) === dayKey(now)).length;
  const drawToday = s.drawUsed.day === dayKey(now) ? s.drawUsed.count : 0;
  const drawChances = Math.max(0, S.freeDraws + Math.floor(betsToday / Math.max(1, S.drawPerBets)) - drawToday);
  const notices = (db.notices || []).filter((n) => n.active && (!n.startAt || n.startAt <= now) && (!n.endAt || n.endAt >= now));
  const seen = s.seenNotices || [];
  const popup = user ? notices.find((n) => n.type === 'popup' && !seen.includes(n.id)) : null;
  const inbox = (user ? (db.messages || []).filter((m) => m.to === '*' || m.to === user.mobile || (Array.isArray(m.to) && m.to.includes(user.mobile))) : [])
    .map((m) => ({ ...m, read: (m.readBy || []).includes(s.mobile) }));
  const unread = inbox.filter((m) => !m.read).length;
  const invites = user ? Object.values(db.users).filter((u) => u.invitedBy === s.mobile.slice(-6)) : [];

  const api = {
    ...s,
    mode: 'mock',
    user: user ? { mobile: user.mobile } : null,
    inviteCode: s.mobile.slice(-6),
    inviteCount: invites.length,
    totalStaked: s.bets.reduce((t, b) => t + (b.status === 'void' ? 0 : b.amount), 0),
    db,
    setDb,
    now,
    signedToday,
    drawChances,
    notices,
    popup,
    inbox,
    unread,
    content: { ...DEFAULT_CONTENT, ...(db.content || {}) },
    settings: S,
    seeNotice(id) {
      patchMe((u) => ({ seenNotices: [...(u.seenNotices || []), id] }));
    },
    readMessage(id) {
      setDb((p) => ({ ...p, messages: (p.messages || []).map((m) => (m.id === id && !(m.readBy || []).includes(s.mobile) ? { ...m, readBy: [...(m.readBy || []), s.mobile] } : m)) }));
    },
    sendOtp() {
      return null; // mock: nothing is sent, any 4-6 digit code passes
    },
    login(mobile) { // mock: the password is not checked
      const u = db.users[mobile];
      if (!u) return 'This mobile number is not registered';
      if (u.disabled) return 'This account has been disabled';
      setDb((p) => ({ ...p, session: mobile, users: { ...p.users, [mobile]: { ...p.users[mobile], lastLogin: Date.now(), logins: [Date.now(), ...((p.users[mobile].logins) || [])].slice(0, 50) } } }));
      return null;
    },
    register(mobile, invite) {
      if (db.users[mobile]) return 'This mobile number is already registered';
      const code = (invite || '').trim();
      const inviter = Object.keys(db.users).find((m) => m.slice(-6) === code && m !== mobile) || null;
      setDb((p) => {
        const d = copyDb(p);
        d.users[mobile] = { ...newUser(mobile, inviter ? code : null), lastBonus: Date.now() };
        d.session = mobile;
        moveCoins(d, mobile, S.dailyBonus, 'register_bonus');
        if (inviter) {
          moveCoins(d, mobile, S.inviteBonus, 'invite_bonus', `invited by ${code}`);
          moveCoins(d, inviter, S.inviteBonus, 'invite_bonus', `invited ${mobile.slice(-4)}`);
        }
        return d;
      });
      return null;
    },
    resetPassword(mobile) {
      return api.login(mobile); // mock has no passwords: just log in
    },
    changePassword() {
      return 'Password will be updated once the backend is connected.';
    },
    logout() {
      setDb((p) => ({ ...p, session: null }));
    },
    setNickname(nickname) {
      patchMe(() => ({ nickname }));
      return null;
    },
    bonusReadyIn() {
      return Math.max(0, s.lastBonus + DAY - now);
    },
    claimBonus() {
      const wait = api.bonusReadyIn();
      if (wait > 0) return `Next bonus in ~${Math.ceil(wait / 3600000)}h`;
      mutate((d, m) => { d.users[m] = { ...d.users[m], lastBonus: Date.now() }; moveCoins(d, m, S.dailyBonus, 'daily_bonus'); });
      return null;
    },
    signIn() {
      if (signedToday) return 'Already signed in today';
      mutate((d, m) => {
        const u = d.users[m];
        const consecutive = u.sign.last && dayKey(u.sign.last + DAY) === dayKey(now);
        const days = consecutive ? u.sign.days + 1 : 1;
        const reward = Math.min(S.signMax, S.signBase + days * S.signStep);
        d.users[m] = { ...u, sign: { days, last: now, total: u.sign.total + reward, today: reward } };
        moveCoins(d, m, reward, 'sign_in', `day ${days}`);
      });
      return null;
    },
    placeBet({ room, round, selection, amount }) {
      if (S.maintenance) return 'The game is under maintenance';
      if (!S.rooms[room]?.enabled) return 'This room is closed';
      if (amount < S.minBet) return `Minimum order is ${S.minBet}`;
      if (amount > S.maxBet) return `Maximum order is ${S.maxBet}`;
      if (amount > s.coins) return 'Insufficient balance';
      const bet = { id: uid(), room, period: round.period, endsAt: round.endsAt, selection, amount, status: 'pending', createdAt: Date.now() };
      mutate((d, m) => {
        d.users[m] = { ...d.users[m], bets: [bet, ...d.users[m].bets].slice(0, 1000) };
        moveCoins(d, m, -amount, 'bet', `${room}:${round.period}`);
      });
      return null;
    },
    envelopes() {
      return db.envelopes;
    },
    createEnvelope(amount) {
      if (!(amount >= S.envelopeMin)) return { error: `Minimum ${S.envelopeMin} coins` };
      if (amount > s.coins) return { error: 'Insufficient balance' };
      const code = Math.random().toString(36).slice(2, 10).toUpperCase();
      mutate((d, m) => {
        d.envelopes.unshift({ code, amount, owner: m, createdAt: Date.now(), claimedBy: null });
        moveCoins(d, m, -amount, 'envelope_out', code);
      });
      return { code };
    },
    redeemEnvelope(raw) {
      const code = raw.trim().toUpperCase();
      const g = (db.giftCodes || []).find((x) => x.code === code);
      if (g) {
        if (!g.active) return 'This code is disabled';
        if (g.expiresAt && g.expiresAt < now) return 'This code has expired';
        if (g.used.includes(s.mobile)) return 'You have already used this code';
        if (g.maxUses && g.used.length >= g.maxUses) return 'This code has been fully used';
        mutate((d, m) => {
          d.giftCodes = d.giftCodes.map((x) => (x.code === code ? { ...x, used: [...x.used, m] } : x));
          d.users[m] = { ...d.users[m], redeemed: [{ code, amount: g.amount, at: Date.now() }, ...d.users[m].redeemed] };
          moveCoins(d, m, g.amount, 'gift_code', code);
        });
        return null;
      }
      const e = db.envelopes.find((x) => x.code === code);
      if (!e || e.revoked) return 'Invalid code';
      if (e.claimedBy) return 'This red envelope has already been received';
      if (e.owner === s.mobile) return 'You cannot receive your own red envelope';
      mutate((d, m) => {
        d.envelopes = d.envelopes.map((x) => (x.code === code ? { ...x, claimedBy: m, claimedAt: Date.now() } : x));
        d.users[m] = { ...d.users[m], redeemed: [{ code, amount: e.amount, at: Date.now() }, ...d.users[m].redeemed] };
        moveCoins(d, m, e.amount, 'envelope_in', code);
      });
      return null;
    },
    myInvites() {
      return invites.map((u) => ({ id: u.mobile.slice(-5), phone: u.mobile.replace(/(\d{2})\d{5}(\d{3})/, '$1*****$2'), at: u.createdAt }));
    },
    claimInviteRewards() {},
    // Round results: newest first (Win), today's oldest first (Trend), one period in every room (Search).
    roomHistory(room) {
      return recentRounds(roundAt(now).startsAt + 1, 480).map((r) => ({ period: r.period, n: resultFor(room, r.period) }));
    },
    roomTrend(room) {
      const cur = roundAt(now);
      const out = [];
      for (let k = parseInt(cur.period.slice(8), 10) - 1; k >= 1; k--) {
        const r = roundAt(cur.startsAt - k * ROUND_SEC * 1000 + 1);
        out.push({ period: r.period, n: resultFor(room, r.period) });
      }
      return out;
    },
    async searchPeriod(period) {
      return ROOMS.map((r) => ({ room: r.id, n: resultFor(r.id, period) }));
    },
    spin() {
      if (drawChances <= 0) return { error: 'No draws left today' };
      const roll = Math.random();
      const prize = roll < 0.6 ? 5 + Math.floor(Math.random() * 20) : roll < 0.9 ? 25 + Math.floor(Math.random() * 75) : roll < 0.99 ? 100 + Math.floor(Math.random() * 200) : 500;
      mutate((d, m) => {
        const u = d.users[m];
        d.users[m] = { ...u, draws: [{ prize, at: Date.now() }, ...u.draws].slice(0, 100), drawUsed: { day: dayKey(now), count: drawToday + 1 } };
        moveCoins(d, m, prize, 'luck_draw');
      });
      return { prize };
    },
    addComplaint(c) {
      patchMe((u) => ({ complaints: [{ ...c, id: Date.now(), status: 'wait', createdAt: Date.now() }, ...u.complaints] }));
      return null;
    },
  };

  return api;
}
