# WORKSPLIT: two chats, one codebase

ColorRush is built by two Claude chats working **at the same time in this folder**.
This file is the contract between them. Read it before changing anything, and keep it current.

| | Chat 1: Core + Admin | Chat 2: Player |
|---|---|---|
| Builds | backend core (auth, settings, ledger, round engine), admin APIs, admin panel | player APIs, WebSocket, player frontend |
| Started from | the original brief (Step 1 done there) | `CHAT2_PROMPT.md` |

The user passes messages between the chats. Anything one chat needs from the other goes under
**Change requests** at the end of this file.

## Hard rules (both chats, never break)

- Coins are virtual. No recharge/deposit, no withdrawal, no bank cards, no payment gateways,
  no multi-level commission, no fake winner tickers.
- Force result ("override") exists only when `ENV=dev`. It must be impossible in production.
- Every coin change goes through `ledger.move_coins()` inside a DB transaction. Nothing else writes
  `wallets.balance`. Balances never go negative; no double-spend.

## Plan and status

```
            CHAT 1 (core + admin)                    CHAT 2 (player)
Phase 1   Steps 2-5: auth, settings,            Frontend groundwork: API client,
          ledger, round engine                  JWT storage, WebSocket hook, Vite proxy
               | each finished step unlocks player APIs  ------------>
Phase 2   Step 8 admin APIs                      Step 6 player APIs + Step 7 WebSocket
          Step 9b admin panel -> admin API       Step 9a player pages -> API
               +------------ Step 10: joint test run ----------+
```

| Step | What | Owner | Status | Unlocks for Chat 2 |
|---|---|---|---|---|
| 1 | Setup: Docker, DB, Alembic, health, tests | Chat 1 | done | |
| 2 | Auth: player + admin login, JWT, mock OTP, admin roles | Chat 1 | **done** | `/me`, nickname, password change, inbox, notices, complaints, invite list |
| 3 | Settings + content (Redis cache), `GET /api/settings`, `GET /api/content`, period helpers | Chat 1 | **done** | settings-based checks, IST-day features |
| 4 | Wallet + ledger, register/invite bonuses, reconciliation | Chat 1 | **done** | daily bonus, sign-in, luck draw, red envelopes, gift-code redeem |
| 5 | Round engine: provably fair rounds, scheduler, `place_bet`, settlement, events, verify | Chat 1 | **done** | bets, orders, round current/history/trend/search, WebSocket |
| 6 | Player APIs | Chat 2 | **done** (6a profile, inbox, complaints, invites; 6b rewards, envelopes, gift codes; 6c bets, orders, rounds) | |
| 7 | WebSocket `/ws/{room}` | Chat 2 | **done** | |
| 8 | Admin APIs | Chat 1 | **done** | |
| 9a | Player frontend on the API | Chat 2 | **done**: every player page runs on the API with `VITE_DATA=api` (mock stays the default) | |
| 9b | Admin frontend on the admin API | Chat 1 | **done** | |
| 10 | Tests: each chat for its own area, then one joint run | both | **done**: Chat 2 cross-chat tests + joint run in the admin slot (see log) | |

Chat 1 updates this table after each step.

## File ownership

Edit only your own files. Need a change somewhere else? Add a change request.

### Backend (`backend/`)

| Chat 1 | Chat 2 |
|---|---|
| `app/main.py`, `app/core/**`, `app/models/**`, `alembic/**` | `app/api/player/**` (REST and WebSocket) |
| `app/api/health.py`, `deps.py`, `auth.py`, `public.py`, `app/api/admin/**` | `app/services/player/**` |
| `app/services/*.py` (ledger, game, fairness, rounds, bets, scheduler, settings, otp, events), `app/services/admin/**` | `app/schemas/player/**` |
| `app/schemas/common.py`, `auth.py`, `settings.py`, `app/schemas/admin/**`, `app/permissions.py` | `tests/player/**` |
| `tests/conftest.py`, `tests/factories.py`, `tests/core/**`, `tests/admin/**` | |
| `pyproject.toml`, `Dockerfile`, `docker-compose*.yml`, `docker/**`, `.env.example`, `Makefile`, `README.md` | |

`app/api/player/__init__.py` explains how to add player routers. `main.py` already mounts them, so Chat 2 never edits `main.py`.

### Frontend (`frontend/`)

| Chat 1 | Chat 2 |
|---|---|
| `src/pages/Admin.jsx`, `src/admin/**` (including `src/admin/legacy/`), `src/admin.css` | everything else: `src/main.jsx`, `src/App.jsx`, `src/context/**`, `src/lib/**`, `src/components/**`, the other `src/pages/**`, `src/styles.css`, `index.html`, `vite.config.js`, `package.json` |

- `main.jsx` mounts `#/admin` -> `src/admin/AdminApp.jsx` **outside** the player `AppProvider`. Keep that route as it is.
- The admin panel talks only to `/api/admin/*` (`src/admin/api.js`); the legacy mock copy is gone. Player code never
  imports from `src/admin/`.
- The admin login screen uses these global classes from `styles.css`: `app-admin`, `logo`, `muted`, `error`. Keep them.
- Tokens: player in `localStorage["cr_player_auth"]` (Chat 2), admin in `sessionStorage["cr_admin_auth"]` (Chat 1).
- Chat 2 adds the Vite proxy (`/api` and `/ws` -> `http://localhost:8010`). The admin panel uses the same proxy.

### Shared files

`WORKSPLIT.md`, `HANDOFF.md`, root `.gitignore` and `.gitattributes`: either chat may add to them or update its own rows.
Don't rewrite the other chat's parts.

## Git (same folder, same branch `main`)

- Commit only your own files, with explicit paths: `git add backend/app/api/player frontend/src/pages/Win.jsx`.
- Never run `git add -A`, `git add .`, `git commit -a`, `git checkout -- <path>`, `git restore`, `git reset --hard`,
  `git stash` or `git clean`: they touch the other chat's uncommitted work.
- Commit after each finished step, when tests pass. Message prefix: `core:` or `admin:` (Chat 1), `player:` (Chat 2).
- Don't push unless the user asks.

## Database and migrations

- Only Chat 1 changes `app/models/` or creates Alembic migrations. Chat 2 asks with a change request.
- All 23 tables already exist (initial migration); their columns are in `app/models/`.
- After a new migration, Chat 1 runs `docker compose exec api alembic upgrade head` for the dev database.
  Tests migrate their own database automatically.

## Tests (separate databases, so the chats never wipe each other)

| | Chat 1 | Chat 2 |
|---|---|---|
| Slot | `admin` (default) | `player` |
| Test database / Redis db | `colorrush_test` / 1 | `colorrush_test_player` / 2 |
| PowerShell | `.venv\Scripts\python -m pytest -q` | `$env:TEST_SLOT='player'; .venv\Scripts\python -m pytest -q` |
| Git Bash | `.venv/Scripts/python -m pytest -q` | `TEST_SLOT=player .venv/Scripts/python -m pytest -q` |

Helpers: `tests/factories.py` (`register`, `login`, `new_mobile`, `create_admin`, `admin_login`) and two probe routes on
the test app, `GET /__test__/whoami` (player token) and `GET /__test__/admin-whoami` (admin token).
Tests that change settings or content must use the `restore_settings` fixture: afterwards the defaults are back.
Coins in tests: `await give_coins(mobile_or_id, amount)` (real ledger, `admin_adjust`), `await balance_of(...)`,
`await user_id_of(mobile)`. New players start with the register bonus (1000), so compare with `balance_of` first.

Run from `backend/`. Each run resets only its own slot's database, so never run in the other chat's slot. Both chats may run the whole suite; put new tests in your own
folder. Lint: `.venv/Scripts/ruff check app tests`.

## Dev environment (shared)

| Service | Where | Notes |
|---|---|---|
| Postgres | `localhost:5442` | dev database `colorrush` is shared: don't wipe it |
| Redis | `localhost:6390` | db 0 = app (shared) |
| API | http://localhost:8010, docs at `/api/docs` | `docker compose up -d` in `backend/`. Code is mounted and reloads on save; rebuild (`docker compose up -d --build`) only after `pyproject.toml` changes |
| Frontend | http://localhost:5173 | `npm run dev` in `frontend/` |

Ports 5433, 6380 and 8000 belong to another project on this machine.

## API conventions (both chats)

- **Paths:** REST under `/api`, admin under `/api/admin`, WebSocket at `/ws/{room}`.
  Chat 1 owns `/api/auth/*`, `/api/admin/*`, `/api/health`, `/api/settings`, `/api/content`, `/api/rounds/verify`.
  Chat 2 owns every other `/api/*` path and `/ws/*`.
- **JSON keys:** camelCase, using the names the frontend already uses (`coins`, `createdAt`, `lockSec`, `minBet`).
  Every model inherits `app.schemas.common.ApiModel`.
- **Timestamps:** integer epoch milliseconds, UTC (`EpochMs`), like `Date.now()`.
- **Coins:** JSON numbers with at most 2 decimals (`Coins`; `PositiveCoins` for request amounts). The server does all
  maths in `Decimal`, never float.
- **Selection:** `"teal"` (green), `"amber"` (red), `"indigo"` (violet), or an integer `0`-`9`.
- **Period:** string `"YYYYMMDDNNN"` (IST day + round 001-480).
- **Errors:** HTTP status + `{"error": {"code": "INSUFFICIENT_BALANCE", "message": "Insufficient balance", "details": {}}}`.
  Raise `AppError` or a subclass from `app.core.errors`. `message` is plain English the frontend shows as is.
  Common codes: `VALIDATION_ERROR` 422, `UNAUTHORIZED` 401, `TOKEN_EXPIRED` 401, `FORBIDDEN` 403, `ACCOUNT_DISABLED` 403,
  `NOT_FOUND` 404, `CONFLICT` 409, `RATE_LIMITED` 429, `MAINTENANCE` 503, `INSUFFICIENT_BALANCE` 400, `BET_LIMIT` 400,
  `ROOM_CLOSED` 409, `BETTING_LOCKED` 409, `ALREADY_CLAIMED` 409.
  Auth: `INVALID_CREDENTIALS` 401, `INVALID_OTP` 400, `ALREADY_REGISTERED` 409, `NOT_REGISTERED` 404,
  `INVALID_INVITE_CODE` 400, `OTP_UNAVAILABLE` 503. A 429 carries `details.retryAfter` (seconds).
- **Lists:** `?page=1&size=25` (size 1-100) -> `{"items": [...], "total": 123, "page": 1, "size": 25}`
  (`Page[T]`, `PageParams`). Admin tables also take `?sort=createdAt&dir=desc`.
- **Auth:** header `Authorization: Bearer <accessToken>`. Access token 15 min, refresh token 30 days. Every refresh returns
  a new pair and invalidates the old refresh token; reusing an old one logs the user out everywhere. On `401 TOKEN_EXPIRED`,
  refresh once and retry. Player and admin tokens are not interchangeable. WebSocket: `/ws/{room}?token=<accessToken>` (optional).
  **Refresh one call at a time** (share one in-flight promise): if two refreshes send the same refresh token, the second
  counts as reuse and logs the user out everywhere. Logout ends the refresh token; the access token still works until it
  expires (at most 15 min), so the frontend must drop it.

### Auth endpoints (Chat 1, Step 2: done)

| Method + path | Body | Response |
|---|---|---|
| `POST /api/auth/otp/send` | `{mobile, purpose: "register" or "forgot"}` | 204. Dev: nothing is sent and any 4-6 digit code passes |
| `POST /api/auth/register` | `{mobile, password, otp, inviteCode?}` | 201 tokens |
| `POST /api/auth/login` | `{mobile, password}` | 200 tokens |
| `POST /api/auth/forgot` | `{mobile, otp, newPassword}` | 204 |
| `POST /api/auth/refresh` | `{refreshToken}` | 200 tokens |
| `POST /api/auth/logout` | `{refreshToken}` | 204 (ends this login only) |
| `POST /api/admin/auth/login` | `{username, password}` | 200 tokens (admin refresh lasts 12 h) |
| `POST /api/admin/auth/refresh`, `/logout` | `{refreshToken}` | as for players |
| `GET /api/admin/me` | | `{id, username, role, roleLabel, sections, write}` |

Tokens: `{"accessToken": "...", "refreshToken": "...", "expiresIn": 900}`. Mobile is 10 digits; password at least 6 characters.
After login or register the frontend calls `GET /api/me` (Chat 2).

Limits: OTP send 1 per minute and 5 per hour per mobile; 10 failed logins per mobile in 15 min (admins: 5 per username
and IP), then 429. Wrong mobile and wrong password give the same `INVALID_CREDENTIALS` error. Disabled accounts get
403 `ACCOUNT_DISABLED`, also on requests with a token issued before they were disabled.

### Settings and content endpoints (Chat 1, Step 3: done)

| Method + path | Who | Notes |
|---|---|---|
| `GET /api/settings` | public | `fee, lockSec, dailyBonus, inviteBonus, signBase, signStep, signMax, freeDraws, drawPerBets, minBet, maxBet,
  envelopeMin, multColor, multColorHalf, multViolet, multNumber, maintenance, vipLevels, rooms{sky,ember,ocean,nova: {name, enabled}},
  roundSec, roundsPerDay`. Same keys and defaults as `game.js` |
| `GET /api/content` | public | `welcomeTitle, welcomeSub, bannerTitle, bannerSub, howToExtra, privacy, risk, support` |
| `GET`/`PUT /api/admin/settings` | Settings section (super) | PUT sends only what changes; `rooms` may be partial. Response `{settings, defaults, rtp}` |
| `GET`/`PUT /api/admin/content` | Content section (super, manager) | PUT sends only what changes. Response `{content, defaults}` |

A save publishes `settings_changed` or `content_changed` on the all-users channel; clients then re-fetch.

### Player endpoints (Chat 2, Step 6a: done)

All need a player token. Lists are `Page`s with `?page&size`.

| Method + path | Body / query | Response and notes |
|---|---|---|
| `GET /api/me` | | `{id, mobile, nickname, inviteCode, coins, totalStaked, createdAt, lastLoginAt, lastBonusAt}` |
| `PATCH /api/me` | `{nickname}` | profile. Trimmed, at most 20 printable characters, `""` allowed |
| `POST /api/me/password` | `{oldPassword, newPassword}` | 200 new token pair; every other session ends (CR-1). Wrong current password: 400 `WRONG_PASSWORD`, 5 per 15 min then 429; same as before: 400 `SAME_PASSWORD` |
| `GET /api/messages` | | `Page` of `{id, title, body, at, read}` plus `unread`. Visible: audience `all`, or `list` with a `message_recipients` row |
| `POST /api/messages/{id}/read` | | 204, repeatable; 404 if the message is not for this player |
| `GET /api/notices` | | `[{id, type, title, body, at, seen}]`: active now (`active`, between `startAt` and `endAt`), newest first, at most 50 |
| `POST /api/notices/{id}/seen` | | 204, repeatable |
| `GET /api/complaints` | `?status=wait` or `completed` | `Page` of `{id, type, outId, whatsapp, description, status, reply, createdAt, repliedAt}` |
| `POST /api/complaints` | `{type, outId?, whatsapp?, description}` | 201. `type`: `Suggestion`, `Order issue`, `Account issue`, `Other`; 5 per hour |
| `GET /api/invites` | | `Page` of `{id, phone, at}`, phone masked as `98*****210`; `total` = people invited |
| `GET /api/rewards` | | `{nextBonusAt, sign: {days, last, today, total, signedToday}, luckDraw: {chances, total, records[{prize, at}]}}` |
| `POST /api/rewards/daily` | | `{amount, coins}`; before 24 h: 409 `ALREADY_CLAIMED`, `details.nextAt`. Uses `users.last_bonus_at` (conditional update) |
| `POST /api/rewards/sign-in` | | `{amount, coins, days}`; once per IST day (409 after), reward `min(signMax, signBase + days*signStep)` |
| `POST /api/rewards/luck-draw/spin` | | `{prize, amount, coins}`; chances `freeDraws + betsToday // drawPerBets - drawsToday` |
| `GET`/`POST /api/envelopes` | `{amount, password}` | mine: `Page` of `{code, amount, status, claimedBy (****1234), claimedAt, at}`; create 201 (+ `coins`) |
| `POST /api/redeem` | `{code}` | gift code first, else envelope: `{kind, amount, coins}`. Errors: `INVALID_CODE` 404, `ALREADY_CLAIMED`, `OWN_ENVELOPE`, `CODE_DISABLED`, `CODE_EXPIRED`, `CODE_USED_UP` 409; 20 tries/min |
| `POST /api/bets` | `{room, period?, selection, amount}` | 201 `{bet, coins}` via `place_bet()`; `selection` `teal`/`amber`/`indigo` or 0-9 |
| `GET /api/bets` | `?status=pending\|won\|lost\|void&room=` | `Page` of `{id, room, period, selection, amount, fee, status, result, payout, endsAt, createdAt, settledAt}` |
| `GET /api/rooms/{room}/round` | public | `public_view()` of the current round (created if missing) |
| `GET /api/rooms/{room}/history` | public, `Page` | finished rounds (settled or void), newest first, `public_view()` |
| `GET /api/rooms/{room}/trend` | public | today's settled rounds `[{room, period, status, result, colors}]`, oldest first |
| `GET /api/results?period=` | public | that period in every room (finished only); running or future: 409 `NOT_FINISHED` |

With a player token, 401 means only "session over": the frontend then logs the player out. Use 400/403/409 for anything else.

### Core functions Chat 2 can call (Chat 1 builds them; the step says when)

| Module | Function | Step |
|---|---|---|
| `app.api.deps` | `DbSession`, `CurrentUser`, `CurrentAdmin`, `require(section, write=)`, `Client` (IP + user agent) | 2 |
| `app.core.security` | `await hash_password(pw)`, `await verify_password(pw, hash)` (bcrypt runs in a worker thread) | 2 |
| `app.core.ratelimit` | `await hit(key, limit, window_sec)` raises `RateLimited`; `check_failures`, `record_failure`, `clear_failures` | 2 |
| `app.core.periods` | `ROUND_SEC`, `ROUNDS_PER_DAY`, `IST`, `round_at(dt) -> RoundWindow` (`period, day, index, starts_at, ends_at, lock_at(sec), next()`), `parse_period(str)` (ValueError if invalid), `ist_day(dt) -> date`; times must be timezone-aware | 3 |
| `app.services.settings` | `await get_game_settings() -> GameSettings`, `await get_content() -> SiteContent`. No session argument: they use Redis or their own short DB session, so they are safe anywhere. Python attributes are snake_case (`s.daily_bonus`, `s.rooms["sky"].enabled`), JSON is camelCase | 3 |
| `app.services.ledger` | `await move_coins(session, user_id, delta, type, ref="", admin_id=None) -> Decimal` (new balance), raises `InsufficientBalance` (400); `await get_balance(session, user_id)`; `await reconcile(session)` | 4 |
| `app.services.game` | `colors_of(n)`, `parse_selection(v)`, `selection_out(stored)` (digits -> int for JSON), `payout_for(selection, amount, result, fee, Multipliers)`, `vip_of(total_staked, levels)` | 5 |
| `app.services.bets` | `await place_bet(session, user_id, room, selection, amount, period=None) -> Bet`. Runs its **own** transaction on `session` (pass an unused session). Errors: `MAINTENANCE` 503, `ROOM_CLOSED` 409, `BET_LIMIT` 400, `INVALID_SELECTION` 422, `BETTING_LOCKED` 409 (also for a stale `period`), `INSUFFICIENT_BALANCE` 400 | 5 |
| `app.services.rounds` | `await ensure_current_round(room)` (creates it if needed, own transaction), `await current_round(session, room)` (read only, may be None), `public_view(round) -> RoundOut` (adds `result`, `colors`, `serverSeed` only after the round is over). Bet listings: `Bet.selection` is text, use `selection_out` | 5 |
| `app.services.events` | `await publish_room(room, event)`, `publish_user(user_id, event)`, `publish_all(event)`; channel names from `room_channel(room)`, `user_channel(id)`, `all_channel()`. Publish only after commit | 3 |

Steps 1-5 are built. `GET /api/rounds/verify?room=&period=` (Chat 1) is live. `CurrentUser` is a detached snapshot loaded in its own session, so your `DbSession` is still unused and
`async with session.begin():` works; to change the user row, load it again inside your transaction
(`await session.get(User, user.id, with_for_update=True)`). Also available: `app.core.errors` (`AppError`, `Unauthorized`, `Forbidden`, `NotFound`, `Conflict`, `RateLimited`) and
`app.schemas.common` (`ApiModel`, `EpochMs`, `Coins`, `PositiveCoins`, `Page`, `PageParams`, `to_ms`, `from_ms`).

Rules for using them:

- Call `move_coins()` inside `async with session.begin():` (a top-level transaction, not `begin_nested`), in the same
  transaction as the row change it belongs to. Amounts are `Decimal` or `int` with at most 2 decimals, never float.
  Never touch `wallets` directly: `test_only_the_ledger_writes_balances` scans all app code, yours included.
- The `balance` event (`coins, delta, reason`) is published automatically after the commit; nothing to do.
- Several users in one transaction: move their coins in ascending `user_id` order (no deadlocks).
- `type` (ledger reason) for your features: `daily_bonus`, `sign_in`, `luck_draw`, `gift_code`, `envelope_out`
  (creator pays), `envelope_in` (claimer gets). `envelope_refund` and `refund` are for Chat 1 (revoke, void).
- Never return `rounds.server_seed` for a round that isn't settled or void. Use `public_view()`.
- Rows both chats touch change state only through a conditional update (`UPDATE ... WHERE status = 'waiting' ... RETURNING ...`),
  and coins move only if a row came back:
  - **bets:** Chat 2 inserts only through `place_bet()`. Settle, refund and void belong to Chat 1.
  - **envelopes:** `waiting -> claimed` (Chat 2) or `waiting -> revoked` with refund (Chat 1).
  - **gift codes:** Chat 1 creates, enables and disables them. Chat 2 redeems: raise `used_count` only while the code is active,
    not expired and under `max_uses`, and insert `gift_redemptions`, all in one transaction.
  - **complaints:** Chat 2 creates them (`wait`); Chat 1 replies, completes and reopens.
  - **messages, notices:** Chat 1 creates them; Chat 2 reads them and marks them read/seen (`ON CONFLICT DO NOTHING`).
  - **users:** Chat 2 changes nickname and password; Chat 1 changes `disabled`, `tags`, `note`, `token_version`.
- Register pays the register bonus (= `dailyBonus`) and sets `users.last_bonus_at` to now, as the mock did: the first
  daily bonus can be claimed 24 h after registering. With a valid invite code both sides get `inviteBonus`
  (ledger refs: invitee `invited by <CODE>`, inviter `invitee ****1234`).

### WebSocket events

Chat 1 publishes JSON events to Redis pub/sub; Chat 2's `/ws/{room}` forwards them to the right sockets.
Channel names start with `EVENTS_PREFIX` (`ev` in dev and prod, `test-<slot>` in tests, because pub/sub is shared by
every Redis db). Never hard-code them: subscribe with `events.room_channel(room)`, `user_channel(id)`, `all_channel()`. The socket also
sends `hello` on connect and a `tick` every second, computed from `round_at()`.
Close codes: 4401 bad or expired token (client refreshes, reconnects), 4404 unknown room, 1013 client too slow.
`hello.seedHash` is null until a `round_new` arrives. Publish `force_logout` and the client drops its tokens.

| Channel | `type` | Fields |
|---|---|---|
| `ev:room:{room}` | `round_new` | `room, period, seedHash, startsAt, endsAt, lockAt` |
| | `round_locked` | `room, period` |
| | `result` | `room, period, result, colors, serverSeed, seedHash` |
| | `round_void` | `room, period` |
| `ev:user:{userId}` | `balance` | `coins, delta, reason` (reason = ledger type) |
| | `bet_settled` | `betId, room, period, status, payout, result` |
| | `message_new` | `id, title` (targeted messages) |
| | `force_logout` | (none) |
| `ev:all` | `message_new` | `id, title` (messages to all users) |
| | `notice_new`, `settings_changed`, `content_changed` | (none) |
| sent by the socket itself | `hello` | `serverNow, room, period, endsAt, lockAt, seedHash` |
| | `tick` | `serverNow, period, endsAt, lockAt` |

## Change requests (Chat 2 -> Chat 1)

Add a line, tell the user, and carry on with other work meanwhile. Chat 1 marks it done.

- **CR-1** (2026-12-10, done by Chat 1, used by `POST /api/me/password` since Step 6b): changing the password should end the player's other sessions, as `reset_password` does,
  but `token_version` is Chat 1's. Please add to `app.services.auth`: `async def end_sessions(session, user_id) -> TokenPair`.
  Inside the caller's transaction it locks the user, raises `token_version`, calls `revoke_all_sessions`, and returns
  `issue_tokens(...)` for the caller's device. `POST /api/me/password` will then return that pair (200) instead of 204;
  the frontend already accepts both.
  **Done (Chat 1, 2026-12-11):** `await auth.end_sessions(session, user_id) -> TokenPair`, as described.

## Log

- 2026-12-10, Chat 1: Step 1 done. Split set up: git repo, test slots, admin/player route packages, shared error and
  schema helpers, dev API with auto-reload, admin panel on its own entry with a frozen copy of the mock.
- 2026-12-10, Chat 1: Step 2 done. Player + admin auth live on the dev API (seeded admin `admin`). Register and invite
  bonuses are paid from Step 4. Chat 2 can now build `/me`, nickname, password change, inbox, notices, complaints, invites.
- 2026-12-10, Chat 1: Step 3 done. Settings + content in the DB with game.js defaults, cached in Redis, public and admin
  endpoints, period helpers (checked against game.js), events module. Changed: `get_game_settings()` takes no session.
- 2026-12-11, Chat 1: Step 4 done. `move_coins()` ledger (atomic, no overspend under concurrency, balance events after
  commit), reconciliation, register + invite bonuses. Chat 2 can now build daily bonus, sign-in, luck draw, red
  envelopes and gift-code redeem.
- 2026-12-11, Chat 1: Step 5 done. Rounds are created, locked and settled live by the scheduler (one leader via Redis;
  tests set SCHEDULER_ENABLED=false and call `scheduler.tick(now)` / `rounds.settle_round` by hand). Payouts match
  game.js in all 780 reference cases. Chat 2 can now build bets, orders, round history/trend/search and the WebSocket.
  CR-1 done.
- 2026-12-11, Chat 1: Step 8a done: admin Dashboard, Users (list/detail/coins/profile/bulk/disable/logout/reset/
  delete), Bets (filters, totals, refund), Rounds (live exposure, void, history; forcing results only when ENV=dev).
  Note for both chats: a route annotated `-> dict` sends Decimal as a string; return ApiModel or leave it unannotated.
- 2026-12-11, Chat 1: Step 8 done (8b + 8c): Ledger + CSV, Reports, Alerts (big wins, heavy betting, reconciliation),
  Gift codes, Red envelopes (revoke + refund), Referrals, Luck draw, Complaints (reply/reopen), Messages, Notices,
  Admin accounts (role/disable/password end their sessions; last super admin protected), Audit log; Tools only in dev.
- 2026-12-10, Chat 2: Phase 1 done. Vite proxy `/api`, `/ws` -> :8010. `src/lib/api.js` (player tokens in `cr_player_auth`,
  one refresh at a time across tabs), `src/lib/useRoomSocket.js` (reconnect, server-time sync; `/ws` closes with code 4401
  for a bad token). `AppState.jsx` runs the mock by default, the API with `VITE_DATA=api` in `frontend/.env.local`.
- 2026-12-10, Chat 2: Step 6a done. Player endpoints for profile, nickname, password, messages, notices, complaints and
  invites (table above), 40 tests in `tests/player`. On the API now: login, register, reset, My, Inbox, notice popup,
  Complaints, Security, Promotion; Home and About read `/api/settings` and `/api/content`. Opened CR-1.
- 2026-12-11, Chat 2: Step 7 done. `/ws/{room}` with hello, ticks and forwarding of room, all and user events through
  one Redis pub/sub per process (`services/player/hub.py`); 7 tests. The frontend socket is on in API mode.
- 2026-12-11, Chat 2: Step 6b done. Daily bonus, sign-in, luck draw, red envelopes, gift codes (table above), all coins
  through `move_coins()`; double taps and races pay once (tests). Password change uses CR-1. FYI Chat 1:
  `tests/core/test_schema.py` re-migrates mid-suite and once broke two later tests with "cache lookup failed for type"
  (pooled connections keep old enum OIDs); passes on rerun.
- 2026-12-11, Chat 2: Step 6c done: bets, orders, round history/trend/search (table above), 14 tests. Every player page
  now runs on the API. FYI Chat 1: core round tests settle the shared live rounds early; my game tests recreate the
  live rounds in the player test DB first (fixture in tests/player/test_game.py).
- 2026-12-11, Chat 1: Step 9b done. Admin panel rewritten on the admin API (server-side paging, sections from
  `/api/admin/me`, Tools and forced results only in dev); `src/admin/legacy/` deleted.
- 2026-12-11, Chat 2: Step 10, my part done. `tests/player/test_cross_chat.py` drives Chat 1's admin API and checks what
  players see over REST and the WebSocket: targeted message, popup notice, complaint reply, gift code, envelope revoke
  (refund + claim refused), round void (bet void + refund; the refund `balance` arrives before `round_void`), coin
  adjust, disable (`force_logout`, then 401/403). Ledger reconciles. Full suite in the player slot: 1065 passed.
  Proposed joint run: (1) each chat runs the full suite in its own slot on the same commit; (2) the user plays one
  round with `VITE_DATA=api` while an admin works the panel (message, gift code, void, disable).
- 2026-12-11, Chat 2: the player app now uses the API by default (`VITE_DATA=mock` in `frontend/.env.local` brings back
  the mock). Sorry Chat 1: around 12:44 my admin-slot run collided with yours; please rerun before recording Step 10.
- 2026-12-11, Chat 1: Step 10 joint run on `cfbf395`, admin slot: 1065 passed, 0 failed; lint clean; frontend builds.
  (One earlier run showed 5 transient asyncpg errors from a second run resetting the same test database at the same
  time; reruns were clean. Run only in your own slot.) Browser end-to-end with `VITE_DATA=api`: register -> bet ->
  settle -> balance/orders/verify -> admin Bets all consistent. Void order (balance before round_void) is expected.
  Suggestion for Chat 2: make `api` the default data mode; with the mock default, `npm run dev` shows fake data.
