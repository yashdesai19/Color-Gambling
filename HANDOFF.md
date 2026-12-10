# ColorRush — handoff for Claude Code (VS Code)

> **Work is split across two chats (core + admin / player). Read `WORKSPLIT.md` before changing anything.**

## What this is
Mobile-first colour prediction game played with **free virtual coins only** (no recharge, no withdraw,
no real money, no multi-level commission) + a web admin panel. Frontend is complete; backend is next.

## Where things are
- This zip = latest frontend source (`src/`, `index.html`). Replace `frontend/src` in
  `D:\Learning\Color Gambling\frontend` with it (keep `package.json`, `vite.config.js`, `node_modules`).
- `src/shim/router.jsx` is only for the cloud preview build. In the Vite project, use the real
  `react-router-dom` (already in package.json) — **HashRouter** keeps the same URLs (`#/win`, `#/admin`).
  In `main.jsx`: `import { HashRouter as BrowserRouter } from 'react-router-dom'`.
- Live preview (mock data, one browser): https://claude.ai/artifact/6R9eWMZGW1kZsADWgznZ4y
- Admin: Home → Admin button, login `admin` / `admin123`.

## Frontend status (done)
Player: Login, Register (OTP mock), Forgot, Home (CMS text), Win (4 rooms, 3-min rounds, lock last 30s,
bet bottom-sheet), Trend (big road, Rd.3–8, stats), Orders (all/pending/win/lose/refund), Search by period,
My (sign-in streak, VIP, notices bell, messages inbox, nickname), Promotion (invite code/link),
Red Envelope + gift codes, Luck Draw, Complaints, Security, About.
Admin (19 sections): Dashboard, Users (bulk, VIP, tags, logins, detail tabs), Bets (refund), Rounds
(live exposure, force result TEST ONLY, void round, history), Ledger, Reports, Alerts (+ ledger
reconciliation), Gift Codes, Red Envelopes, Referrals, Luck Draw, Complaints, Messages, Notices
(bell/popup, schedule), Content (CMS), Settings (fee, lock, min/max, multipliers, rewards, VIP, rooms,
maintenance), Admins (roles: super/manager/support/viewer), Audit Log, Tools.

## Data model (mock in localStorage `colorrush_db_v3`, see src/context/AppState.jsx)
users{mobile: profile, coins, bets[], sign, draws, complaints, logins, tags, seenNotices}, ledger[],
envelopes[], giftCodes[], messages[], notices[], overrides{room:{period:n}}, settings{}, content{},
admins[], audit[]. Every coin change goes through moveCoins() → ledger row.

## Game rules (src/lib/game.js)
Period = IST YYYYMMDD + round 001–480. 1,3,7,9 green · 2,4,6,8 red · 0 red+violet · 5 green+violet.
Payout on (stake × (1−fee)): colour ×2 (×1.5 on 0/5), violet ×4.5, number ×9. All editable in settings.

## Backend plan (next)
FastAPI + PostgreSQL + Redis + WebSocket, Docker Compose.
1. Auth: register/login/JWT, OTP (mock in dev), bcrypt; admin accounts + roles, hashed passwords.
2. Round engine per room: provably fair result = HMAC_SHA256(server_seed, period) % 10,
   publish sha256(server_seed) at round start, reveal seed after. Result override ONLY in dev env.
3. Wallet: atomic `UPDATE wallets SET balance = balance - :amt WHERE user_id = :id AND balance >= :amt`,
   append-only ledger table; settlement in one transaction per round.
4. WebSocket /ws/{room}: tick, round_closed, result.
5. APIs mirroring AppState actions; admin APIs mirroring each admin section; server-side pagination.
6. Replace AppState mock calls with API calls; keep the same component props.
7. Tests: settlement maths, double-spend race, auth, reconciliation.
