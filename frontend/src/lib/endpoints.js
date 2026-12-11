// One function per backend endpoint. The ApiStore (context/ApiStore.jsx) calls only these.
//
// READY says which parts the backend already serves (WORKSPLIT.md status table). A call to a part that is not
// ready rejects with ApiError NOT_READY, without touching the network. Flip a flag when its step is done.
// /api/auth/*, /api/settings and /api/content are Chat 1's contract; every other path here is Chat 2's
// planned Step 6 API and may still change while Step 6 is built.

import { api, ApiError, auth } from './api.js';

export const READY = {
  auth: true, //       Step 2 (Chat 1)
  settings: true, //   Step 3 (Chat 1): GET /api/settings, GET /api/content
  me: true, //         Step 6a: profile, nickname, password
  social: true, //     Step 6a: messages, notices, complaints, invites
  rewards: true, //    Step 6b: daily bonus, sign-in, luck draw
  envelopes: true, //  Step 6b: red envelopes, gift codes
  bets: false, //      Step 6 after Step 5: bets, orders
  rounds: false, //    Step 6 after Step 5: current round, history, trend, search
  ws: true, //         Step 7: /ws/{room}
};

const notReady = () => Promise.reject(new ApiError(0, 'NOT_READY', 'This feature is not connected yet'));
const gate = (flag, fn) => (...args) => (READY[flag] ? fn(...args) : notReady());
const NO_AUTH = { auth: false };
const room$ = (room) => encodeURIComponent(room);

// ---- Auth (Chat 1, Step 2). Tokens are stored here so every caller gets the same behaviour.
export const authApi = {
  sendOtp: gate('auth', (mobile, purpose) => api.post('/api/auth/otp/send', { mobile, purpose }, NO_AUTH)),
  login: gate('auth', async (mobile, password) => {
    auth.set(await api.post('/api/auth/login', { mobile, password }, NO_AUTH), { mobile });
  }),
  register: gate('auth', async ({ mobile, password, otp, inviteCode }) => {
    const body = { mobile, password, otp, ...(inviteCode ? { inviteCode } : {}) };
    auth.set(await api.post('/api/auth/register', body, NO_AUTH), { mobile });
  }),
  forgot: gate('auth', (mobile, otp, newPassword) => api.post('/api/auth/forgot', { mobile, otp, newPassword }, NO_AUTH)),
  /** Always logs out locally, even if the server cannot be reached. */
  async logout() {
    const refreshToken = auth.get()?.refreshToken;
    auth.clear('logout');
    if (refreshToken && READY.auth) await api.post('/api/auth/logout', { refreshToken }, NO_AUTH).catch(() => {});
  },
};

// ---- Public settings and CMS text (Chat 1, Step 3)
export const publicApi = {
  settings: gate('settings', () => api.get('/api/settings', NO_AUTH)),
  content: gate('settings', () => api.get('/api/content', NO_AUTH)),
};

// ---- Player (Chat 2, Step 6)
export const meApi = {
  get: gate('me', () => api.get('/api/me')),
  setNickname: gate('me', (nickname) => api.patch('/api/me', { nickname })),
  /** 204 today; once change request 1 lands, 200 with a new token pair (other sessions end). */
  changePassword: gate('me', (oldPassword, newPassword) => api.post('/api/me/password', { oldPassword, newPassword })),
};

export const socialApi = {
  /** { items, total, page, size, unread } */
  messages: gate('social', (q) => api.get('/api/messages', { query: q })),
  readMessage: gate('social', (id) => api.post(`/api/messages/${id}/read`)),
  notices: gate('social', () => api.get('/api/notices')),
  seeNotice: gate('social', (id) => api.post(`/api/notices/${id}/seen`)),
  complaints: gate('social', (q) => api.get('/api/complaints', { query: q })),
  addComplaint: gate('social', ({ type, outId, whatsapp, description }) => api.post('/api/complaints', { type, outId, whatsapp, description })),
  invites: gate('social', (q) => api.get('/api/invites', { query: q })),
};

export const rewardsApi = {
  claimDaily: gate('rewards', () => api.post('/api/rewards/daily')),
  signIn: gate('rewards', () => api.post('/api/rewards/sign-in')),
  /** { nextBonusAt, sign: {days, last, today, total, signedToday}, luckDraw: {chances, total, records} } */
  summary: gate('rewards', () => api.get('/api/rewards')),
  spin: gate('rewards', () => api.post('/api/rewards/luck-draw/spin')),
};

export const envelopesApi = {
  mine: gate('envelopes', (q) => api.get('/api/envelopes', { query: q })),
  create: gate('envelopes', (amount, password) => api.post('/api/envelopes', { amount, password })),
  /** Red envelope code or admin gift code. */
  redeem: gate('envelopes', (code) => api.post('/api/redeem', { code: code.trim().toUpperCase() })),
};

export const betsApi = {
  place: gate('bets', ({ room, period, selection, amount }) => api.post('/api/bets', { room, period, selection, amount })),
  list: gate('bets', ({ status, room, page = 1, size = 25 } = {}) => api.get('/api/bets', { query: { status, room, page, size } })),
};

export const roundsApi = {
  current: gate('rounds', (room) => api.get(`/api/rooms/${room$(room)}/round`, NO_AUTH)),
  history: gate('rounds', (room, { page = 1, size = 10 } = {}) => api.get(`/api/rooms/${room$(room)}/history`, { ...NO_AUTH, query: { page, size } })),
  trend: gate('rounds', (room) => api.get(`/api/rooms/${room$(room)}/trend`, NO_AUTH)),
  search: gate('rounds', (period) => api.get('/api/results', { ...NO_AUTH, query: { period } })),
};
