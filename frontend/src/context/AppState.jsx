import { createContext, useContext } from 'react';
import { useApiStore } from './ApiStore.jsx';
import { useMockStore } from './MockStore.jsx';

/*
 * Player app state. Pages call useApp() and get the same keys from either store:
 *   mock (default)  MockStore.jsx: the localStorage mock, works without a backend
 *   api             ApiStore.jsx:  the FastAPI backend through lib/api.js and lib/useRoomSocket.js
 * Switch with VITE_DATA=api in frontend/.env.local (not committed), then restart `npm run dev`.
 *
 * Actions return null on success or a message to show (createEnvelope / spin: { error } or their result).
 * In api mode they return promises, so pages always `await` them.
 */
export const DATA_MODE = import.meta.env.VITE_DATA === 'api' ? 'api' : 'mock';
const useStore = DATA_MODE === 'api' ? useApiStore : useMockStore; // fixed at build time, so hook order is stable

const AppCtx = createContext(null);

export function AppProvider({ children }) {
  const value = useStore();
  return <AppCtx.Provider value={value}>{children}</AppCtx.Provider>;
}

export const useApp = () => useContext(AppCtx);
