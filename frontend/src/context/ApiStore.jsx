import { useEffect, useState } from 'react';
import { auth, errorText } from '../lib/api.js';
import { authApi, betsApi, envelopesApi, meApi, publicApi, READY, rewardsApi, socialApi } from '../lib/endpoints.js';
import { DEFAULT_CONTENT, DEFAULT_SETTINGS, ROOMS, SETTINGS, applySettings, setOverrides } from '../lib/game.js';
import { useRoomSocket, useServerNow } from '../lib/useRoomSocket.js';

/*
 * The player app on the real backend (VITE_DATA=api). Same keys and return values as MockStore.jsx, so pages do
 * not care which one runs. Parts whose endpoints are not READY yet (lib/endpoints.js) show empty data, and their
 * actions return "This feature is not connected yet".
 *
 * Planned Step 6 convention: every response that changes coins carries the new balance as `coins`.
 */

const DAY = 86400000;
const istDay = (t) => new Date(t + 5.5 * 3600000).toISOString().slice(0, 10);
const NO_DB = { overrides: {}, users: {}, envelopes: [] }; // Win/Trend still read db.overrides until Phase 2

const EMPTY_PROFILE = {
  mobile: '', nickname: '', coins: 0, createdAt: 0, lastLogin: 0, disabled: false, invitedBy: null,
  bets: [], lastBonus: 0, sign: { days: 0, last: 0, total: 0, today: 0 },
  redeemed: [], complaints: [], draws: [], drawUsed: { day: '', count: 0 }, logins: [], tags: [], seenNotices: [],
};

// GET /api/me -> the profile shape the pages already use (planned Step 6 response).
function fromMe(me) {
  return {
    mobile: me.mobile,
    nickname: me.nickname ?? '',
    coins: me.coins ?? 0,
    createdAt: me.createdAt ?? 0,
    lastLogin: me.lastLoginAt ?? 0,
    lastBonus: me.lastBonusAt ?? 0,
    sign: me.sign ?? EMPTY_PROFILE.sign,
    drawChances: me.drawChances ?? 0,
  };
}

/** Run an API call; null on success, otherwise the message to show (same contract as the mock actions). */
const ok = async (promise) => {
  try {
    await promise;
    return null;
  } catch (e) {
    return errorText(e);
  }
};

export function useApiStore() {
  const now = useServerNow();
  const [session, setSession] = useState(auth.get);
  const [profile, setProfile] = useState(null);
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const [content, setContent] = useState(DEFAULT_CONTENT);
  const [settingsVersion, setSettingsVersion] = useState(0);
  const [room, watchRoom] = useState(null);

  useEffect(() => auth.onChange(setSession), []);
  const who = session ? session.mobile ?? '' : null; // changes on login/logout, not on token refresh

  useEffect(() => {
    setProfile(null);
    if (who === null || !READY.me) return;
    meApi.get().then((me) => setProfile(fromMe(me)), () => {});
  }, [who]);

  useEffect(() => {
    if (!READY.settings) return;
    publicApi.settings().then(setSettings, () => {});
    publicApi.content().then(setContent, () => {});
  }, [settingsVersion]);

  const applyCoins = (res) => {
    if (typeof res?.coins === 'number') setProfile((p) => (p ? { ...p, coins: res.coins } : p));
    return res;
  };

  // One socket for the room on screen (Win calls watchRoom); it also carries this player's own events.
  const socket = useRoomSocket(room || ROOMS[0]?.id, {
    enabled: READY.ws,
    onEvent(ev) {
      if (ev.type === 'balance') applyCoins(ev);
      else if (ev.type === 'force_logout') authApi.logout();
      else if (ev.type === 'settings_changed') setSettingsVersion((v) => v + 1);
      // bet_settled, message_new, notice_new: Phase 2 reloads the lists they change.
    },
  });

  setOverrides({});
  applySettings(settings);

  const s = { ...EMPTY_PROFILE, mobile: session?.mobile ?? '', ...(profile || {}) };
  const user = session ? { mobile: s.mobile } : null;
  const signedToday = !!s.sign.last && istDay(s.sign.last) === istDay(now);

  const api = {
    ...s,
    mode: 'api',
    user,
    db: NO_DB,
    setDb() {},
    now,
    socket,
    watchRoom,
    signedToday,
    drawChances: profile?.drawChances ?? 0,
    notices: [],
    popup: null,
    inbox: [],
    unread: 0,
    content: { ...DEFAULT_CONTENT, ...content },
    settings: SETTINGS,

    sendOtp: (mobile, purpose) => ok(authApi.sendOtp(mobile, purpose)),
    login: (mobile, password) => ok(authApi.login(mobile, password)),
    register: (mobile, invite, password, otp) => ok(authApi.register({ mobile, password, otp, inviteCode: (invite || '').trim() })),
    resetPassword: (mobile, otp, newPassword) => ok((async () => {
      await authApi.forgot(mobile, otp, newPassword);
      await authApi.login(mobile, newPassword);
    })()),
    logout: () => authApi.logout(),
    changePassword: (oldPassword, newPassword) => ok(meApi.changePassword(oldPassword, newPassword)),
    setNickname: (nickname) => ok(meApi.setNickname(nickname).then((me) => setProfile(fromMe(me)))),

    seeNotice(id) { socialApi.seeNotice(id).catch(() => {}); },
    readMessage(id) { socialApi.readMessage(id).catch(() => {}); },
    addComplaint: (c) => ok(socialApi.addComplaint(c)),
    myInvites: () => [],
    claimInviteRewards() {},

    bonusReadyIn: () => (s.lastBonus ? Math.max(0, s.lastBonus + DAY - now) : 0),
    claimBonus: () => ok(rewardsApi.claimDaily().then(applyCoins)),
    signIn: () => ok(rewardsApi.signIn().then(applyCoins)),
    spin: () => rewardsApi.spin().then((r) => ({ prize: applyCoins(r).prize }), (e) => ({ error: errorText(e) })),

    placeBet: ({ room: r, round, selection, amount }) => ok(betsApi.place({ room: r, period: round.period, selection, amount }).then(applyCoins)),

    envelopes: () => [],
    createEnvelope: (amount, password) => envelopesApi.create(amount, password).then((r) => ({ code: applyCoins(r).code }), (e) => ({ error: errorText(e) })),
    redeemEnvelope: (code) => ok(envelopesApi.redeem(code).then(applyCoins)),
  };

  return api;
}
