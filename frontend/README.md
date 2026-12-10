# ColorRush — Frontend

React + Vite frontend for the colour prediction game (virtual coins only).

## Run
```
npm install
npm run dev
```
Open http://localhost:5173

## Notes
- Until the FastAPI backend exists, `src/lib/game.js` runs a **mock** round engine in the browser
  (3-min rounds, IST period IDs, deterministic mock results) and `src/context/AppState.jsx`
  keeps user/coins/bets in localStorage. Login is a mock — no credentials are verified or stored.
- Colours: Teal (1,3,7,9), Amber (2,4,6,8), Indigo (0 & 5 split). Edit `COLORS` / CSS vars to rebrand.
- Rooms: Sky, Ember, Ocean, Nova — edit `ROOMS` in `game.js`.
- Payouts: colour ×2 (×1.5 on 0/5), Indigo ×4.5, number ×9, 2% fee.

## Backend swap points
- `mockResult()` → `GET /rooms/{room}/history` + WebSocket `result` events
- `placeBet()` → `POST /bets`; `claimBonus()` → `POST /wallet/daily-bonus`
- `login/register` → `POST /auth/login`, `/auth/register` (JWT)

## Admin / Test panel
Open http://localhost:5173/admin — default PIN `admin123` (override with `VITE_ADMIN_PIN` in `.env.local`).
- **Dashboard** – users, coins in circulation, bets/stake/payout today, house result
- **Users** – search, add/remove test coins (with reason), quick top-ups, disable/enable, reset user, bet history
- **Rounds** – live bets per room for the current period; force the result of the current/next period (TEST ONLY)
- **Ledger** – every coin movement (bonus, bet, payout, envelope, admin_adjust…), filters, CSV export
- **Complaints** – reply and mark tickets completed
- **Tools** – seed test users, simulate random bets, settle now, clear forced results, export/wipe test DB

The mock DB lives in localStorage (`colorrush_db_v3`) and syncs between tabs, so you can keep the
admin panel in one tab and play in another. Backend mapping (to build next):
`GET /admin/stats`, `GET/PATCH /admin/users/:id`, `POST /admin/users/:id/coins`, `GET /admin/rounds/live`,
`PUT /admin/rounds/:room/:period/override` (dev env only), `GET /admin/ledger`, `PATCH /admin/complaints/:id`.
