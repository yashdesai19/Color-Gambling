// Dashboard, Ledger, Reports, Alerts, Audit log — all from the admin API (Chat 1).
import { useState } from 'react';
import { api, download } from '../api.js';
import { Filters, PagedTable, Stat, Table, dt, fmt, tone, useLoad } from '../ui.jsx';

const LEDGER_TYPES = ['register_bonus', 'daily_bonus', 'sign_in', 'invite_bonus', 'bet', 'payout', 'refund', 'gift_code', 'envelope_out', 'envelope_in', 'envelope_refund', 'luck_draw', 'admin_adjust'];
const UserLink = ({ id, label, openUser }) => <a onClick={(e) => { e.stopPropagation(); openUser?.(id); }}>{label || id}</a>;

export function Dashboard({ openUser }) {
  const { data: d, error } = useLoad(() => api('GET', '/dashboard'), []);
  if (error) return <p className="neg">{error}</p>;
  if (!d) return <p className="muted">Loading…</p>;
  const max = Math.max(1, ...d.last7Days.map((x) => Math.max(x.stake, x.payout)));
  return (
    <>
      <div className="a-stats">
        <Stat label="Total users" value={d.users} sub={`+${d.newToday} today`} />
        <Stat label="Active players today" value={d.activeToday} />
        <Stat label="Coins in circulation" value={fmt(d.coinsInCirculation)} />
        <Stat label="Coins issued (bonus + admin)" value={fmt(d.coinsIssued)} />
        <Stat label="Bets today" value={d.betsToday} sub={`${d.pending} pending`} />
        <Stat label="Staked today" value={fmt(d.stakedToday)} />
        <Stat label="Paid out today" value={fmt(d.paidToday)} />
        <Stat label="House result today" value={fmt(d.houseToday)} tone={tone(d.houseToday)} sub="settled stake − payout" />
      </div>
      <div className="a-grid2">
        <div className="a-panel">
          <h3>Last 7 days — stake vs payout</h3>
          <div className="a-chart">
            {d.last7Days.map((x) => (
              <div key={x.day} className="a-col" title={`${x.day}\nBets ${x.bets}\nStake ${fmt(x.stake)}\nPaid ${fmt(x.payout)}`}>
                <div className="a-bars"><i style={{ height: `${(x.stake / max) * 100}%` }} className="stake" /><i style={{ height: `${(x.payout / max) * 100}%` }} className="paid" /></div>
                <small>{x.day.slice(5)}</small><small className="muted">{x.bets}</small>
              </div>
            ))}
          </div>
          <p className="a-legend"><i className="stake" /> Stake <i className="paid" /> Payout · number = bets</p>
        </div>
        <div className="a-panel">
          <h3>Rooms today</h3>
          <Table cols={[{ key: 'room', label: 'Room' }, { key: 'bets', label: 'Bets' }, { key: 'stake', label: 'Stake', render: (r) => fmt(r.stake) }, { key: 'payout', label: 'Payout', render: (r) => fmt(r.payout) }, { key: 'house', label: 'House', render: (r) => fmt(r.house), cls: (r) => tone(r.house) }]} rows={d.roomsToday} />
        </div>
      </div>
      <div className="a-grid2">
        <div className="a-panel">
          <h3>Top players (net)</h3>
          <Table cols={[{ key: 'mobile', label: 'Mobile' }, { key: 'bets', label: 'Bets' }, { key: 'staked', label: 'Staked', render: (r) => fmt(r.staked) }, { key: 'net', label: 'Net', render: (r) => fmt(r.net), cls: (r) => tone(r.net) }, { key: 'coins', label: 'Coins', render: (r) => fmt(r.coins) }]} rows={d.topPlayers} onRow={(r) => openUser(r.id)} />
        </div>
        <div className="a-panel">
          <h3>Recent activity</h3>
          <Table cols={[{ key: 'at', label: 'Time', render: (r) => dt(r.at) }, { key: 'mobile', label: 'User' }, { key: 'type', label: 'Type' }, { key: 'delta', label: 'Δ', render: (r) => `${r.delta >= 0 ? '+' : ''}${fmt(r.delta)}`, cls: (r) => tone(r.delta) }]} rows={d.recent.slice(0, 15)} onRow={(r) => openUser(r.userId)} />
        </div>
      </div>
    </>
  );
}

export const ledgerCols = (openUser, hideUser) => [
  { key: 'at', label: 'Time', render: (r) => dt(r.at), sort: 'at' },
  ...(hideUser ? [] : [{ key: 'mobile', label: 'User', render: (r) => <UserLink id={r.userId} label={r.mobile} openUser={openUser} /> }]),
  { key: 'type', label: 'Type' },
  { key: 'delta', label: 'Δ Coins', render: (r) => `${r.delta >= 0 ? '+' : ''}${fmt(r.delta)}`, cls: (r) => tone(r.delta), sort: 'delta' },
  { key: 'balance', label: 'Balance', render: (r) => fmt(r.balance) },
  { key: 'ref', label: 'Ref' },
];

export function Ledger({ openUser }) {
  const [f, setF] = useState({ mobile: '', type: '', day: '' });
  const [sum, setSum] = useState(null);
  const query = { mobile: f.mobile, type: f.type, day: f.day };
  return (
    <div className="a-panel">
      <Filters>
        <input className="a-input" placeholder="Mobile" value={f.mobile} onChange={(e) => setF({ ...f, mobile: e.target.value })} />
        <select className="a-input" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}><option value="">All types</option>{LEDGER_TYPES.map((t) => <option key={t}>{t}</option>)}</select>
        <input className="a-input" type="date" value={f.day} onChange={(e) => setF({ ...f, day: e.target.value })} />
        {sum && <span className="muted">{sum.total} rows · net {fmt(sum.net)}</span>}
        <button className="a-btn sm" onClick={() => download('/ledger/export.csv', query, 'ledger.csv')}>CSV</button>
      </Filters>
      {sum && <div className="a-chips">{Object.entries(sum.byType).map(([t, v]) => <span key={t}>{t}: <b className={tone(v)}>{fmt(v)}</b></span>)}</div>}
      <PagedTable path="/ledger" query={query} cols={ledgerCols(openUser)} onData={setSum} empty="No ledger rows" />
    </div>
  );
}

export function Reports() {
  const [days, setDays] = useState(30);
  const { data: rows } = useLoad(() => api('GET', '/reports/daily', { query: { days } }), [days]);
  const tot = (k) => (rows || []).reduce((s, r) => s + Number(r[k] || 0), 0);
  return (
    <div className="a-panel">
      <Filters><select className="a-input" value={days} onChange={(e) => setDays(+e.target.value)}>{[7, 14, 30, 60, 90].map((n) => <option key={n} value={n}>Last {n} days</option>)}</select></Filters>
      <div className="a-stats mini">
        <Stat label="New users" value={tot('newUsers')} /><Stat label="Bets" value={tot('bets')} /><Stat label="Stake" value={fmt(tot('stake'))} />
        <Stat label="Payout" value={fmt(tot('payout'))} /><Stat label="House" value={fmt(tot('house'))} tone={tone(tot('house'))} />
        <Stat label="Bonuses issued" value={fmt(tot('bonuses'))} /><Stat label="Admin adjustments" value={fmt(tot('admin'))} />
      </div>
      <Table cols={[
        { key: 'day', label: 'Date' }, { key: 'newUsers', label: 'New users' }, { key: 'active', label: 'Active players' }, { key: 'bets', label: 'Bets' },
        { key: 'stake', label: 'Stake', render: (r) => fmt(r.stake) }, { key: 'payout', label: 'Payout', render: (r) => fmt(r.payout) },
        { key: 'house', label: 'House', render: (r) => fmt(r.house), cls: (r) => tone(r.house) },
        { key: 'bonuses', label: 'Bonuses', render: (r) => fmt(r.bonuses) }, { key: 'admin', label: 'Admin adj.', render: (r) => fmt(r.admin) }, { key: 'refunds', label: 'Refunds', render: (r) => fmt(r.refunds) },
      ]} rows={rows} />
    </div>
  );
}

export function Alerts({ openUser }) {
  const { data: a, error } = useLoad(() => api('GET', '/alerts'), []);
  if (error) return <p className="neg">{error}</p>;
  if (!a) return <p className="muted">Loading…</p>;
  const problems = a.mismatches + a.brokenRows + a.negativeBalances;
  return (
    <>
      <div className="a-stats">
        <Stat label="Open alerts" value={a.items.length} tone={a.items.length ? 'neg' : 'pos'} />
        <Stat label="Big wins" value={a.bigWins} /><Stat label="Heavy-betting flags" value={a.heavyBetting} />
        <Stat label="Ledger problems" value={problems} tone={problems ? 'neg' : 'pos'} sub={a.reconciled ? 'all balances reconcile' : 'check data'} />
      </div>
      <div className="a-panel">
        <h3>Alerts</h3>
        <Table cols={[{ key: 'kind', label: 'Type', render: (r) => <span className="a-badge lost">{r.kind}</span> }, { key: 'mobile', label: 'User', render: (r) => r.mobile || r.userId }, { key: 'detail', label: 'Detail' }, { key: 'at', label: 'Time', render: (r) => dt(r.at) }]} rows={a.items} onRow={(r) => openUser(r.userId)} empty="No alerts — everything looks normal" />
        <p className="muted">Wallets {fmt(a.walletTotal)} · ledger {fmt(a.ledgerTotal)}. Thresholds are in Settings → Alerts.</p>
      </div>
    </>
  );
}

export function AuditLog() {
  const [q, setQ] = useState('');
  return (
    <div className="a-panel">
      <Filters><input className="a-input" placeholder="Search actions" value={q} onChange={(e) => setQ(e.target.value)} /></Filters>
      <PagedTable path="/audit" query={{ search: q }} cols={[
        { key: 'at', label: 'Time', render: (r) => dt(r.at), sort: 'at' }, { key: 'admin', label: 'Admin', render: (r) => r.admin || '—' },
        { key: 'action', label: 'Action' }, { key: 'target', label: 'Target' }, { key: 'ip', label: 'IP' },
      ]} empty="No admin actions yet" />
    </div>
  );
}
