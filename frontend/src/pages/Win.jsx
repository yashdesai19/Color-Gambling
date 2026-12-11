import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useApp } from '../context/AppState.jsx';
import BetModal from '../components/BetModal.jsx';
import { COLORS, LOCK_SEC, ROOMS, colorsOf, fmt, mockPrice, resultFor, recentRounds, roundAt, selectionLabel } from '../lib/game.js';

const PAGE = 10;
const HISTORY = 480;
const Trophy = ({ size = 22 }) => <svg viewBox="0 0 24 24" width={size} height={size} fill="#7d7d7d"><path d="M7 3h10v2h3v3a4 4 0 0 1-4 4 5 5 0 0 1-3 2.8V18h3v3H8v-3h3v-3.2A5 5 0 0 1 8 12a4 4 0 0 1-4-4V5h3zm-1 4v1a2 2 0 0 0 1 1.7V7zm12 0v2.7A2 2 0 0 0 19 8V7z" /></svg>;

export default function Win() {
  const { coins, now, bets, placeBet, claimBonus, settings, db, watchRoom } = useApp();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const room = ROOMS.some((r) => r.id === params.get('room')) ? params.get('room') : ROOMS[0].id;
  const roomName = ROOMS.find((r) => r.id === room).name;
  const [selection, setSelection] = useState(null);
  const [toast, setToast] = useState('');
  const [page, setPage] = useState(0);
  useEffect(() => { watchRoom?.(room); }, [room, watchRoom]); // API mode: the live socket follows the room on screen

  const round = roundAt(now);
  const left = Math.max(0, Math.ceil((round.endsAt - now) / 1000));
  const locked = left <= LOCK_SEC || settings.maintenance;
  const mm = String(Math.floor(left / 60)).padStart(2, '0');
  const ss = String(left % 60).padStart(2, '0');

  const history = useMemo(() => recentRounds(round.startsAt + 1, HISTORY).map((r) => ({ ...r, n: resultFor(room, r.period) })), [room, round.period, db.overrides]);
  const pages = Math.ceil(history.length / PAGE);
  const rows = history.slice(page * PAGE, page * PAGE + PAGE);
  const unsettled = bets.filter((b) => b.room === room && b.status === 'pending');

  const flash = (msg) => { setToast(msg); setTimeout(() => setToast(''), 2000); };
  const open = (sel) => { if (!locked) setSelection(sel); };
  async function confirm(amount) {
    const err = await placeBet({ room, round, selection, amount });
    if (!err) { setSelection(null); flash(`Success: ${fmt(amount)} on ${selectionLabel(selection)}`); }
    return err;
  }
  async function bonus() {
    flash((await claimBonus()) || 'Daily bonus added');
  }
  const numStyle = (n) => {
    if (locked) return undefined;
    const c = colorsOf(n).map((k) => COLORS[k].hex);
    return c.length === 1 ? { background: c[0] } : { background: `linear-gradient(170deg, ${c[1]} 50%, ${c[0]} 50%)` };
  };

  return (
    <div className="w-page">
      <div className="w-top">
        <div className="w-info">
          <p className="w-balance">Available balance: {fmt(coins)}</p>
          <div>
            <button className="w-btn blue" onClick={bonus}>Daily Bonus</button>
            <button className="w-btn grey" onClick={() => nav(`/trend?room=${room}`)}>Trend</button>
          </div>
          <button className="w-refresh" onClick={() => flash('Refreshed')} aria-label="Refresh">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="#fff" strokeWidth="1.5" strokeLinecap="round"><path d="M20 11a8 8 0 0 0-14.7-4.3M4 4v4h4M4 13a8 8 0 0 0 14.7 4.3M20 20v-4h-4" /></svg>
          </button>
        </div>
      </div>
      {settings.maintenance && <div className="w-maint">The game is under maintenance. New orders are paused.</div>}
      <ul className="w-tabs">
        {ROOMS.map((r) => <li key={r.id} className={r.id === room ? 'active' : ''} onClick={() => { setPage(0); setParams({ room: r.id }); }}>{r.name}</li>)}
      </ul>
      <div className="w-center">
        <ul className="w-head">
          <li>
            <div className="w-label"><Trophy /> <span>Period</span></div>
            <ol className="w-period">{round.period}</ol>
          </li>
          <li className="right">
            <div className="w-label"><span>Count Down</span></div>
            <div className="w-count"><span className="d">{mm[0]}</span><span className="d">{mm[1]}</span><span className="c">:</span><span className="d">{ss[0]}</span><span className="d">{ss[1]}</span></div>
          </li>
        </ul>
        <div className="w-join">
          {['teal', 'indigo', 'amber'].map((c) => (
            <button key={c} className={`w-join-btn ${locked ? 'off' : ''}`} style={locked ? undefined : { background: COLORS[c].hex }} onClick={() => open(c)}>Join {COLORS[c].label}</button>
          ))}
        </div>
        <ul className="w-nums">
          {Array.from({ length: 10 }, (_, n) => <ol key={n} className={locked ? 'off' : ''} style={numStyle(n)} onClick={() => open(n)}>{n}</ol>)}
        </ul>
      </div>
      <div className="w-content">
        <div className="w-card">
          <div className="w-title"><Trophy size={26} /><p>{roomName} Record</p></div>
          <table className="w-table">
            <thead><tr><th>Period</th><th>Price</th><th>Number</th><th>Result</th></tr></thead>
            <tbody>
              {rows.map((h) => (
                <tr key={h.period}>
                  <td>{h.period}</td>
                  <td>{mockPrice(room, h.period, h.n)}</td>
                  <td style={{ color: h.n % 2 ? '#008000' : '#ff0000' }}>{h.n}</td>
                  <td>{colorsOf(h.n).map((c) => <span key={c} className="w-dot" style={{ background: COLORS[c].hex }} />)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="w-pager">
            <span>{page * PAGE + 1}-{Math.min(history.length, page * PAGE + PAGE)} of {history.length}</span>
            <button disabled={page === 0} onClick={() => setPage(page - 1)}>‹</button>
            <button disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>›</button>
          </div>
        </div>
        <div className="w-card">
          <div className="w-title"><Trophy size={26} /><p>My Record</p></div>
          {unsettled.length === 0 ? (
            <p className="w-empty">There is no unsettled order at present. If you want to query the settled order, please go to the order record to query</p>
          ) : (
            <table className="w-table">
              <thead><tr><th>Period</th><th>Select</th><th>Amount</th><th>Status</th></tr></thead>
              <tbody>{unsettled.map((b) => <tr key={b.id}><td>{b.period}</td><td>{selectionLabel(b.selection)}</td><td>{fmt(b.amount)}</td><td>Pending</td></tr>)}</tbody>
            </table>
          )}
          <div className="w-orders"><button className="w-btn blue" onClick={() => nav('/orders')}>My Orders</button></div>
        </div>
      </div>
      {selection !== null && <BetModal selection={selection} round={round} locked={locked} coins={coins} onConfirm={confirm} onClose={() => setSelection(null)} />}
      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}
