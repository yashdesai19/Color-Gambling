import { useEffect, useState } from 'react';
import { ApiError, api, login, logout, tokens } from '../admin/api.js';
import { roundAt } from '../admin/ui.jsx';
import { Alerts, AuditLog, Dashboard, Ledger, Reports } from '../admin/sections/overview.jsx';
import { Admins, Complaints, Messages, Notices, Referrals, Users } from '../admin/sections/people.jsx';
import { Bets, Content, Draws, Envelopes, GiftCodes, Rounds, Settings, Tools } from '../admin/sections/game.jsx';
import '../admin.css';

/*
 * ADMIN PANEL — runs on the admin API (/api/admin/*), owned by Chat 1.
 * The server decides what each admin may see and change (GET /api/admin/me); NAV/ROLES below only label it and
 * must stay equal to app/permissions.py (a backend test compares them).
 */
const NAV = [
  ['Dashboard', '📊'], ['Users', '👥'], ['Bets', '🎯'], ['Rounds', '⏱️'], ['Ledger', '📒'], ['Reports', '📈'], ['Alerts', '🚨'],
  ['Gift Codes', '🎁'], ['Red Envelopes', '🧧'], ['Referrals', '🔗'], ['Luck Draw', '🎰'], ['Complaints', '💬'], ['Messages', '✉️'],
  ['Notices', '📢'], ['Content', '📝'], ['Settings', '⚙️'], ['Admins', '🔑'], ['Audit Log', '🛡️'], ['Tools', '🧪'],
];
export const ROLES = {
  super: { label: 'Super Admin', sections: NAV.map(([n]) => n), write: true },
  manager: { label: 'Manager', sections: NAV.map(([n]) => n).filter((n) => !['Admins', 'Tools', 'Settings'].includes(n)), write: true },
  support: { label: 'Support', sections: ['Dashboard', 'Users', 'Bets', 'Complaints', 'Messages', 'Notices', 'Gift Codes'], write: true },
  viewer: { label: 'Viewer (read-only)', sections: ['Dashboard', 'Users', 'Bets', 'Rounds', 'Ledger', 'Reports', 'Alerts'], write: false },
};

function Gate() {
  const [f, setF] = useState({ u: '', p: '' });
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setErr('');
    try { await login(f.u.trim(), f.p); } catch (x) { setErr(x.message); } finally { setBusy(false); }
  }
  return (
    <div className="a-gate">
      <form onSubmit={submit}>
        <div className="logo" style={{ margin: 0 }}>CR</div>
        <h2>ColorRush Admin</h2>
        <p className="muted">Sign in with your admin account</p>
        <input placeholder="Username" value={f.u} onChange={(e) => setF({ ...f, u: e.target.value })} autoFocus autoCapitalize="none" />
        <input type="password" placeholder="Password" value={f.p} onChange={(e) => setF({ ...f, p: e.target.value })} />
        {err && <p className="error">{err}</p>}
        <button className="a-btn primary" type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        <a className="muted" href="#/">← Back to the game</a>
      </form>
    </div>
  );
}

export default function Admin() {
  const [auth, setAuth] = useState(tokens.get());
  const [me, setMe] = useState(null);
  const [env, setEnv] = useState({});
  const [tab, setTab] = useState('Dashboard');
  const [focusUser, setFocusUser] = useState(null);
  const [now, setNow] = useState(Date.now());
  const [waiting, setWaiting] = useState(0);
  const [maint, setMaint] = useState(false);

  useEffect(() => tokens.onChange(setAuth), []);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  useEffect(() => { fetch('/api/health').then((r) => r.json()).then(setEnv).catch(() => {}); }, []);
  useEffect(() => {
    if (!auth) { setMe(null); return; }
    api('GET', '/me').then(setMe).catch((e) => { if (e instanceof ApiError && e.status === 401) tokens.clear(); });
  }, [auth]);
  useEffect(() => {
    if (!me) return undefined;
    const poll = () => {
      if (me.sections.includes('Complaints')) api('GET', '/complaints', { query: { status: 'wait', size: 1 } }).then((d) => setWaiting(d.waiting)).catch(() => {});
      fetch('/api/settings').then((r) => r.json()).then((s) => setMaint(!!s.maintenance)).catch(() => {});
    };
    poll();
    const t = setInterval(poll, 30000);
    return () => clearInterval(t);
  }, [me]);

  if (!auth) return <Gate />;
  if (!me) return <div className="a-gate"><p className="muted">Loading…</p></div>;

  const isDev = env.env === 'dev';
  const allowed = me.sections.filter((s) => s !== 'Tools' || isDev);
  const active = allowed.includes(tab) ? tab : allowed[0];
  const canWrite = me.write;
  const openUser = (id) => { if (!id || !allowed.includes('Users')) return; setFocusUser(id); setTab('Users'); };
  const round = roundAt(now);
  const left = Math.ceil((round.endsAt - now) / 1000);
  const p = { openUser, canWrite };

  return (
    <div className="a-wrap">
      <aside className="a-side">
        <h3>ColorRush<small>Admin{isDev ? ' · dev' : ''}</small></h3>
        {NAV.filter(([s]) => allowed.includes(s)).map(([s, i]) => (
          <button key={s} className={active === s ? 'on' : ''} onClick={() => setTab(s)}>
            <span>{i}</span>{s}{s === 'Complaints' && waiting > 0 && <em>{waiting}</em>}
          </button>
        ))}
        <div className="a-me">{me.username}<small>{me.roleLabel}</small></div>
        <button className="a-exit" onClick={logout}>🔒 Sign out</button>
      </aside>
      <main className="a-main">
        <header className="a-top">
          <h1>{active}</h1>
          <div className="a-live">
            {maint && <span className="a-badge lost">MAINTENANCE ON</span>}
            <span>Period <b>{round.period}</b></span>
            <span>{Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}</span>
            {!canWrite && <span className="a-badge pending">read-only</span>}
          </div>
        </header>
        {active === 'Dashboard' && <Dashboard {...p} />}
        {active === 'Users' && <Users focus={focusUser} setFocus={setFocusUser} canWrite={canWrite} />}
        {active === 'Bets' && <Bets {...p} />}
        {active === 'Rounds' && <Rounds {...p} isDev={isDev} />}
        {active === 'Ledger' && <Ledger {...p} />}
        {active === 'Reports' && <Reports />}
        {active === 'Alerts' && <Alerts {...p} />}
        {active === 'Gift Codes' && <GiftCodes {...p} />}
        {active === 'Red Envelopes' && <Envelopes {...p} />}
        {active === 'Referrals' && <Referrals {...p} />}
        {active === 'Luck Draw' && <Draws />}
        {active === 'Complaints' && <Complaints {...p} />}
        {active === 'Messages' && <Messages {...p} />}
        {active === 'Notices' && <Notices {...p} />}
        {active === 'Content' && <Content {...p} />}
        {active === 'Settings' && <Settings {...p} />}
        {active === 'Admins' && <Admins me={me} roles={ROLES} />}
        {active === 'Audit Log' && <AuditLog />}
        {active === 'Tools' && isDev && <Tools />}
      </main>
    </div>
  );
}
