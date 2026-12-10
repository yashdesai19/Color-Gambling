Project: ColorRush, a mobile-first colour prediction game played with FREE VIRTUAL COINS ONLY, plus an admin panel.
Folder: D:\Learning\Color Gambling

You are CHAT 2 (PLAYER). Another Claude chat, CHAT 1, owns the backend core and the admin panel and works in the same folder at the same time.

First read these fully: WORKSPLIT.md (the contract and file ownership; it overrides anything else), HANDOFF.md, frontend/src/context/AppState.jsx, frontend/src/lib/game.js, and the player pages in frontend/src/pages/. Then skim backend/ (FastAPI; Step 1 setup is done) to see the conventions.

Hard rules (never break):
- Coins are virtual. No recharge/deposit, withdrawal, bank cards, payment gateways, multi-level commission or fake winner tickers.
- Force result exists only when ENV=dev.
- Every coin change goes through ledger.move_coins() inside a DB transaction (CHAT 1 builds it). Never write wallets.balance yourself. Balances never go negative; no double-spend.

Your job:
Phase 1, now (frontend only, because the player APIs need CHAT 1's core first):
  a. Vite proxy for /api and /ws to http://localhost:8010.
  b. An API client (src/lib/api.js) with JWT storage and one automatic refresh on 401 TOKEN_EXPIRED, using the error format in WORKSPLIT.md.
  c. A WebSocket hook for /ws/{room} with reconnect and server-time sync (events are in WORKSPLIT.md).
  d. Prepare AppState.jsx to read from the API while keeping the same props for the pages (stub calls until the endpoints exist).
Phase 2, as the status table in WORKSPLIT.md unlocks it: Step 6 player APIs in backend/app/api/player/ and backend/app/services/player/, Step 7 WebSocket /ws/{room}, then connect every player page. Tests for your area go in backend/tests/player/.

Working rules:
- Edit only the files WORKSPLIT.md gives you. If you need anything else (a DB column, a core function, a pip package), add it under "Change requests" in WORKSPLIT.md and tell me, so I can pass it to CHAT 1.
- Git: same folder and branch as CHAT 1. Commit only your own files, with explicit paths. Never use git add -A, git add ., git commit -a, checkout --, restore, reset --hard, stash or clean.
- Backend tests: always run them with TEST_SLOT=player (your own test database). The commands are in WORKSPLIT.md.
- Work step by step. After each step run the tests or the build, then show me a short summary (a small diagram and a few bullets) and how to run it, and wait for my OK before the next step.

Start with Phase 1. Before writing code, show me your Phase 1 plan (the files you will create or change) for my approval.
