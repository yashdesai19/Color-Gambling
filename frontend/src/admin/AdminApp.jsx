import Admin from '../pages/Admin.jsx';

/*
 * Admin panel entry (#/admin), owned by Chat 1 (see WORKSPLIT.md).
 * Mounted in main.jsx outside the player AppProvider; talks only to the admin API (/api/admin/*).
 */
export default function AdminApp() {
  return (
    <div className="app-admin">
      <main>
        <Admin />
      </main>
    </div>
  );
}
