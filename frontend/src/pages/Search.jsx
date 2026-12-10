import { useState } from 'react';
import { useApp } from '../context/AppState.jsx';
import { COLORS, ROOMS, colorsOf, mockPrice, resultFor, roundAt } from '../lib/game.js';

export default function Search() {
  const { now } = useApp();
  const [q, setQ] = useState('');
  const current = roundAt(now).period;
  const valid = /^\d{11}$/.test(q) && q < current;
  return (
    <div className="p-page">
      <div className="s-bar">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="#888"><path d="M15.5 14h-.8l-.3-.3A6.5 6.5 0 1 0 9.5 16a6.5 6.5 0 0 0 4.2-1.6l.3.3v.8l5 5 1.5-1.5zm-6 0A4.5 4.5 0 1 1 14 9.5 4.5 4.5 0 0 1 9.5 14z" /></svg>
        <input inputMode="numeric" maxLength={11} placeholder="Search period, e.g. 20261209300" value={q} onChange={(e) => setQ(e.target.value.replace(/\D/g, ''))} />
      </div>
      {!q && <p className="p-empty">Enter a period number to see its result in every room.</p>}
      {q.length === 11 && !valid && <p className="p-empty">No result for this period yet</p>}
      {valid && (
        <div className="p-card">
          <table className="w-table">
            <thead><tr><th>Room</th><th>Price</th><th>Number</th><th>Result</th></tr></thead>
            <tbody>
              {ROOMS.map((r) => {
                const n = resultFor(r.id, q);
                return (
                  <tr key={r.id}>
                    <td>{r.name}</td><td>{mockPrice(r.id, q, n)}</td>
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
