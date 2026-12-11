import { useEffect, useState } from 'react';
import { useApp } from '../context/AppState.jsx';
import { ALL_ROOMS, COLORS, colorsOf, mockPrice, roundAt } from '../lib/game.js';

export default function Search() {
  const { now, searchPeriod } = useApp();
  const [q, setQ] = useState('');
  const [rows, setRows] = useState(null); // null = not loaded yet
  const current = roundAt(now).period;
  const valid = /^\d{11}$/.test(q) && q < current;
  useEffect(() => {
    setRows(null);
    if (!valid) return undefined;
    let live = true;
    searchPeriod(q).then((list) => { if (live) setRows(list); });
    return () => { live = false; };
  }, [q, valid]); // eslint-disable-line react-hooks/exhaustive-deps
  const roomName = (id) => ALL_ROOMS.find((r) => r.id === id)?.name || id;
  return (
    <div className="p-page">
      <div className="s-bar">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="#888"><path d="M15.5 14h-.8l-.3-.3A6.5 6.5 0 1 0 9.5 16a6.5 6.5 0 0 0 4.2-1.6l.3.3v.8l5 5 1.5-1.5zm-6 0A4.5 4.5 0 1 1 14 9.5 4.5 4.5 0 0 1 9.5 14z" /></svg>
        <input inputMode="numeric" maxLength={11} placeholder="Search period, e.g. 20261209300" value={q} onChange={(e) => setQ(e.target.value.replace(/\D/g, ''))} />
      </div>
      {!q && <p className="p-empty">Enter a period number to see its result in every room.</p>}
      {q.length === 11 && !valid && <p className="p-empty">No result for this period yet</p>}
      {valid && rows && rows.length === 0 && <p className="p-empty">No result for this period yet</p>}
      {valid && rows && rows.length > 0 && (
        <div className="p-card">
          <table className="w-table">
            <thead><tr><th>Room</th><th>Price</th><th>Number</th><th>Result</th></tr></thead>
            <tbody>
              {rows.map(({ room, n }) => {
                return (
                  <tr key={room}>
                    <td>{roomName(room)}</td><td>{mockPrice(room, q, n)}</td>
                    <td style={{ color: n % 2 ? '#008000' : '#ff0000' }}>{n}</td>
                    <td>{colorsOf(n).map((c) => <span key={c} className="w-dot" style={{ background: COLORS[c].hex }} />)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
