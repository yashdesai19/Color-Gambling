import { useMemo, useState } from 'react';
import { useApp, copyDb, moveCoins, newUser, emptyDb, dayKey, settleAll, audit, uid, voidBet, DEFAULT_ADMINS } from '../admin/legacy/AppState.jsx';
import {
  ALL_ROOMS, COLORS, DEFAULT_SETTINGS, LOCK_SEC, ROUND_SEC, SETTINGS, colorsOf, fmt, mockResult, numberBg, payoutFor,
  resultFor, roundAt, selectionLabel, vipOf, DEFAULT_CONTENT,
} from '../admin/legacy/game.js';
import '../admin.css';

/*
 * ADMIN PANEL (test / dev).
 * Runs on the mock localStorage DB today; every action maps to a future FastAPI admin endpoint.
 * The PIN is a dev gate only — the backend will use real admin accounts + roles.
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
const currentAdmin = (db) => {
  let name = null;
  try { name = sessionStorage.getItem('cr_admin'); } catch { /* ignore */ }
  return (db.admins || DEFAULT_ADMINS).find((a) => a.username === name && a.active) || null;
};
const LEDGER_TYPES = ['register_bonus', 'daily_bonus', 'sign_in', 'invite_bonus', 'bet', 'payout', 'refund', 'gift_code', 'envelope_out', 'envelope_in', 'envelope_refund', 'luck_draw', 'admin_adjust'];
const dt = (t) => (t ? new Date(t).toLocaleString('en-IN', { dateStyle: 'short', timeStyle: 'medium' }) : '—');
const roomName = (id) => ALL_ROOMS.find((r) => r.id === id)?.name || id;

/* ---------------- shared UI ---------------- */
function useAdmin() {
  const app = useApp();
  const me = currentAdmin(app.db);
  const canWrite = !!me && ROLES[me.role]?.write;
  const act = (label, fn) => {
    if (!canWrite) return false;
    app.setDb((p) => { const d = copyDb(p); fn(d); audit(d, label, me.username); return d; });
    return true;
  };
  const allBets = useMemo(
    () => Object.values(app.db.users).flatMap((u) => u.bets.map((b) => ({ ...b, mobile: u.mobile }))).sort((a, b) => b.createdAt - a.createdAt),
    [app.db.users]
  );
  return { ...app, act, allBets, me, canWrite };
}

function downloadCsv(name, cols, rows) {
  const esc = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
  const text = [cols.map((c) => esc(c.label)).join(','), ...rows.map((r) => cols.map((c) => esc(c.csv ? c.csv(r) : r[c.key])).join(','))].join('\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([text], { type: 'text/csv' }));
  a.download = name;
  a.click();
}

function Table({ cols, rows, onRow, selected, csv, empty = 'No data', pageSize = 25 }) {
  const [page, setPage] = useState(0);
  const [size, setSize] = useState(pageSize);
  const [sort, setSort] = useState(null);
  const sorted = useMemo(() => {
    if (!sort) return rows;
    const c = cols.find((x) => x.key === sort.key);
    const get = c.sort || ((r) => r[c.key]);
    return [...rows].sort((a, b) => (get(a) > get(b) ? 1 : get(a) < get(b) ? -1 : 0) * sort.dir);
  }, [rows, sort, cols]);
  const pages = Math.max(1, Math.ceil(sorted.length / size));
  const p = Math.min(page, pages - 1);
  const view = sorted.slice(p * size, p * size + size);
  return (
    <div className="a-tablewrap">
      <div className="a-scroll">
        <table className="a-table">
          <thead>
            <tr>
              {cols.map((c) => (
                <th key={c.key} onClick={() => setSort((s) => ({ key: c.key, dir: s?.key === c.key ? -s.dir : -1 }))}>
                  {c.label}{sort?.key === c.key ? (sort.dir > 0 ? ' ▲' : ' ▼') : ''}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {view.map((r, i) => (
              <tr key={r.id || r.mobile || r.code || i} className={selected && selected(r) ? 'sel' : ''} onClick={onRow ? () => onRow(r) : undefined}>
                {cols.map((c) => <td key={c.key} className={c.cls ? c.cls(r) : ''}>{c.render ? c.render(r) : r[c.key]}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && <p className="muted pad">{empty}</p>}
      </div>
      <div className="a-pager">
        <span>{rows.length ? `${p * size + 1}–${Math.min(rows.length, p * size + size)} of ${rows.length}` : '0 rows'}</span>
        <select value={size} onChange={(e) => { setSize(+e.target.value); setPage(0); }}>{[10, 25, 50, 100].map((n) => <option key={n}>{n}</option>)}</select>
        <button disabled={p === 0} onClick={() => setPage(p - 1)}>‹</button>
        <button disabled={p >= pages - 1} onClick={() => setPage(p + 1)}>›</button>
        {csv && <button className="a-btn sm" onClick={() => downloadCsv(csv, cols, sorted)}>CSV</button>}
      </div>
    </div>
  );
}

function ConfirmBtn({ label, onConfirm, className = 'a-btn danger' }) {
  const [armed, setArmed] = useState(false);
  return (
    <button className={className} onClick={() => { if (armed) { setArmed(false); onConfirm(); } else { setArmed(true); setTimeout(() => setArmed(false), 3000); } }}>
      {armed ? 'Tap again to confirm' : label}
    </button>
  );
}

const Stat = ({ label, value, tone, sub }) => (
  <div className="a-stat"><span>{label}</span><b className={tone}>{value}</b>{sub && <small>{sub}</small>}</div>
);
const Pick = ({ sel }) => <span className="a-pick" style={{ background: typeof sel === 'number' ? numberBg(sel) : COLORS[sel].hex }}>{selectionLabel(sel)}</span>;
const Ball = ({ n }) => (n === undefined || n === null ? '—' : <span className="a-ball" style={{ background: numberBg(n) }}>{n}</span>);
const Status = ({ s }) => <span className={`a-badge ${s}`}>{s}</span>;
const Tabs = ({ items, value, onChange }) => (
  <div className="a-tabs">{items.map((t) => <button key={t} className={t === value ? 'on' : ''} onClick={() => onChange(t)}>{t}</button>)}</div>
);
function Filters({ children }) { return <div className="a-filters">{children}</div>; }

/* ---------------- shell ---------------- */
function Gate({ onOk }) {
  const { db } = useApp();
  const [f, setF] = useState({ u: '', p: '' });
  const [err, setErr] = useState('');
  function submit(e) {
    e.preventDefault();
    const a = (db.admins || DEFAULT_ADMINS).find((x) => x.username === f.u.trim() && x.password === f.p);
    if (!a) return setErr('Wrong username or password');
    if (!a.active) return setErr('This admin account is disabled');
    try { sessionStorage.setItem('cr_admin', a.username); } catch { /* ignore */ }
    onOk();
  }
  return (
    <div className="a-gate">
      <form onSubmit={submit}>
        <div className="logo" style={{ margin: 0 }}>CR</div>
        <h2>ColorRush Admin</h2>
        <p className="muted">Test panel · default login <code>admin</code> / <code>admin123</code></p>
        <input placeholder="Username" value={f.u} onChange={(e) => setF({ ...f, u: e.target.value })} autoFocus autoCapitalize="none" />
        <input type="password" placeholder="Password" value={f.p} onChange={(e) => setF({ ...f, p: e.target.value })} />
        {err && <p className="error">{err}</p>}
        <button className="a-btn primary" type="submit">Sign in</button>
        <a className="muted" href="#/">← Back to the game</a>
      </form>
    </div>
  );
}

export default function Admin() {
  const [, force] = useState(0);
  const [tab, setTab] = useState('Dashboard');
  const [focusUser, setFocusUser] = useState(null);
  const { db, now } = useApp();
  const me = currentAdmin(db);
  if (!me) return <Gate onOk={() => force((x) => x + 1)} />;
  const allowed = ROLES[me.role]?.sections || [];
  const active = allowed.includes(tab) ? tab : allowed[0];
  const openUser = (m) => { setFocusUser(m); setTab('Users'); };
  const waiting = Object.values(db.users).reduce((n, u) => n + u.complaints.filter((c) => c.status === 'wait').length, 0);
  const round = roundAt(now);
  const left = Math.ceil((round.endsAt - now) / 1000);

  return (
    <div className="a-wrap">
      <aside className="a-side">
        <h3>ColorRush<small>Admin · test mode</small></h3>
        {NAV.filter(([s]) => allowed.includes(s)).map(([s, i]) => (
          <button key={s} className={active === s ? 'on' : ''} onClick={() => setTab(s)}>
            <span>{i}</span>{s}{s === 'Complaints' && waiting > 0 && <em>{waiting}</em>}
          </button>
        ))}
        <div className="a-me">{me.username}<small>{ROLES[me.role]?.label}</small></div>
        <button className="a-exit" onClick={() => { try { sessionStorage.removeItem('cr_admin'); } catch { /* ignore */ } force((x) => x + 1); }}>🔒 Sign out</button>
      </aside>
      <main className="a-main">
        <header className="a-top">
          <h1>{active}</h1>
          <div className="a-live">
            {SETTINGS.maintenance && <span className="a-badge lost">MAINTENANCE ON</span>}
            <span>Period <b>{round.period}</b></span>
            <span className={left <= LOCK_SEC ? 'neg' : ''}>{Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}</span>
            <span>{Object.keys(db.users).length} users</span>
            {!ROLES[me.role]?.write && <span className="a-badge pending">read-only</span>}
          </div>
        </header>
        {active === 'Dashboard' && <Dashboard openUser={openUser} />}
        {active === 'Users' && <Users focus={focusUser} setFocus={setFocusUser} />}
        {active === 'Bets' && <Bets openUser={openUser} />}
        {active === 'Rounds' && <Rounds openUser={openUser} />}
        {active === 'Ledger' && <Ledger openUser={openUser} />}
        {active === 'Reports' && <Reports />}
        {active === 'Alerts' && <Alerts openUser={openUser} />}
        {active === 'Gift Codes' && <GiftCodes openUser={openUser} />}
        {active === 'Red Envelopes' && <Envelopes openUser={openUser} />}
        {active === 'Referrals' && <Referrals openUser={openUser} />}
        {active === 'Luck Draw' && <Draws openUser={openUser} />}
        {active === 'Complaints' && <ComplaintsAdmin openUser={openUser} />}
        {active === 'Messages' && <Messages />}
        {active === 'Notices' && <Notices />}
        {active === 'Content' && <Content />}
        {active === 'Settings' && <Settings />}
        {active === 'Admins' && <Admins />}
        {active === 'Audit Log' && <AuditLog />}
        {active === 'Tools' && <Tools />}
      </main>
    </div>
  );
}

/* ---------------- Dashboard ---------------- */
function Dashboard({ openUser }) {
  const { db, now, allBets } = useAdmin();
  const users = Object.values(db.users);
  const today = dayKey(now);
  const days = Array.from({ length: 7 }, (_, i) => dayKey(now - (6 - i) * 86400000));
  const byDay = days.map((d) => {
    const bs = allBets.filter((b) => dayKey(b.createdAt) === d);
    const stake = bs.reduce((s, b) => s + b.amount, 0);
    const paid = bs.reduce((s, b) => s + (b.payout || 0), 0);
    return { d, n: bs.length, stake, paid, users: new Set(bs.map((b) => b.mobile)).size };
  });
  const t = byDay[6];
  const settledToday = allBets.filter((b) => dayKey(b.createdAt) === today && b.status !== 'pending');
  const house = settledToday.reduce((s, b) => s + b.amount - (b.payout || 0), 0);
  const coins = users.reduce((s, u) => s + u.coins, 0);
  const issued = db.ledger.filter((l) => ['register_bonus', 'daily_bonus', 'sign_in', 'invite_bonus', 'luck_draw', 'admin_adjust', 'gift_code'].includes(l.type)).reduce((s, l) => s + l.delta, 0);
  const newToday = users.filter((u) => dayKey(u.createdAt) === today).length;
  const max = Math.max(1, ...byDay.map((x) => Math.max(x.stake, x.paid)));
  const players = users.map((u) => {
    const st = u.bets.filter((b) => b.status !== 'pending');
    const net = st.reduce((s, b) => s + (b.payout || 0) - b.amount, 0);
    return { ...u, net, n: u.bets.length, staked: u.bets.reduce((s, b) => s + b.amount, 0) };
  });
  const roomRows = ALL_ROOMS.map((r) => {
    const bs = allBets.filter((b) => b.room === r.id && dayKey(b.createdAt) === today);
    const stake = bs.reduce((s, b) => s + b.amount, 0);
    const paid = bs.reduce((s, b) => s + (b.payout || 0), 0);
    return { id: r.id, name: r.name, enabled: r.enabled, n: bs.length, stake, paid, house: bs.filter((b) => b.status !== 'pending').reduce((s, b) => s + b.amount - (b.payout || 0), 0) };
  });

  return (
    <>
      <div className="a-stats">
        <Stat label="Total users" value={users.length} sub={`+${newToday} today`} />
        <Stat label="Active players today" value={t.users} />
        <Stat label="Coins in circulation" value={fmt(coins)} />
        <Stat label="Coins issued (bonus + admin)" value={fmt(issued)} />
        <Stat label="Bets today" value={t.n} sub={`${allBets.filter((b) => b.status === 'pending').length} pending`} />
        <Stat label="Staked today" value={fmt(t.stake)} />
        <Stat label="Paid out today" value={fmt(t.paid)} />
        <Stat label="House result today" value={fmt(house)} tone={house >= 0 ? 'pos' : 'neg'} sub="settled stake − payout" />
      </div>

      <div className="a-grid2">
        <div className="a-panel">
          <h3>Last 7 days — stake vs payout</h3>
          <div className="a-chart">
            {byDay.map((x) => (
              <div key={x.d} className="a-col" title={`${x.d}\nBets ${x.n}\nStake ${fmt(x.stake)}\nPaid ${fmt(x.paid)}`}>
                <div className="a-bars">
                  <i style={{ height: `${(x.stake / max) * 100}%` }} className="stake" />
                  <i style={{ height: `${(x.paid / max) * 100}%` }} className="paid" />
                </div>
                <small>{x.d.slice(5)}</small>
                <small className="muted">{x.n}</small>
              </div>
            ))}
          </div>
          <p className="a-legend"><i className="stake" /> Stake <i className="paid" /> Payout · number = bets</p>
        </div>
        <div className="a-panel">
          <h3>Rooms today</h3>
          <Table cols={[
            { key: 'name', label: 'Room', render: (r) => <>{r.name} {!r.enabled && <span className="a-badge lost">off</span>}</> },
            { key: 'n', label: 'Bets' },
            { key: 'stake', label: 'Stake', render: (r) => fmt(r.stake) },
            { key: 'paid', label: 'Payout', render: (r) => fmt(r.paid) },
            { key: 'house', label: 'House', render: (r) => fmt(r.house), cls: (r) => (r.house >= 0 ? 'pos' : 'neg') },
          ]} rows={roomRows} pageSize={10} />
        </div>
      </div>

      <div className="a-grid2">
        <div className="a-panel">
          <h3>Top players (net)</h3>
          <Table cols={[
            { key: 'mobile', label: 'Mobile' },
            { key: 'n', label: 'Bets' },
            { key: 'staked', label: 'Staked', render: (r) => fmt(r.staked) },
            { key: 'net', label: 'Net', render: (r) => fmt(r.net), cls: (r) => (r.net >= 0 ? 'pos' : 'neg') },
            { key: 'coins', label: 'Coins', render: (r) => fmt(r.coins) },
          ]} rows={[...players].sort((a, b) => b.net - a.net)} onRow={(r) => openUser(r.mobile)} pageSize={10} />
        </div>
        <div className="a-panel">
          <h3>Recent activity</h3>
          <Table cols={[
            { key: 'at', label: 'Time', render: (r) => dt(r.at) },
            { key: 'mobile', label: 'User' },
            { key: 'type', label: 'Type' },
            { key: 'delta', label: 'Δ', render: (r) => `${r.delta >= 0 ? '+' : ''}${fmt(r.delta)}`, cls: (r) => (r.delta >= 0 ? 'pos' : 'neg') },
          ]} rows={db.ledger.slice(0, 50)} onRow={(r) => openUser(r.mobile)} pageSize={10} />
        </div>
      </div>
    </>
  );
}

/* ---------------- Users ---------------- */
function Users({ focus, setFocus }) {
  const { db, act, canWrite } = useAdmin();
  const [q, setQ] = useState('');
  const [st, setSt] = useState('all');
  const [picked, setPicked] = useState([]);
  const [bulkAmt, setBulkAmt] = useState('');
  const [bulkMsg, setBulkMsg] = useState('');
  const [note, setNote] = useState('');
  const toggle = (m) => setPicked((p) => (p.includes(m) ? p.filter((x) => x !== m) : [...p, m]));
  const rows = Object.values(db.users)
    .filter((u) => (!q || u.mobile.includes(q) || (u.nickname || '').toLowerCase().includes(q.toLowerCase())) && (st === 'all' || (st === 'disabled' ? u.disabled : !u.disabled)))
    .filter((u) => st !== 'vip' || vipOf(u.bets.reduce((s, b) => s + b.amount, 0)) >= 2)
    .map((u) => ({ ...u, n: u.bets.length, staked: u.bets.reduce((s, b) => s + (b.status === 'void' ? 0 : b.amount), 0), net: u.bets.reduce((s, b) => s + (b.status === 'won' ? b.payout - b.amount : b.status === 'lost' ? -b.amount : 0), 0) }));
  const u = focus && db.users[focus];
  const bulk = (label, fn) => { if (!picked.length) return setNote('Select users first'); act(`${label} (${picked.length} users)`, (d) => picked.forEach((m) => d.users[m] && fn(d, m))); setNote(`${label}: ${picked.length} users`); };
  return (
    <div className="a-split">
      <div className="a-panel">
        <Filters>
          <input className="a-input" placeholder="Search mobile / nickname" value={q} onChange={(e) => setQ(e.target.value)} />
          <select className="a-input" value={st} onChange={(e) => setSt(e.target.value)}><option value="all">All</option><option value="active">Active</option><option value="disabled">Disabled</option><option value="vip">VIP 2+</option></select>
          <button className="a-btn sm" onClick={() => setPicked(picked.length === rows.length ? [] : rows.map((r) => r.mobile))}>{picked.length === rows.length && rows.length ? 'Clear selection' : 'Select all'}</button>
        </Filters>
        {canWrite && picked.length > 0 && (
          <div className="a-bulk">
            <b>{picked.length} selected</b>
            <input className="a-input small" placeholder="Coins" value={bulkAmt} onChange={(e) => setBulkAmt(e.target.value.replace(/\D/g, ''))} />
            <button className="a-btn" onClick={() => +bulkAmt > 0 && bulk(`bulk +${bulkAmt} coins`, (d, m) => moveCoins(d, m, +bulkAmt, 'admin_adjust', 'bulk top-up'))}>+ Coins</button>
            <button className="a-btn" onClick={() => bulk('bulk disable', (d, m) => { d.users[m] = { ...d.users[m], disabled: true }; if (d.session === m) d.session = null; })}>Disable</button>
            <button className="a-btn" onClick={() => bulk('bulk enable', (d, m) => { d.users[m] = { ...d.users[m], disabled: false }; })}>Enable</button>
            <input className="a-input grow" placeholder="Message to selected users" value={bulkMsg} onChange={(e) => setBulkMsg(e.target.value)} />
            <button className="a-btn primary" onClick={() => { if (!bulkMsg.trim()) return; act(`message ${picked.length} users`, (d) => { d.messages = [{ id: uid(), to: [...picked], title: 'Message from support', body: bulkMsg.trim(), at: Date.now(), readBy: [] }, ...d.messages]; }); setBulkMsg(''); setNote('Message sent'); }}>Send</button>
          </div>
        )}
        {note && <p className="pos">{note}</p>}
        <Table csv="users.csv" cols={[
          { key: 'pick', label: '✓', render: (r) => <input type="checkbox" checked={picked.includes(r.mobile)} onClick={(e) => e.stopPropagation()} onChange={() => toggle(r.mobile)} />, csv: () => '' },
          { key: 'mobile', label: 'Mobile' },
          { key: 'vip', label: 'VIP', render: (r) => `V${vipOf(r.staked)}`, sort: (r) => r.staked, csv: (r) => vipOf(r.staked) },
          { key: 'nickname', label: 'Nick', render: (r) => r.nickname || '—' },
          { key: 'coins', label: 'Coins', render: (r) => fmt(r.coins) },
          { key: 'n', label: 'Bets' },
          { key: 'net', label: 'Net', render: (r) => fmt(r.net), cls: (r) => (r.net >= 0 ? 'pos' : 'neg') },
          { key: 'createdAt', label: 'Joined', render: (r) => dt(r.createdAt) },
          { key: 'disabled', label: 'Status', render: (r) => (r.disabled ? <Status s="disabled" /> : db.session === r.mobile ? <Status s="online" /> : <Status s="active" />), csv: (r) => (r.disabled ? 'disabled' : 'active') },
        ]} rows={rows} onRow={(r) => setFocus(r.mobile)} selected={(r) => r.mobile === focus} empty="No users. Seed some from Tools." />
      </div>
      {u ? <UserDetail u={u} /> : <div className="a-panel muted">Select a user to see full details.</div>}
    </div>
  );
}

function UserDetail({ u }) {
  const { db, act } = useAdmin();
  const [tab, setTab] = useState('Overview');
  const [amt, setAmt] = useState('');
  const [reason, setReason] = useState('test top-up');
  const [nick, setNick] = useState(u.nickname);
  const [note, setNote] = useState(u.note || '');
  const [msg, setMsg] = useState('');
  const [tag, setTag] = useState('');
  const [dm, setDm] = useState('');
  const m = u.mobile;
  const settled = u.bets.filter((b) => b.status !== 'pending');
  const won = settled.filter((b) => b.status === 'won');
  const staked = u.bets.reduce((s, b) => s + b.amount, 0);
  const net = won.reduce((s, b) => s + b.payout, 0) - settled.reduce((s, b) => s + b.amount, 0);
  const ledger = db.ledger.filter((l) => l.mobile === m);
  const invites = Object.values(db.users).filter((x) => x.invitedBy === m.slice(-6));
  const envs = db.envelopes.filter((e) => e.owner === m || e.claimedBy === m);

  function adjust(sign, n = Number(amt)) {
    if (!(n > 0)) return setMsg('Enter an amount');
    if (sign < 0 && n > u.coins) return setMsg('Cannot go below 0');
    act(`coins ${sign > 0 ? '+' : '-'}${n} → ${m} (${reason})`, (d) => moveCoins(d, m, sign * n, 'admin_adjust', reason || 'admin'));
    setMsg(`${sign > 0 ? 'Added' : 'Removed'} ${fmt(n)} coins`);
    setAmt('');
  }

  return (
    <div className="a-panel">
      <div className="a-userhead">
        <div className="a-avatar">{(u.nickname || m).slice(-1).toUpperCase()}</div>
        <div>
          <h3>{m} {u.nickname && <small>({u.nickname})</small>} <span className="a-badge vip">VIP {vipOf(staked)}</span> {(u.tags || []).map((t) => <span key={t} className="a-badge">{t}</span>)}</h3>
          <p className="muted">ID {m.slice(-5)} · invite code {m.slice(-6)} · invited by {u.invitedBy || '—'} · joined {dt(u.createdAt)} · last login {dt(u.lastLogin)}</p>
        </div>
        {u.disabled ? <Status s="disabled" /> : <Status s="active" />}
      </div>
      <div className="a-stats mini">
        <Stat label="Coins" value={fmt(u.coins)} />
        <Stat label="Bets" value={u.bets.length} sub={`${u.bets.length - settled.length} pending`} />
        <Stat label="Staked" value={fmt(staked)} />
        <Stat label="Win rate" value={settled.length ? `${Math.round((won.length / settled.length) * 100)}%` : '—'} />
        <Stat label="Net P/L" value={fmt(net)} tone={net >= 0 ? 'pos' : 'neg'} />
        <Stat label="Sign-in streak" value={u.sign.days} sub={`${fmt(u.sign.total)} earned`} />
      </div>
      <Tabs items={['Overview', 'Bets', 'Ledger', 'Invites', 'Envelopes', 'Draws', 'Complaints', 'Logins']} value={tab} onChange={setTab} />

      {tab === 'Overview' && (
        <div className="a-form">
          <label>Coins</label>
          <div className="a-row">
            <input className="a-input" inputMode="numeric" placeholder="Amount" value={amt} onChange={(e) => setAmt(e.target.value.replace(/[^\d.]/g, ''))} />
            <input className="a-input" placeholder="Reason" value={reason} onChange={(e) => setReason(e.target.value)} />
            <button className="a-btn primary" onClick={() => adjust(1)}>+ Add</button>
            <button className="a-btn" onClick={() => adjust(-1)}>− Remove</button>
          </div>
          <div className="a-row">
            {[1000, 10000, 100000].map((n) => <button key={n} className="a-btn" onClick={() => adjust(1, n)}>+{fmt(n)}</button>)}
            <button className="a-btn" onClick={() => u.coins > 0 && adjust(-1, u.coins)}>Set to 0</button>
          </div>
          <label>Profile</label>
          <div className="a-row">
            <input className="a-input" placeholder="Nickname" value={nick} onChange={(e) => setNick(e.target.value)} />
            <button className="a-btn" onClick={() => { act(`nickname ${m} → ${nick}`, (d) => { d.users[m] = { ...d.users[m], nickname: nick.trim() }; }); setMsg('Nickname saved'); }}>Save nickname</button>
          </div>
          <div className="a-row">
            <input className="a-input grow" placeholder="Internal admin note" value={note} onChange={(e) => setNote(e.target.value)} />
            <button className="a-btn" onClick={() => { act(`note ${m}`, (d) => { d.users[m] = { ...d.users[m], note }; }); setMsg('Note saved'); }}>Save note</button>
          </div>
          <label>Tags</label>
          <div className="a-row">
            {(u.tags || []).map((t) => <button key={t} className="a-btn sm" onClick={() => act(`untag ${m} ${t}`, (d) => { d.users[m] = { ...d.users[m], tags: (d.users[m].tags || []).filter((x) => x !== t) }; })}>{t} ✕</button>)}
            <input className="a-input small" placeholder="tag" value={tag} onChange={(e) => setTag(e.target.value)} />
            <button className="a-btn" onClick={() => { const t = tag.trim(); if (!t) return; act(`tag ${m} ${t}`, (d) => { d.users[m] = { ...d.users[m], tags: [...new Set([...(d.users[m].tags || []), t])] }; }); setTag(''); }}>Add tag</button>
          </div>
          <label>Send message</label>
          <div className="a-row">
            <input className="a-input grow" placeholder="Message to this user's inbox" value={dm} onChange={(e) => setDm(e.target.value)} />
            <button className="a-btn primary" onClick={() => { if (!dm.trim()) return; act(`message ${m}`, (d) => { d.messages = [{ id: uid(), to: m, title: 'Message from support', body: dm.trim(), at: Date.now(), readBy: [] }, ...d.messages]; }); setDm(''); setMsg('Message sent'); }}>Send</button>
          </div>
          <label>Account</label>
          <div className="a-row">
            <button className="a-btn" onClick={() => act(`${u.disabled ? 'enable' : 'disable'} ${m}`, (d) => { d.users[m] = { ...d.users[m], disabled: !u.disabled }; if (!u.disabled && d.session === m) d.session = null; })}>{u.disabled ? 'Enable account' : 'Disable account'}</button>
            <button className="a-btn" onClick={() => act(`reset sign-in/bonus timers ${m}`, (d) => { d.users[m] = { ...d.users[m], lastBonus: 0, drawUsed: { day: '', count: 0 }, sign: { ...d.users[m].sign, last: 0 } }; })}>Reset daily limits</button>
            {db.session === m && <button className="a-btn" onClick={() => act(`force logout ${m}`, (d) => { d.session = null; })}>Force logout</button>}
            <ConfirmBtn label="Reset user" onConfirm={() => act(`reset user ${m}`, (d) => { d.users[m] = { ...newUser(m, u.invitedBy), createdAt: u.createdAt }; })} />
            <ConfirmBtn label="Delete user" onConfirm={() => act(`delete user ${m}`, (d) => { delete d.users[m]; if (d.session === m) d.session = null; })} />
          </div>
          {msg && <p className="pos">{msg}</p>}
        </div>
      )}
      {tab === 'Bets' && <BetsTable rows={u.bets.map((b) => ({ ...b, mobile: m }))} hideUser />}
      {tab === 'Logins' && <Table cols={[{ key: 't', label: 'Login time', render: (r) => dt(r.t) }]} rows={(u.logins || []).map((t, i) => ({ id: i, t }))} empty="No logins recorded" />}
      {tab === 'Ledger' && <LedgerTable rows={ledger} hideUser />}
      {tab === 'Invites' && (
        <Table cols={[{ key: 'mobile', label: 'Invited user' }, { key: 'createdAt', label: 'Joined', render: (r) => dt(r.createdAt) }, { key: 'coins', label: 'Coins', render: (r) => fmt(r.coins) }, { key: 'n', label: 'Bets', render: (r) => r.bets.length, sort: (r) => r.bets.length }]} rows={invites} empty="No invites" />
      )}
      {tab === 'Envelopes' && <EnvTable rows={envs} />}
      {tab === 'Draws' && <Table cols={[{ key: 'at', label: 'Time', render: (r) => dt(r.at) }, { key: 'prize', label: 'Prize' }]} rows={u.draws.map((x, i) => ({ ...x, id: i }))} empty="No draws" />}
      {tab === 'Complaints' && <Table cols={[{ key: 'createdAt', label: 'Time', render: (r) => dt(r.createdAt) }, { key: 'type', label: 'Type' }, { key: 'description', label: 'Description' }, { key: 'status', label: 'Status', render: (r) => <Status s={r.status} /> }, { key: 'reply', label: 'Reply' }]} rows={u.complaints} empty="No complaints" />}
    </div>
  );
}

/* ---------------- Bets ---------------- */
function BetsTable({ rows, hideUser, openUser }) {
  const { act, canWrite } = useAdmin();
  const refund = (b) => act(`refund bet ${b.mobile} ${b.room}:${b.period} ${b.amount}`, (d) => voidBet(d, b.mobile, b.id, 'admin refund'));
  return (
    <Table csv="bets.csv" cols={[
      { key: 'createdAt', label: 'Time', render: (r) => dt(r.createdAt) },
      ...(hideUser ? [] : [{ key: 'mobile', label: 'User', render: (r) => <a onClick={(e) => { e.stopPropagation(); openUser?.(r.mobile); }}>{r.mobile}</a>, csv: (r) => r.mobile }]),
      { key: 'room', label: 'Room', render: (r) => roomName(r.room) },
      { key: 'period', label: 'Period' },
      { key: 'selection', label: 'Pick', render: (r) => <Pick sel={r.selection} />, csv: (r) => selectionLabel(r.selection), sort: (r) => String(r.selection) },
      { key: 'amount', label: 'Stake', render: (r) => fmt(r.amount) },
      { key: 'result', label: 'Result', render: (r) => <Ball n={r.result} />, csv: (r) => r.result ?? '' },
      { key: 'status', label: 'Status', render: (r) => <Status s={r.status} />, csv: (r) => r.status },
      { key: 'payout', label: 'Payout', render: (r) => (r.status === 'won' ? fmt(r.payout) : r.status === 'lost' ? '0' : r.status === 'void' ? 'refunded' : '—'), cls: (r) => (r.status === 'won' ? 'pos' : '') },
      ...(canWrite ? [{ key: 'act', label: '', csv: () => '', render: (r) => (r.status === 'pending' ? <ConfirmBtn className="a-btn sm danger" label="Refund" onConfirm={() => refund(r)} /> : null) }] : []),
    ]} rows={rows} empty="No bets" />
  );
}

function Bets({ openUser }) {
  const { allBets } = useAdmin();
  const [f, setF] = useState({ q: '', room: '', status: '', period: '', pick: '' });
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const rows = allBets.filter((b) => (!f.q || b.mobile.includes(f.q)) && (!f.room || b.room === f.room) && (!f.status || b.status === f.status) && (!f.period || b.period.includes(f.period)) && (!f.pick || String(b.selection) === f.pick));
  const stake = rows.reduce((s, b) => s + b.amount, 0);
  const paid = rows.reduce((s, b) => s + (b.payout || 0), 0);
  return (
    <div className="a-panel">
      <Filters>
        <input className="a-input" placeholder="Mobile" value={f.q} onChange={set('q')} />
        <input className="a-input" placeholder="Period" value={f.period} onChange={set('period')} />
        <select className="a-input" value={f.room} onChange={set('room')}><option value="">All rooms</option>{ALL_ROOMS.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select>
        <select className="a-input" value={f.status} onChange={set('status')}><option value="">All status</option>{['pending', 'won', 'lost', 'void'].map((s) => <option key={s}>{s}</option>)}</select>
        <select className="a-input" value={f.pick} onChange={set('pick')}><option value="">All picks</option>{['teal', 'amber', 'indigo'].map((c) => <option key={c} value={c}>{COLORS[c].label}</option>)}{Array.from({ length: 10 }, (_, n) => <option key={n} value={n}>Number {n}</option>)}</select>
      </Filters>
      <div className="a-stats mini">
        <Stat label="Bets" value={rows.length} />
        <Stat label="Stake" value={fmt(stake)} />
        <Stat label="Payout" value={fmt(paid)} />
        <Stat label="House" value={fmt(rows.filter((b) => b.status !== 'pending').reduce((s, b) => s + b.amount - (b.payout || 0), 0))} />
      </div>
      <BetsTable rows={rows} openUser={openUser} />
    </div>
  );
}

/* ---------------- Rounds ---------------- */
function Rounds({ openUser }) {
  const { db, act, now, allBets } = useAdmin();
  const [room, setRoom] = useState(ALL_ROOMS[0].id);
  const [count, setCount] = useState(50);
  const round = roundAt(now);
  const next = roundAt(round.endsAt + 1);
  const force = (r, period, n) => act(n === null ? `clear forced result ${r} ${period}` : `force result ${r} ${period} = ${n}`, (d) => {
    const o = { ...(d.overrides[r] || {}) };
    if (n === null) delete o[period]; else o[period] = n;
    d.overrides[r] = o;
  });

  const history = useMemo(() => {
    const out = [];
    for (let k = 1; k <= count; k++) {
      const r = roundAt(round.startsAt - (k - 1) * ROUND_SEC * 1000 - 1);
      const bs = allBets.filter((b) => b.room === room && b.period === r.period);
      const stake = bs.reduce((s, b) => s + b.amount, 0);
      const paid = bs.reduce((s, b) => s + (b.payout || 0), 0);
      out.push({ id: r.period, period: r.period, n: resultFor(room, r.period), forced: db.overrides[room]?.[r.period] !== undefined, bets: bs.length, stake, paid, house: stake - paid });
    }
    return out;
  }, [room, round.period, count, allBets, db.overrides]);

  return (
    <>
      <div className="a-banner">Test mode: forcing a result is only for checking settlement. Never ship this to production — live results must come from the provably fair engine.</div>
      <div className="a-rooms">
        {ALL_ROOMS.map((r) => {
          const bets = allBets.filter((b) => b.room === r.id && b.period === round.period);
          const by = {};
          bets.forEach((b) => { const k = selectionLabel(b.selection); by[k] = (by[k] || 0) + b.amount; });
          const forced = db.overrides[r.id]?.[round.period];
          const forcedNext = db.overrides[r.id]?.[next.period];
          const exposure = Array.from({ length: 10 }, (_, n) => bets.reduce((s, b) => s + payoutFor(b.selection, b.amount, n), 0));
          return (
            <div key={r.id} className="a-panel">
              <h3>{r.name} {!r.enabled && <span className="a-badge lost">closed</span>}</h3>
              <p>Live bets <b>{bets.length}</b> · stake <b>{fmt(bets.reduce((s, b) => s + b.amount, 0))}</b></p>
              <div className="a-chips">{Object.entries(by).map(([k, v]) => <span key={k}>{k}: {fmt(v)}</span>)}{!bets.length && <span className="muted">no bets</span>}</div>
              <p className="muted">Natural result: {mockResult(r.id, round.period)} {forced !== undefined && <b className="neg">→ forced {forced}</b>}</p>
              <label className="a-label">Payout if result is… (exposure)</label>
              <div className="a-exposure">{exposure.map((v, n) => <span key={n}><Ball n={n} />{fmt(v)}</span>)}</div>
              <label className="a-label">Force this period ({round.period})</label>
              <div className="a-nums">
                {Array.from({ length: 10 }, (_, n) => <button key={n} className={forced === n ? 'on' : ''} style={{ background: numberBg(n) }} onClick={() => force(r.id, round.period, n)}>{n}</button>)}
                {forced !== undefined && <button className="clear" onClick={() => force(r.id, round.period, null)}>clear</button>}
              </div>
              <label className="a-label">Force next period ({next.period})</label>
              <div className="a-nums">
                {Array.from({ length: 10 }, (_, n) => <button key={n} className={`plain ${forcedNext === n ? 'on' : ''}`} onClick={() => force(r.id, next.period, n)}>{n}</button>)}
                {forcedNext !== undefined && <button className="clear" onClick={() => force(r.id, next.period, null)}>clear</button>}
              </div>
              {bets.some((b) => b.status === 'pending') && <ConfirmBtn label={`Void period & refund ${bets.filter((b) => b.status === 'pending').length} bets`} onConfirm={() => act(`void ${r.id} ${round.period}`, (d) => bets.filter((b) => b.status === 'pending').forEach((b) => voidBet(d, b.mobile, b.id, 'round voided')))} />}
              {bets.length > 0 && <details><summary>Bet list</summary><BetsTable rows={bets} openUser={openUser} /></details>}
            </div>
          );
        })}
      </div>
      <div className="a-panel" style={{ marginTop: 16 }}>
        <h3>Round history</h3>
        <Filters>
          <select className="a-input" value={room} onChange={(e) => setRoom(e.target.value)}>{ALL_ROOMS.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select>
          <select className="a-input" value={count} onChange={(e) => setCount(+e.target.value)}>{[50, 100, 200, 480].map((n) => <option key={n} value={n}>Last {n}</option>)}</select>
        </Filters>
        <Table csv={`rounds-${room}.csv`} cols={[
          { key: 'period', label: 'Period' },
          { key: 'n', label: 'Result', render: (r) => <>{<Ball n={r.n} />} {r.forced && <span className="a-badge lost">forced</span>}</>, csv: (r) => r.n },
          { key: 'colors', label: 'Colour', render: (r) => colorsOf(r.n).map((c) => COLORS[c].label).join(' + '), csv: (r) => colorsOf(r.n).map((c) => COLORS[c].label).join('+') },
          { key: 'bets', label: 'Bets' },
          { key: 'stake', label: 'Stake', render: (r) => fmt(r.stake) },
          { key: 'paid', label: 'Payout', render: (r) => fmt(r.paid) },
          { key: 'house', label: 'House', render: (r) => fmt(r.house), cls: (r) => (r.house >= 0 ? 'pos' : 'neg') },
        ]} rows={history} />
      </div>
    </>
  );
}

/* ---------------- Ledger ---------------- */
function LedgerTable({ rows, hideUser, openUser }) {
  return (
    <Table csv="ledger.csv" cols={[
      { key: 'at', label: 'Time', render: (r) => dt(r.at), csv: (r) => new Date(r.at).toISOString() },
      ...(hideUser ? [] : [{ key: 'mobile', label: 'User', render: (r) => <a onClick={(e) => { e.stopPropagation(); openUser?.(r.mobile); }}>{r.mobile}</a>, csv: (r) => r.mobile }]),
      { key: 'type', label: 'Type' },
      { key: 'delta', label: 'Δ Coins', render: (r) => `${r.delta >= 0 ? '+' : ''}${fmt(r.delta)}`, cls: (r) => (r.delta >= 0 ? 'pos' : 'neg') },
      { key: 'balance', label: 'Balance', render: (r) => fmt(r.balance) },
      { key: 'ref', label: 'Ref' },
    ]} rows={rows} empty="No ledger rows" />
  );
}
function Ledger({ openUser }) {
  const { db } = useAdmin();
  const [who, setWho] = useState('');
  const [type, setType] = useState('');
  const [day, setDay] = useState('');
  const rows = db.ledger.filter((l) => (!who || l.mobile.includes(who)) && (!type || l.type === type) && (!day || dayKey(l.at) === day));
  const byType = LEDGER_TYPES.map((t) => [t, rows.filter((l) => l.type === t).reduce((s, l) => s + l.delta, 0)]).filter(([, v]) => v);
  return (
    <div className="a-panel">
      <Filters>
        <input className="a-input" placeholder="Mobile" value={who} onChange={(e) => setWho(e.target.value)} />
        <select className="a-input" value={type} onChange={(e) => setType(e.target.value)}><option value="">All types</option>{LEDGER_TYPES.map((t) => <option key={t}>{t}</option>)}</select>
        <input className="a-input" type="date" value={day} onChange={(e) => setDay(e.target.value)} />
        <span className="muted">{rows.length} rows · net {fmt(rows.reduce((s, l) => s + l.delta, 0))}</span>
      </Filters>
      <div className="a-chips">{byType.map(([t, v]) => <span key={t}>{t}: <b className={v >= 0 ? 'pos' : 'neg'}>{fmt(v)}</b></span>)}</div>
      <LedgerTable rows={rows} openUser={openUser} />
    </div>
  );
}

/* ---------------- Red envelopes ---------------- */
function EnvTable({ rows, onRevoke, openUser }) {
  return (
    <Table csv="envelopes.csv" cols={[
      { key: 'code', label: 'Code' },
      { key: 'owner', label: 'Created by', render: (r) => <a onClick={(e) => { e.stopPropagation(); openUser?.(r.owner); }}>{r.owner}</a>, csv: (r) => r.owner },
      { key: 'amount', label: 'Amount', render: (r) => fmt(r.amount) },
      { key: 'createdAt', label: 'Created', render: (r) => dt(r.createdAt) },
      { key: 'status', label: 'Status', render: (r) => <Status s={r.revoked ? 'revoked' : r.claimedBy ? 'claimed' : 'waiting'} />, csv: (r) => (r.revoked ? 'revoked' : r.claimedBy ? 'claimed' : 'waiting') },
      { key: 'claimedBy', label: 'Claimed by', render: (r) => r.claimedBy || '—' },
      { key: 'claimedAt', label: 'Claimed at', render: (r) => dt(r.claimedAt) },
      ...(onRevoke ? [{ key: 'x', label: '', render: (r) => (!r.claimedBy && !r.revoked ? <button className="a-btn sm danger" onClick={(e) => { e.stopPropagation(); onRevoke(r); }}>Revoke + refund</button> : null) }] : []),
    ]} rows={rows} empty="No red envelopes" />
  );
}
function Envelopes({ openUser }) {
  const { db, act } = useAdmin();
  const [st, setSt] = useState('');
  const status = (e) => (e.revoked ? 'revoked' : e.claimedBy ? 'claimed' : 'waiting');
  const rows = db.envelopes.filter((e) => !st || status(e) === st);
  const revoke = (e) => act(`revoke envelope ${e.code}`, (d) => {
    d.envelopes = d.envelopes.map((x) => (x.code === e.code ? { ...x, revoked: true } : x));
    moveCoins(d, e.owner, e.amount, 'envelope_refund', e.code);
  });
  return (
    <div className="a-panel">
      <div className="a-stats mini">
        <Stat label="Envelopes" value={db.envelopes.length} />
        <Stat label="Waiting" value={db.envelopes.filter((e) => status(e) === 'waiting').length} sub={fmt(db.envelopes.filter((e) => status(e) === 'waiting').reduce((s, e) => s + e.amount, 0)) + ' coins locked'} />
        <Stat label="Claimed" value={db.envelopes.filter((e) => e.claimedBy).length} />
        <Stat label="Revoked" value={db.envelopes.filter((e) => e.revoked).length} />
      </div>
      <Filters><select className="a-input" value={st} onChange={(e) => setSt(e.target.value)}><option value="">All</option><option>waiting</option><option>claimed</option><option>revoked</option></select></Filters>
      <EnvTable rows={rows} onRevoke={revoke} openUser={openUser} />
    </div>
  );
}

/* ---------------- Referrals ---------------- */
function Referrals({ openUser }) {
  const { db } = useAdmin();
  const users = Object.values(db.users);
  const rows = users.map((u) => {
    const inv = users.filter((x) => x.invitedBy === u.mobile.slice(-6));
    return { ...u, code: u.mobile.slice(-6), n: inv.length, invitees: inv, earned: db.ledger.filter((l) => l.mobile === u.mobile && l.type === 'invite_bonus' && l.ref.startsWith('invited ')).reduce((s, l) => s + l.delta, 0) };
  }).filter((r) => r.n > 0);
  const [open, setOpen] = useState(null);
  const sel = rows.find((r) => r.mobile === open);
  return (
    <div className="a-split">
      <div className="a-panel">
        <div className="a-stats mini">
          <Stat label="Referred users" value={users.filter((u) => u.invitedBy).length} />
          <Stat label="Active inviters" value={rows.length} />
          <Stat label="Invite bonus paid" value={fmt(db.ledger.filter((l) => l.type === 'invite_bonus').reduce((s, l) => s + l.delta, 0))} />
        </div>
        <Table csv="referrals.csv" cols={[
          { key: 'mobile', label: 'Inviter' }, { key: 'code', label: 'Code' }, { key: 'n', label: 'Invited' },
          { key: 'earned', label: 'Earned', render: (r) => fmt(r.earned) },
        ]} rows={rows} onRow={(r) => setOpen(r.mobile)} selected={(r) => r.mobile === open} empty="No referrals yet" />
      </div>
      <div className="a-panel">
        {sel ? (
          <>
            <h3>Invited by {sel.mobile} <a onClick={() => openUser(sel.mobile)}>open user →</a></h3>
            <Table cols={[{ key: 'mobile', label: 'User' }, { key: 'createdAt', label: 'Joined', render: (r) => dt(r.createdAt) }, { key: 'coins', label: 'Coins', render: (r) => fmt(r.coins) }, { key: 'b', label: 'Bets', render: (r) => r.bets.length, sort: (r) => r.bets.length }]} rows={sel.invitees} onRow={(r) => openUser(r.mobile)} />
          </>
        ) : <p className="muted">Select an inviter.</p>}
      </div>
    </div>
  );
}

/* ---------------- Luck draw ---------------- */
function Draws({ openUser }) {
  const { db } = useAdmin();
  const rows = Object.values(db.users).flatMap((u) => u.draws.map((d, i) => ({ ...d, id: `${u.mobile}-${i}`, mobile: u.mobile }))).sort((a, b) => b.at - a.at);
  const total = rows.reduce((s, d) => s + d.prize, 0);
  return (
    <div className="a-panel">
      <div className="a-stats mini">
        <Stat label="Draws" value={rows.length} />
        <Stat label="Coins given" value={fmt(total)} />
        <Stat label="Average prize" value={rows.length ? fmt(total / rows.length) : '—'} />
        <Stat label="Jackpots (500)" value={rows.filter((d) => d.prize === 500).length} />
      </div>
      <Table csv="draws.csv" cols={[{ key: 'at', label: 'Time', render: (r) => dt(r.at) }, { key: 'mobile', label: 'User' }, { key: 'prize', label: 'Prize' }]} rows={rows} onRow={(r) => openUser(r.mobile)} empty="No draws yet" />
    </div>
  );
}

/* ---------------- Complaints ---------------- */
function ComplaintsAdmin({ openUser }) {
  const { db, act } = useAdmin();
  const [tab, setTab] = useState('wait');
  const [reply, setReply] = useState({});
  const all = Object.values(db.users).flatMap((u) => u.complaints.map((c) => ({ ...c, mobile: u.mobile }))).sort((a, b) => b.createdAt - a.createdAt);
  const list = all.filter((c) => c.status === tab);
  const setStatus = (c, status) => act(`complaint ${c.id} → ${status}`, (d) => {
    const u = d.users[c.mobile];
    d.users[c.mobile] = { ...u, complaints: u.complaints.map((x) => (x.id === c.id ? { ...x, status, reply: status === 'completed' ? reply[c.id] || x.reply || 'Resolved' : x.reply, repliedAt: Date.now() } : x)) };
  });
  return (
    <div className="a-panel">
      <Tabs items={['wait', 'completed']} value={tab} onChange={setTab} />
      {list.length === 0 && <p className="muted">Nothing here.</p>}
      {list.map((c) => (
        <div key={c.id} className="a-ticket">
          <p><b>{c.type}</b> · <a onClick={() => openUser(c.mobile)}>{c.mobile}</a> · {dt(c.createdAt)} · <Status s={c.status} /></p>
          <p>{c.outId && <>Order <b>{c.outId}</b> · </>}{c.whatsapp && <>WhatsApp {c.whatsapp} · </>}{c.description}</p>
          {c.status === 'wait' ? (
            <div className="a-row">
              <input className="a-input grow" placeholder="Reply to user" value={reply[c.id] || ''} onChange={(e) => setReply({ ...reply, [c.id]: e.target.value })} />
              <button className="a-btn primary" onClick={() => setStatus(c, 'completed')}>Reply & complete</button>
            </div>
          ) : (
            <div className="a-row"><span className="muted">Reply: {c.reply} · {dt(c.repliedAt)}</span><button className="a-btn sm" onClick={() => setStatus(c, 'wait')}>Reopen</button></div>
          )}
        </div>
      ))}
    </div>
  );
}

/* ---------------- Notices ---------------- */
function Notices() {
  const { db, act } = useAdmin();
  const [f, setF] = useState({ title: '', body: '', type: 'bell', start: '', end: '' });
  const add = () => {
    if (!f.title.trim()) return;
    act(`notice added: ${f.title}`, (d) => { d.notices = [{ id: uid(), title: f.title.trim(), body: f.body.trim(), type: f.type, startAt: f.start ? new Date(f.start).getTime() : null, endAt: f.end ? new Date(f.end).getTime() : null, active: true, at: Date.now() }, ...d.notices]; });
    setF({ title: '', body: '', type: 'bell', start: '', end: '' });
  };
  return (
    <div className="a-grid2">
      <div className="a-panel a-form">
        <h3>New notice</h3>
        <p className="muted">Bell notices appear under 🔔 on My. Popup notices open once for every player when they visit.</p>
        <select className="a-input" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}><option value="bell">Bell (inbox style)</option><option value="popup">Popup (shown once)</option></select>
        <div className="a-row"><label className="a-check">Start <input className="a-input" type="datetime-local" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></label><label className="a-check">End <input className="a-input" type="datetime-local" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} /></label></div>
        <input className="a-input" placeholder="Title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
        <textarea className="a-input" rows={5} placeholder="Message" value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
        <button className="a-btn primary" onClick={add}>Publish</button>
      </div>
      <div className="a-panel">
        <h3>All notices</h3>
        {db.notices.length === 0 && <p className="muted">No notices.</p>}
        {db.notices.map((n) => (
          <div key={n.id} className="a-ticket">
            <p><b>{n.title}</b> · {n.type === 'popup' ? 'popup' : 'bell'} · {dt(n.at)} · <Status s={n.active ? 'active' : 'hidden'} />{(n.startAt || n.endAt) && <span className="muted"> · {n.startAt ? dt(n.startAt) : '…'} → {n.endAt ? dt(n.endAt) : '…'}</span>}</p>
            <p>{n.body}</p>
            <div className="a-row">
              <button className="a-btn sm" onClick={() => act(`notice ${n.active ? 'hidden' : 'shown'}: ${n.title}`, (d) => { d.notices = d.notices.map((x) => (x.id === n.id ? { ...x, active: !x.active } : x)); })}>{n.active ? 'Hide' : 'Show'}</button>
              <button className="a-btn sm danger" onClick={() => act(`notice deleted: ${n.title}`, (d) => { d.notices = d.notices.filter((x) => x.id !== n.id); })}>Delete</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ---------------- Settings ---------------- */
const FIELDS = [
  ['Game', [['fee', 'Service fee (0.02 = 2%)', 0.001], ['lockSec', 'Betting lock before result (seconds)', 1], ['minBet', 'Minimum order', 1], ['maxBet', 'Maximum order', 1]]],
  ['Payout multipliers', [['multColor', 'Green / Red', 0.1], ['multColorHalf', 'Green/Red when result is 0 or 5', 0.1], ['multViolet', 'Violet (0 or 5)', 0.1], ['multNumber', 'Exact number', 0.1]]],
  ['Rewards (coins)', [['dailyBonus', 'Daily bonus / register bonus', 1], ['inviteBonus', 'Invite bonus (each side)', 1], ['signBase', 'Sign-in base', 1], ['signStep', 'Sign-in step per streak day', 1], ['signMax', 'Sign-in max per day', 1], ['envelopeMin', 'Red envelope minimum', 1]]],
  ['Luck draw', [['freeDraws', 'Free draws per day', 1], ['drawPerBets', '+1 draw every N bets', 1]]],
  ['Alerts', [['alertBigWin', 'Flag a single win above (coins)', 1], ['alertBetsPerPeriod', 'Flag a user with more bets in one period than', 1]]],
];
function Settings() {
  const { db, act } = useAdmin();
  const [s, setS] = useState(() => ({ ...DEFAULT_SETTINGS, ...db.settings, rooms: { ...DEFAULT_SETTINGS.rooms, ...(db.settings?.rooms || {}) } }));
  const [msg, setMsg] = useState('');
  const num = (k) => (e) => setS({ ...s, [k]: e.target.value === '' ? '' : Number(e.target.value) });
  const save = () => {
    const bad = FIELDS.flatMap(([, f]) => f).find(([k]) => !(Number(s[k]) >= 0) || s[k] === '');
    if (bad) return setMsg(`Invalid value: ${bad[1]}`);
    if (s.fee >= 1) return setMsg('Fee must be below 1');
    act('settings saved', (d) => { d.settings = s; });
    setMsg('Saved — applied to every open tab');
  };
  // Expected return to player for a colour bet (fair random results)
  const rtpColor = ((4 * s.multColor + 1 * s.multColorHalf) / 10) * (1 - s.fee);
  const rtpViolet = (2 / 10) * s.multViolet * (1 - s.fee);
  const rtpNum = (1 / 10) * s.multNumber * (1 - s.fee);
  return (
    <div className="a-grid2">
      <div className="a-panel a-form">
        {FIELDS.map(([group, fields]) => (
          <fieldset key={group}>
            <legend>{group}</legend>
            {fields.map(([k, label, step]) => (
              <label key={k} className="a-field"><span>{label}</span><input className="a-input" type="number" step={step} value={s[k]} onChange={num(k)} /></label>
            ))}
          </fieldset>
        ))}
        <fieldset>
          <legend>Rooms</legend>
          {Object.entries(s.rooms).map(([id, r]) => (
            <div key={id} className="a-row">
              <input className="a-input" value={r.name} onChange={(e) => setS({ ...s, rooms: { ...s.rooms, [id]: { ...r, name: e.target.value } } })} />
              <label className="a-check"><input type="checkbox" checked={r.enabled} onChange={(e) => setS({ ...s, rooms: { ...s.rooms, [id]: { ...r, enabled: e.target.checked } } })} /> Open</label>
            </div>
          ))}
        </fieldset>
        <fieldset>
          <legend>VIP levels (lifetime stake needed for V0, V1, V2…)</legend>
          <input className="a-input" value={(s.vipLevels || []).join(', ')} onChange={(e) => setS({ ...s, vipLevels: e.target.value.split(',').map((x) => Number(x.trim())).filter((x) => !Number.isNaN(x)) })} />
        </fieldset>
        <label className="a-check big"><input type="checkbox" checked={s.maintenance} onChange={(e) => setS({ ...s, maintenance: e.target.checked })} /> Maintenance mode (blocks new orders)</label>
        <div className="a-row">
          <button className="a-btn primary" onClick={save}>Save settings</button>
          <button className="a-btn" onClick={() => setS({ ...DEFAULT_SETTINGS })}>Load defaults</button>
        </div>
        {msg && <p className={msg.startsWith('Saved') ? 'pos' : 'neg'}>{msg}</p>}
      </div>
      <div className="a-panel">
        <h3>Return-to-player check</h3>
        <p className="muted">With fair random results, the expected coins returned per 100 staked:</p>
        <div className="a-stats mini">
          <Stat label="Green / Red" value={fmt(rtpColor * 100)} tone={rtpColor <= 1 ? 'pos' : 'neg'} />
          <Stat label="Violet" value={fmt(rtpViolet * 100)} tone={rtpViolet <= 1 ? 'pos' : 'neg'} />
          <Stat label="Number" value={fmt(rtpNum * 100)} tone={rtpNum <= 1 ? 'pos' : 'neg'} />
        </div>
        <p className="muted">Above 100 means players gain coins on average and the coin economy inflates. Fixed: round length {ROUND_SEC}s (480 periods/day).</p>
      </div>
    </div>
  );
}

/* ---------------- Audit log ---------------- */
function AuditLog() {
  const { db } = useAdmin();
  const [q, setQ] = useState('');
  const rows = (db.audit || []).filter((a) => !q || `${a.action} ${a.actor || ''}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="a-panel">
      <Filters><input className="a-input" placeholder="Search actions" value={q} onChange={(e) => setQ(e.target.value)} /></Filters>
      <Table csv="audit.csv" cols={[{ key: 'at', label: 'Time', render: (r) => dt(r.at) }, { key: 'actor', label: 'Admin', render: (r) => r.actor || '—' }, { key: 'action', label: 'Action' }]} rows={rows} empty="No admin actions yet" />
    </div>
  );
}

/* ---------------- Tools ---------------- */
function Tools() {
  const { db, act, now, setDb } = useAdmin();
  const [n, setN] = useState(5);
  const [msg, setMsg] = useState('');

  function seed() {
    act(`seed ${n} test users`, (d) => {
      let made = 0;
      for (let i = 0; made < n && i < 1000; i++) {
        const m = `90000${String(Math.floor(Math.random() * 100000)).padStart(5, '0')}`;
        if (d.users[m]) continue;
        d.users[m] = { ...newUser(m), nickname: `Tester${Object.keys(d.users).length + 1}` };
        moveCoins(d, m, 10000, 'admin_adjust', 'seed test user');
        made++;
      }
    });
    setMsg(`Seeded ${n} test users with 10,000 coins each`);
  }
  function simulate() {
    const round = roundAt(now);
    if (round.endsAt - now <= LOCK_SEC * 1000) return setMsg('Betting is locked — try in the next period');
    const sels = ['teal', 'amber', 'indigo', 0, 1, 2, 3, 4, 5, 6, 7, 8, 9];
    act(`simulate bets ${round.period}`, (d) => {
      Object.values(d.users).forEach((u) => {
        if (u.disabled) return;
        ALL_ROOMS.filter((r) => r.enabled).forEach((r) => {
          const amount = [10, 50, 100][Math.floor(Math.random() * 3)];
          if (d.users[u.mobile].coins < amount) return;
          const selection = sels[Math.floor(Math.random() * sels.length)];
          const bet = { id: uid(), room: r.id, period: round.period, endsAt: round.endsAt, selection, amount, status: 'pending', createdAt: Date.now() };
          d.users[u.mobile] = { ...d.users[u.mobile], bets: [bet, ...d.users[u.mobile].bets].slice(0, 1000) };
          moveCoins(d, u.mobile, -amount, 'bet', `${r.id}:${round.period}`);
        });
      });
    });
    setMsg(`Placed random bets for all users on ${round.period}`);
  }
  function topUpAll() {
    act('top-up all users +5000', (d) => Object.keys(d.users).forEach((m) => moveCoins(d, m, 5000, 'admin_adjust', 'bulk top-up')));
    setMsg('Added 5,000 coins to every user');
  }
  function importJson(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    file.text().then((t) => {
      try {
        const data = JSON.parse(t);
        if (!data.users || !data.ledger) throw new Error('not a ColorRush DB');
        setDb({ ...emptyDb(), ...data });
        setMsg('Test DB imported');
      } catch (err) {
        setMsg(`Import failed: ${err.message}`);
      }
    });
  }
  function exportJson() {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(db, null, 2)], { type: 'application/json' }));
    a.download = `colorrush-testdb-${dayKey()}.json`;
    a.click();
  }
  const size = (() => { try { return (localStorage.getItem('colorrush_db_v3') || '').length; } catch { return 0; } })();

  return (
    <div className="a-panel tools">
      <div className="a-row"><input className="a-input small" type="number" min="1" max="50" value={n} onChange={(e) => setN(Math.max(1, Math.min(50, +e.target.value || 1)))} /><button className="a-btn primary" onClick={seed}>Seed test users</button></div>
      <div className="a-row"><button className="a-btn" onClick={simulate}>Simulate random bets (current period, open rooms)</button><button className="a-btn" onClick={topUpAll}>Top-up every user +5,000</button></div>
      <div className="a-row"><button className="a-btn" onClick={() => { act('settle now', (d) => settleAll(d, Date.now())); setMsg('Settled every finished round'); }}>Settle finished rounds now</button><button className="a-btn" onClick={() => { act('clear all forced results', (d) => { d.overrides = {}; }); setMsg('Forced results cleared'); }}>Clear all forced results</button></div>
      <div className="a-row"><button className="a-btn" onClick={exportJson}>Export test DB (JSON)</button><label className="a-btn">Import test DB<input type="file" accept="application/json" hidden onChange={importJson} /></label></div>
      <div className="a-row"><ConfirmBtn label="Wipe all test data" onConfirm={() => { setDb(emptyDb()); setMsg('All test data wiped'); }} /></div>
      {msg && <p className="pos">{msg}</p>}
      <p className="muted">Users {Object.keys(db.users).length} · ledger rows {db.ledger.length} · envelopes {db.envelopes.length} · audit {(db.audit || []).length} · storage {(size / 1024).toFixed(1)} KB of ~5,000 KB</p>
    </div>
  );
}

/* ---------------- Reports ---------------- */
const BONUS_TYPES = ['register_bonus', 'daily_bonus', 'sign_in', 'invite_bonus', 'luck_draw', 'gift_code'];
function Reports() {
  const { db, now, allBets } = useAdmin();
  const [days, setDays] = useState(30);
  const users = Object.values(db.users);
  const rows = Array.from({ length: days }, (_, i) => {
    const d = dayKey(now - i * 86400000);
    const bs = allBets.filter((b) => dayKey(b.createdAt) === d && b.status !== 'void');
    const stake = bs.reduce((s, b) => s + b.amount, 0);
    const paid = bs.reduce((s, b) => s + (b.payout || 0), 0);
    const led = db.ledger.filter((l) => dayKey(l.at) === d);
    return {
      id: d, day: d,
      newUsers: users.filter((u) => dayKey(u.createdAt) === d).length,
      active: new Set(bs.map((b) => b.mobile)).size,
      bets: bs.length, stake, paid,
      house: bs.filter((b) => b.status !== 'pending').reduce((s, b) => s + b.amount - (b.payout || 0), 0),
      bonuses: led.filter((l) => BONUS_TYPES.includes(l.type)).reduce((s, l) => s + l.delta, 0),
      admin: led.filter((l) => l.type === 'admin_adjust').reduce((s, l) => s + l.delta, 0),
      refunds: led.filter((l) => l.type === 'refund').reduce((s, l) => s + l.delta, 0),
    };
  });
  const tot = (k) => rows.reduce((s, r) => s + r[k], 0);
  return (
    <div className="a-panel">
      <Filters>
        <select className="a-input" value={days} onChange={(e) => setDays(+e.target.value)}>{[7, 14, 30, 60, 90].map((n) => <option key={n} value={n}>Last {n} days</option>)}</select>
      </Filters>
      <div className="a-stats mini">
        <Stat label="New users" value={tot('newUsers')} />
        <Stat label="Bets" value={tot('bets')} />
        <Stat label="Stake" value={fmt(tot('stake'))} />
        <Stat label="Payout" value={fmt(tot('paid'))} />
        <Stat label="House" value={fmt(tot('house'))} tone={tot('house') >= 0 ? 'pos' : 'neg'} />
        <Stat label="Bonuses issued" value={fmt(tot('bonuses'))} />
        <Stat label="Admin adjustments" value={fmt(tot('admin'))} />
      </div>
      <Table csv={`report-${days}d.csv`} pageSize={30} cols={[
        { key: 'day', label: 'Date' }, { key: 'newUsers', label: 'New users' }, { key: 'active', label: 'Active players' },
        { key: 'bets', label: 'Bets' }, { key: 'stake', label: 'Stake', render: (r) => fmt(r.stake) }, { key: 'paid', label: 'Payout', render: (r) => fmt(r.paid) },
        { key: 'house', label: 'House', render: (r) => fmt(r.house), cls: (r) => (r.house >= 0 ? 'pos' : 'neg') },
        { key: 'bonuses', label: 'Bonuses', render: (r) => fmt(r.bonuses) }, { key: 'admin', label: 'Admin adj.', render: (r) => fmt(r.admin) },
        { key: 'refunds', label: 'Refunds', render: (r) => fmt(r.refunds) },
      ]} rows={rows} />
    </div>
  );
}

/* ---------------- Alerts / monitoring ---------------- */
function Alerts({ openUser }) {
  const { db, allBets } = useAdmin();
  const S = SETTINGS;
  const bigWins = allBets.filter((b) => b.status === 'won' && b.payout >= S.alertBigWin).map((b) => ({ ...b, kind: 'Big win', detail: `${fmt(b.payout)} on ${selectionLabel(b.selection)} (${roomName(b.room)} ${b.period})`, at: b.settledAt || b.createdAt }));
  const perPeriod = {};
  allBets.forEach((b) => { const k = `${b.mobile}|${b.period}`; perPeriod[k] = (perPeriod[k] || 0) + 1; });
  const heavy = Object.entries(perPeriod).filter(([, n]) => n > S.alertBetsPerPeriod).map(([k, n]) => { const [mobile, period] = k.split('|'); return { id: k, mobile, kind: 'Heavy betting', detail: `${n} bets in period ${period}`, at: 0 }; });
  // Reconciliation: each user's coins must equal the sum of their ledger rows
  const recon = Object.values(db.users).map((u) => {
    const sum = db.ledger.filter((l) => l.mobile === u.mobile).reduce((s, l) => s + l.delta, 0);
    return { mobile: u.mobile, coins: u.coins, ledger: Math.round(sum * 100) / 100, diff: Math.round((u.coins - sum) * 100) / 100 };
  });
  const mismatches = recon.filter((r) => Math.abs(r.diff) > 0.01);
  const neg = Object.values(db.users).filter((u) => u.coins < 0);
  const alerts = [...bigWins, ...heavy, ...mismatches.map((r) => ({ id: `m${r.mobile}`, mobile: r.mobile, kind: 'Ledger mismatch', detail: `coins ${fmt(r.coins)} vs ledger ${fmt(r.ledger)}`, at: 0 })), ...neg.map((u) => ({ id: `n${u.mobile}`, mobile: u.mobile, kind: 'Negative balance', detail: fmt(u.coins), at: 0 }))];
  return (
    <>
      <div className="a-stats">
        <Stat label="Open alerts" value={alerts.length} tone={alerts.length ? 'neg' : 'pos'} />
        <Stat label={`Wins ≥ ${fmt(S.alertBigWin)}`} value={bigWins.length} />
        <Stat label="Heavy-betting flags" value={heavy.length} />
        <Stat label="Ledger mismatches" value={mismatches.length} tone={mismatches.length ? 'neg' : 'pos'} sub={mismatches.length ? 'check data' : 'all balances reconcile'} />
      </div>
      <div className="a-panel">
        <h3>Alerts</h3>
        <Table csv="alerts.csv" cols={[{ key: 'kind', label: 'Type', render: (r) => <span className="a-badge lost">{r.kind}</span>, csv: (r) => r.kind }, { key: 'mobile', label: 'User' }, { key: 'detail', label: 'Detail' }, { key: 'at', label: 'Time', render: (r) => (r.at ? dt(r.at) : '—') }]} rows={alerts} onRow={(r) => openUser(r.mobile)} empty="No alerts — everything looks normal" />
        <p className="muted">Thresholds are in Settings → Alerts. Reconciliation compares every balance with the sum of its ledger rows.</p>
      </div>
    </>
  );
}

/* ---------------- Gift codes ---------------- */
function GiftCodes({ openUser }) {
  const { db, act, canWrite, now } = useAdmin();
  const [f, setF] = useState({ code: '', amount: 100, maxUses: 100, expires: '', note: '' });
  const [msg, setMsg] = useState('');
  const [open, setOpen] = useState(null);
  const list = db.giftCodes || [];
  function create() {
    const code = (f.code.trim() || Math.random().toString(36).slice(2, 10)).toUpperCase();
    if (!(f.amount > 0)) return setMsg('Amount must be above 0');
    if (list.some((g) => g.code === code) || db.envelopes.some((e) => e.code === code)) return setMsg('Code already exists');
    act(`gift code ${code} (${f.amount} × ${f.maxUses || '∞'})`, (d) => { d.giftCodes = [{ code, amount: +f.amount, maxUses: +f.maxUses || 0, used: [], expiresAt: f.expires ? new Date(f.expires).getTime() : null, active: true, note: f.note, createdAt: Date.now() }, ...d.giftCodes]; });
    setMsg(`Created ${code}`);
    setF({ ...f, code: '', note: '' });
  }
  const status = (g) => (!g.active ? 'disabled' : g.expiresAt && g.expiresAt < now ? 'expired' : g.maxUses && g.used.length >= g.maxUses ? 'used up' : 'active');
  const sel = list.find((g) => g.code === open);
  return (
    <div className="a-grid2">
      {canWrite && (
        <div className="a-panel a-form">
          <h3>Create gift code</h3>
          <p className="muted">Players redeem codes on My → Red Envelope. Each player can use a code once.</p>
          <label className="a-field"><span>Code (blank = random)</span><input className="a-input" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '') })} /></label>
          <label className="a-field"><span>Coins per use</span><input className="a-input" type="number" value={f.amount} onChange={(e) => setF({ ...f, amount: +e.target.value })} /></label>
          <label className="a-field"><span>Max uses (0 = unlimited)</span><input className="a-input" type="number" value={f.maxUses} onChange={(e) => setF({ ...f, maxUses: +e.target.value })} /></label>
          <label className="a-field"><span>Expires</span><input className="a-input" type="datetime-local" value={f.expires} onChange={(e) => setF({ ...f, expires: e.target.value })} /></label>
          <label className="a-field"><span>Internal note</span><input className="a-input" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
          <button className="a-btn primary" onClick={create}>Create code</button>
          {msg && <p className="pos">{msg}</p>}
        </div>
      )}
      <div className="a-panel">
        <h3>Codes</h3>
        <Table csv="gift-codes.csv" cols={[
          { key: 'code', label: 'Code' }, { key: 'amount', label: 'Coins' },
          { key: 'uses', label: 'Used', render: (r) => `${r.used.length}/${r.maxUses || '∞'}`, sort: (r) => r.used.length, csv: (r) => r.used.length },
          { key: 'given', label: 'Given', render: (r) => fmt(r.used.length * r.amount), sort: (r) => r.used.length * r.amount },
          { key: 'expiresAt', label: 'Expires', render: (r) => dt(r.expiresAt) },
          { key: 'status', label: 'Status', render: (r) => <Status s={status(r)} />, csv: (r) => status(r) },
          ...(canWrite ? [{ key: 'x', label: '', csv: () => '', render: (r) => <button className="a-btn sm" onClick={(e) => { e.stopPropagation(); act(`gift code ${r.code} ${r.active ? 'disabled' : 'enabled'}`, (d) => { d.giftCodes = d.giftCodes.map((g) => (g.code === r.code ? { ...g, active: !g.active } : g)); }); }}>{r.active ? 'Disable' : 'Enable'}</button> }] : []),
        ]} rows={list} onRow={(r) => setOpen(r.code)} selected={(r) => r.code === open} empty="No gift codes yet" />
        {sel && (
          <>
            <h3>Redeemed by ({sel.used.length}) {sel.note && <small>· {sel.note}</small>}</h3>
            <div className="a-chips">{sel.used.map((m) => <span key={m}><a onClick={() => openUser(m)}>{m}</a></span>)}{!sel.used.length && <span className="muted">nobody yet</span>}</div>
          </>
        )}
      </div>
    </div>
  );
}

/* ---------------- Messages ---------------- */
function Messages() {
  const { db, act, canWrite } = useAdmin();
  const [f, setF] = useState({ to: 'all', mobiles: '', title: '', body: '' });
  const [msg, setMsg] = useState('');
  const users = Object.keys(db.users);
  function send() {
    if (!f.title.trim() || !f.body.trim()) return setMsg('Title and message are required');
    let to = '*';
    if (f.to === 'list') {
      to = f.mobiles.split(/[\s,]+/).filter((m) => db.users[m]);
      if (!to.length) return setMsg('No valid registered mobiles');
    }
    act(`message → ${to === '*' ? 'all users' : `${to.length} users`}: ${f.title}`, (d) => { d.messages = [{ id: uid(), to, title: f.title.trim(), body: f.body.trim(), at: Date.now(), readBy: [] }, ...d.messages]; });
    setMsg('Sent');
    setF({ ...f, title: '', body: '' });
  }
  const reach = (m) => (m.to === '*' ? users.length : Array.isArray(m.to) ? m.to.length : 1);
  return (
    <div className="a-grid2">
      {canWrite && (
        <div className="a-panel a-form">
          <h3>Send message</h3>
          <p className="muted">Messages go to the player's inbox (My → Messages) with an unread badge.</p>
          <select className="a-input" value={f.to} onChange={(e) => setF({ ...f, to: e.target.value })}><option value="all">All users ({users.length})</option><option value="list">Specific mobiles</option></select>
          {f.to === 'list' && <textarea className="a-input" rows={2} placeholder="Mobiles, comma or space separated" value={f.mobiles} onChange={(e) => setF({ ...f, mobiles: e.target.value })} />}
          <input className="a-input" placeholder="Title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
          <textarea className="a-input" rows={5} placeholder="Message" value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
          <button className="a-btn primary" onClick={send}>Send</button>
          {msg && <p className={msg === 'Sent' ? 'pos' : 'neg'}>{msg}</p>}
        </div>
      )}
      <div className="a-panel">
        <h3>Sent messages</h3>
        <Table csv="messages.csv" cols={[
          { key: 'at', label: 'Time', render: (r) => dt(r.at) }, { key: 'title', label: 'Title' },
          { key: 'to', label: 'To', render: (r) => (r.to === '*' ? 'All users' : Array.isArray(r.to) ? `${r.to.length} users` : r.to), csv: (r) => (Array.isArray(r.to) ? r.to.join(' ') : r.to) },
          { key: 'read', label: 'Read', render: (r) => `${(r.readBy || []).length}/${reach(r)}`, sort: (r) => (r.readBy || []).length },
          ...(canWrite ? [{ key: 'x', label: '', csv: () => '', render: (r) => <ConfirmBtn className="a-btn sm danger" label="Delete" onConfirm={() => act(`message deleted: ${r.title}`, (d) => { d.messages = d.messages.filter((m) => m.id !== r.id); })} /> }] : []),
        ]} rows={db.messages || []} empty="No messages sent" />
      </div>
    </div>
  );
}

/* ---------------- Content (CMS) ---------------- */
const CONTENT_FIELDS = [
  ['welcomeTitle', 'Home — welcome title'], ['welcomeSub', 'Home — welcome subtitle'], ['bannerTitle', 'Home — banner title'], ['bannerSub', 'Home — banner subtitle'],
  ['howToExtra', 'Extra "How to play" text', true], ['privacy', 'Privacy policy', true], ['risk', 'Risk disclosure', true], ['support', 'Support hours (complaint form)'],
];
function Content() {
  const { db, act, canWrite } = useAdmin();
  const [c, setC] = useState(() => ({ ...DEFAULT_CONTENT, ...(db.content || {}) }));
  const [msg, setMsg] = useState('');
  return (
    <div className="a-grid2">
      <div className="a-panel a-form">
        {CONTENT_FIELDS.map(([k, label, long]) => (
          <label key={k} className="a-stack"><span>{label}</span>
            {long ? <textarea className="a-input" rows={4} value={c[k]} onChange={(e) => setC({ ...c, [k]: e.target.value })} /> : <input className="a-input" value={c[k]} onChange={(e) => setC({ ...c, [k]: e.target.value })} />}
          </label>
        ))}
        {canWrite && (
          <div className="a-row">
            <button className="a-btn primary" onClick={() => { act('content saved', (d) => { d.content = c; }); setMsg('Saved — live on the player site'); }}>Save content</button>
            <button className="a-btn" onClick={() => setC({ ...DEFAULT_CONTENT })}>Load defaults</button>
          </div>
        )}
        {msg && <p className="pos">{msg}</p>}
      </div>
      <div className="a-panel">
        <h3>Preview — Home</h3>
        <div className="a-preview">
          <h1>{c.welcomeTitle}</h1><p>{c.welcomeSub}</p>
          <div className="a-preview-banner"><h2>{c.bannerTitle}</h2><p>{c.bannerSub}</p></div>
          {c.howToExtra && <p className="muted" style={{ whiteSpace: 'pre-wrap' }}>{c.howToExtra}</p>}
        </div>
      </div>
    </div>
  );
}

/* ---------------- Admin accounts ---------------- */
function Admins() {
  const { db, act, me } = useAdmin();
  const list = db.admins || DEFAULT_ADMINS;
  const [f, setF] = useState({ username: '', password: '', role: 'support' });
  const [msg, setMsg] = useState('');
  const [pw, setPw] = useState({});
  const supers = list.filter((a) => a.role === 'super' && a.active).length;
  function add() {
    const username = f.username.trim().toLowerCase();
    if (!/^[a-z0-9_.]{3,20}$/.test(username)) return setMsg('Username: 3–20 letters, numbers, _ or .');
    if (f.password.length < 6) return setMsg('Password must be at least 6 characters');
    if (list.some((a) => a.username === username)) return setMsg('Username already exists');
    act(`admin created: ${username} (${f.role})`, (d) => { d.admins = [...d.admins, { id: uid(), username, password: f.password, role: f.role, active: true, createdAt: Date.now() }]; });
    setF({ username: '', password: '', role: 'support' });
    setMsg(`Created ${username}`);
  }
  const update = (a, patch, label) => {
    const next = { ...a, ...patch };
    if (a.role === 'super' && a.active && (next.role !== 'super' || !next.active) && supers <= 1) return setMsg('Keep at least one active Super Admin');
    act(`${label}: ${a.username}`, (d) => { d.admins = d.admins.map((x) => (x.id === a.id ? next : x)); });
  };
  return (
    <div className="a-grid2">
      <div className="a-panel a-form">
        <h3>New admin</h3>
        <input className="a-input" placeholder="Username" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} autoCapitalize="none" />
        <input className="a-input" type="password" placeholder="Password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
        <select className="a-input" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{Object.entries(ROLES).map(([k, r]) => <option key={k} value={k}>{r.label}</option>)}</select>
        <button className="a-btn primary" onClick={add}>Create admin</button>
        {msg && <p className={msg.startsWith('Created') ? 'pos' : 'neg'}>{msg}</p>}
        <h3>Role permissions</h3>
        {Object.entries(ROLES).map(([k, r]) => <p key={k} className="muted"><b>{r.label}</b>: {r.sections.join(', ')}{r.write ? '' : ' (read-only)'}</p>)}
        <p className="muted">Test mode stores passwords in this browser only. The backend will hash them and add 2-step login.</p>
      </div>
      <div className="a-panel">
        <h3>Admin accounts</h3>
        {list.map((a) => (
          <div key={a.id} className="a-ticket">
            <p><b>{a.username}</b> {a.username === me.username && <span className="a-badge online">you</span>} · <Status s={a.active ? 'active' : 'disabled'} /> · created {a.createdAt ? dt(a.createdAt) : 'default'}</p>
            <div className="a-row">
              <select className="a-input" value={a.role} onChange={(e) => update(a, { role: e.target.value }, `role → ${e.target.value}`)}>{Object.entries(ROLES).map(([k, r]) => <option key={k} value={k}>{r.label}</option>)}</select>
              <button className="a-btn" onClick={() => update(a, { active: !a.active }, a.active ? 'admin disabled' : 'admin enabled')}>{a.active ? 'Disable' : 'Enable'}</button>
              <input className="a-input small" type="password" placeholder="New password" value={pw[a.id] || ''} onChange={(e) => setPw({ ...pw, [a.id]: e.target.value })} />
              <button className="a-btn" onClick={() => { if ((pw[a.id] || '').length < 6) return setMsg('Password must be at least 6 characters'); update(a, { password: pw[a.id] }, 'password changed'); setPw({ ...pw, [a.id]: '' }); setMsg(`Password updated for ${a.username}`); }}>Set password</button>
              {a.username !== me.username && <ConfirmBtn className="a-btn sm danger" label="Delete" onConfirm={() => (a.role === 'super' && supers <= 1 ? setMsg('Keep at least one active Super Admin') : act(`admin deleted: ${a.username}`, (d) => { d.admins = d.admins.filter((x) => x.id !== a.id); }))} />}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
