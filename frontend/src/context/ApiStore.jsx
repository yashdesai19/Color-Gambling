import { useEffect, useRef, useState } from 'react';
import { auth, errorText } from '../lib/api.js';
import { authApi, betsApi, envelopesApi, meApi, publicApi, READY, rewardsApi, roundsApi, socialApi } from '../lib/endpoints.js';
import { DEFAULT_CONTENT, DEFAULT_SETTINGS, ROOMS, SETTINGS, applySettings, setOverrides } from '../lib/game.js';
import { useRoomSocket, useServerNow } from '../lib/useRoomSocket.js';

/*
 * The player app on the real backend (VITE_DATA=api). Same keys and return values as MockStore.jsx, so pages do
 * not care which one runs. Parts whose endpoints are not READY yet (lib/endpoints.js) show empty data, and their
 * actions return "This feature is not connected yet".
 *
 * Server data is loaded on login and again whenever the tab comes back into view; from Step 7 the WebSocket
 * events (balance, message_new, settings_changed, ...) keep it fresh.
 * Step 6 convention: every response that changes coins carries the new balance as `coins`.
 */

const LIST_SIZE = 100; // pages page through these lists on the client (usePaged)
const NO_DB = { overrides: {}, users: {}, envelopes: [] }; // Win/Trend still read db.overrides until Phase 2
const EMPTY_INBOX = { items: [], unread: 0 };
const EMPTY_INVITES = { items: [], total: 0 };
const EMPTY_REWARDS = { nextBonusAt: null, sign: { days: 0, last: 0, today: 0, total: 0, signedToday: false }, luckDraw: { chances: 0, total: 0, records: [] } };

const EMPTY_PROFILE = {
  id: null, mobile: '', nickname: '', inviteCode: '', coins: 0, totalStaked: 0, createdAt: 0, lastLogin: 0,
  disabled: false, invitedBy: null, bets: [], lastBonus: 0, sign: { days: 0, last: 0, total: 0, today: 0 },
  redeemed: [], draws: [], drawUsed: { day: '', count: 0 }, logins: [], tags: [], seenNotices: [],
};

// GET /api/me -> the profile shape the pages already use.
const fromMe = (me) => ({
  id: me.id,
  mobile: me.mobile,
  nickname: me.nickname ?? '',
  inviteCode: me.inviteCode ?? '',
  coins: me.coins ?? 0,
  totalStaked: me.totalStaked ?? 0,
  createdAt: me.createdAt ?? 0,
  lastLogin: me.lastLoginAt ?? 0,
  lastBonus: me.lastBonusAt ?? 0,
});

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
  const [inbox, setInbox] = useState(EMPTY_INBOX);
  const [notices, setNotices] = useState([]);
  const [complaints, setComplaints] = useState([]);
  const [invites, setInvites] = useState(EMPTY_INVITES);
  const [rewards, setRewards] = useState(EMPTY_REWARDS);
  const [myEnvelopes, setMyEnvelopes] = useState([]);
  const [bets, setBets] = useState([]);
  const [results, setResults] = useState({}); // room -> { history, trend }
  const [resultTick, setResultTick] = useState(0); // bump = reload the watched room's results
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const [content, setContent] = useState(DEFAULT_CONTENT);
  const [publicTick, setPublicTick] = useState(0); // bump = reload settings + content
  const [playerTick, setPlayerTick] = useState(0); // bump = reload the player's own data
  const [room, watchRoom] = useState(null);
  const generation = useRef(0); // answers that arrive after a logout or user switch are dropped

  useEffect(() => auth.onChange(setSession), []);
  const who = session ? session.mobile ?? '' : null; // changes on login/logout, not on token refresh

  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState !== 'visible') return;
      setPublicTick((t) => t + 1);
      setPlayerTick((t) => t + 1);
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, []);

  useEffect(() => {
    publicApi.settings().then(setSettings, () => {});
    publicApi.content().then(setContent, () => {});
  }, [publicTick]);

  useEffect(() => { // a different player (or none): forget the previous one's data at once
    generation.current += 1;
    setProfile(null);
    setInbox(EMPTY_INBOX);
    setNotices([]);
    setComplaints([]);
    setInvites(EMPTY_INVITES);
    setRewards(EMPTY_REWARDS);
    setMyEnvelopes([]);
    setBets([]);
  }, [who]);

  useEffect(() => {
    if (who === null) return;
    const gen = generation.current;
    const load = (call, apply) => call().then((r) => { if (generation.current === gen) apply(r); }, () => {});
    load(meApi.get, (me) => setProfile(fromMe(me)));
    load(() => socialApi.messages({ size: LIST_SIZE }), (p) => setInbox({ items: p.items, unread: p.unread }));
    load(socialApi.notices, setNotices);
    load(() => socialApi.complaints({ size: LIST_SIZE }), (p) => setComplaints(p.items));
    load(() => socialApi.invites({ size: LIST_SIZE }), (p) => setInvites({ items: p.items, total: p.total }));
    load(rewardsApi.summary, setRewards);
    load(() => envelopesApi.mine({ size: LIST_SIZE }), (p) => setMyEnvelopes(p.items));
    load(() => betsApi.list({ size: LIST_SIZE }), (p) => setBets(p.items));
  }, [who, playerTick]);

  const applyCoins = (res) => {
    if (typeof res?.coins === 'number') setProfile((p) => (p ? { ...p, coins: res.coins } : p));
    return res;
  };
  const reloadPlayer = (res) => { setPlayerTick((t) => t + 1); return res; }; // after a claim: fresh timers and lists

  // One socket for the room on screen (Win calls watchRoom); it also carries this player's own events.
  const socket = useRoomSocket(room || ROOMS[0]?.id, {
    enabled: READY.ws,
    onEvent(ev) {
      if (ev.type === 'balance') applyCoins(ev);
      else if (ev.type === 'force_logout') authApi.logout();
      else if (ev.type === 'settings_changed' || ev.type === 'content_changed') setPublicTick((t) => t + 1);
      else if (ev.type === 'message_new' || ev.type === 'notice_new' || ev.type === 'bet_settled') setPlayerTick((t) => t + 1);
      else if (ev.type === 'result' || ev.type === 'round_void') setResultTick((t) => t + 1);
    },
  });

  const shownRoom = room || ROOMS[0]?.id;
  useEffect(() => { // finished rounds of the room on screen: on entering it and after every result
    if (!shownRoom) return undefined;
    let live = true;
    const toRows = (list) => list.filter((r) => r.result !== null && r.result !== undefined).map((r) => ({ period: r.period, n: r.result }));
    Promise.all([roundsApi.history(shownRoom, { size: LIST_SIZE }), roundsApi.trend(shownRoom)]).then(([h, t]) => {
      if (live) setResults((all) => ({ ...all, [shownRoom]: { history: toRows(h.items), trend: toRows(t) } }));
    }, () => {});
    return () => { live = false; };
  }, [shownRoom, resultTick]);

  setOverrides({});
  applySettings(settings);

  const s = { ...EMPTY_PROFILE, mobile: session?.mobile ?? '', ...(profile || {}) };
  const user = session ? { mobile: s.mobile } : null;
  const sign = { days: rewards.sign.days, last: rewards.sign.last ?? 0, today: rewards.sign.today, total: rewards.sign.total };

  const api = {
    ...s,
    mode: 'api',
    user,
    db: NO_DB,
    setDb() {},
    now,
    socket,
    watchRoom,
    sign,
    signedToday: rewards.sign.signedToday,
    drawChances: rewards.luckDraw.chances,
    draws: rewards.luckDraw.records,
    notices,
    popup: user ? notices.find((n) => n.type === 'popup' && !n.seen) ?? null : null,
    inbox: inbox.items,
    unread: inbox.unread,
    complaints,
    inviteCount: invites.total,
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
    changePassword: (oldPassword, newPassword) => ok(meApi.changePassword(oldPassword, newPassword).then((pair) => {
      if (pair?.accessToken) auth.set(pair); // the server ended the other sessions and sent a pair for this device
    })),
    setNickname: (nickname) => ok(meApi.setNickname(nickname).then((me) => setProfile(fromMe(me)))),

    readMessage(id) {
      if (!inbox.items.some((m) => m.id === id && !m.read)) return;
      setInbox((box) => ({ items: box.items.map((m) => (m.id === id ? { ...m, read: true } : m)), unread: Math.max(0, box.unread - 1) }));
      socialApi.readMessage(id).catch(() => setPlayerTick((t) => t + 1)); // resync if it did not stick
    },
    seeNotice(id) {
      setNotices((list) => list.map((n) => (n.id === id ? { ...n, seen: true } : n)));
      socialApi.seeNotice(id).catch(() => {});
    },
    addComplaint: (c) => ok(socialApi.addComplaint(c).then((created) => setComplaints((list) => [created, ...list]))),
    myInvites: () => invites.items,
    claimInviteRewards() {},
    bets,
    roomHistory: (r) => results[r]?.history ?? [],
    roomTrend: (r) => results[r]?.trend ?? [],
    searchPeriod: (period) => roundsApi.search(period).then((list) => list.filter((x) => x.result !== null).map((x) => ({ room: x.room, n: x.result })), () => []),

    bonusReadyIn: () => (rewards.nextBonusAt ? Math.max(0, rewards.nextBonusAt - now) : 0),
    claimBonus: () => ok(rewardsApi.claimDaily().then(applyCoins).then(reloadPlayer)),
    signIn: () => ok(rewardsApi.signIn().then(applyCoins).then(reloadPlayer)),
    spin: () => rewardsApi.spin().then((r) => ({ prize: reloadPlayer(applyCoins(r)).prize }), (e) => ({ error: errorText(e) })),

    placeBet: ({ room: r, round, selection, amount }) => ok(betsApi.place({ room: r, period: round.period, selection, amount }).then((res) => {
      applyCoins(res);
      setBets((list) => [res.bet, ...list]);
    })),

    // Shape the RedEnvelope page already reads: owner, claimedBy (****1234), revoked.
    envelopes: () => myEnvelopes.map((e) => ({ ...e, owner: s.mobile, revoked: e.status === 'revoked' })),
    createEnvelope: (amount, password) => envelopesApi.create(amount, password).then((r) => ({ code: reloadPlayer(applyCoins(r)).code }), (e) => ({ error: errorText(e) })),
    redeemEnvelope: (code) => ok(envelopesApi.redeem(code).then(applyCoins).then(reloadPlayer)),
  };

  return api;
}
