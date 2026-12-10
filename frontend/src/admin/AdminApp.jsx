import Admin from '../pages/Admin.jsx';
import { AppProvider as LegacyMockProvider } from './legacy/AppState.jsx';

/*
 * Admin panel entry (#/admin), owned by Chat 1 (see WORKSPLIT.md).
 * Mounted in main.jsx outside the player AppProvider. Until Step 9b the panel still runs on a
 * frozen copy of the old localStorage mock (./legacy), so the player side can replace
 * context/AppState.jsx and lib/game.js without breaking it.
 */
export default function AdminApp() {
  return (
    <LegacyMockProvider>
      <div className="app-admin">
        <main>
          <Admin />
        </main>
      </div>
    </LegacyMockProvider>
  );
}
