import { useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useApp } from '../context/AppState.jsx';
import { ROOMS, colorsOf, mockPrice, resultFor, roundAt, ROUND_SEC } from '../lib/game.js';

const TC = { teal: '#1e7d3d', amber: '#e8333a', indigo: '#e040fb' };
const ROWS = 6;

function Ball({ n, label }) {
  const c = colorsOf(n);
  const bg = c.length === 1 ? TC[c[0]] : `linear-gradient(90deg, ${TC[c[0]]} 50%, ${TC[c[1]]} 50%)`;
  return <span className="t-ball" style={{ background: bg }}>{label ?? n}</span>;
}
function bigRoad(list) {
  const cols = [];
  let last = null;
  list.forEach((r) => {
    const main = r.n % 2 ? 'teal' : 'amber';
    if (main !== last || cols[cols.length - 1].length >= ROWS) cols.push([]);
    cols[cols.length - 1].push(r);
    last = main;
  });
  return cols;
}

export default function Trend() {
  const { now, db } = useApp();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const room = ROOMS.some((r) => r.id === params.get('room')) ? params.get('room') : ROOMS[0].id;
  const roomName = ROOMS.find((r) => r.id === room).name;
  const [showPeriod, setShowPeriod] = useState(false);
  const [rd, setRd] = useState(3);
  const cur = roundAt(now);
  const left = Math.max(0, Math.ceil((cur.endsAt - now) / 1000));
  const mm = String(Math.floor(left / 60)).padStart(2, '0');
  const ss = String(left % 60).padStart(2, '0');

  const today = useMemo(() => {
    const idx = parseInt(cur.period.slice(8), 10);
    const out = [];
    for (let k = idx - 1; k >= 1; k--) {
      const r = roundAt(cur.startsAt - k * ROUND_SEC * 1000 + 1);
      out.push({ ...r, n: resultFor(room, r.period) });
    }
    return out;
  }, [room, cur.period, db.overrides]);

  const prev = today[today.length - 1];
  const cnt = { amber: 0, teal: 0, indigo: 0 };
  const nums = Array(10).fill(0);
  today.forEach(({ n }) => { nums[n]++; cnt[n % 2 ? 'teal' : 'amber']++; if (n === 0 || n === 5) cnt.indigo++; });
  const total = Math.max(today.length, 1);
  const road = bigRoad(today);
  const roadCols = Math.max(road.length, 12);
  const beadCols = Math.max(Math.ceil(today.length / rd), 12);
  const lbl = (r) => (showPeriod ? r.period.slice(-3) : r.n);

  return (
    <div className="t-page">
      <header className="t-head"><button onClick={() => nav(-1)}>‹</button>{roomName} Record</header>
      <div className="t-row">
        <div><p className="t-lab">Period</p><p className="t-big">{cur.period}</p></div>
        <div className="r"><p className="t-lab">Count Down</p><p className="t-count"><i>{mm[0]}</i><i>{mm[1]}</i>:<i>{ss[0]}</i><i>{ss[1]}</i></p></div>
      </div>
      {prev && (
        <div className="t-row three">
          <div><p className="t-lab">PrePeriod</p><p className="t-big">{prev.period}</p></div>
          <div className="c"><p className="t-lab">Result</p><Ball n={prev.n} /></div>
          <div className="r"><p className="t-lab">OpenPrice</p><p className="t-big" style={{ color: TC.indigo }}>{mockPrice(room, prev.period, prev.n)}</p></div>
        </div>
      )}
      <div className="t-counts">
        <span style={{ color: TC.amber }}>Red:{cnt.amber}</span>
        <span style={{ color: TC.teal }}>Green:{cnt.teal}</span>
        <span style={{ color: TC.indigo }}>Violet:{cnt.indigo}</span>
      </div>
      <div className="t-toggle">
        <button className={showPeriod ? 'on' : ''} onClick={() => setShowPeriod(true)}>ShowPeriod</button>
        <button className={!showPeriod ? 'on' : ''} onClick={() => setShowPeriod(false)}>ShowOpenNum</button>
      </div>
      <div className="t-box">
        <table className="t-grid"><tbody>
          {Array.from({ length: ROWS }, (_, row) => (
            <tr key={row}><th>{row + 1}</th>{Array.from({ length: roadCols }, (_, c) => { const r = road[c]?.[row]; return <td key={c}>{r && <Ball n={r.n} label={lbl(r)} />}</td>; })}</tr>
          ))}
        </tbody></table>
      </div>
      <div className="t-tabs">{[3, 4, 5, 6, 7, 8].map((k) => <button key={k} className={rd === k ? 'on' : ''} onClick={() => setRd(k)}>Rd.{k}</button>)}</div>
      <div className="t-box">
        <table className="t-grid"><tbody>
          {Array.from({ length: rd }, (_, row) => (
            <tr key={row}><th>{row + 1}</th>{Array.from({ length: beadCols }, (_, c) => { const r = today[c * rd + row]; return <td key={c}>{r && <Ball n={r.n} label={lbl(r)} />}</td>; })}</tr>
          ))}
        </tbody></table>
      </div>
      <div className="t-bars">
        {[['Red', cnt.amber, TC.amber], ['Green', cnt.teal, TC.teal], ['Violet', cnt.indigo, TC.indigo]].map(([k, v, c]) => (
          <div key={k} className="t-bar"><div style={{ width: `${Math.max(10, (v / total) * 100)}%`, background: c }}>{k}:{v}</div></div>
        ))}
        {nums.map((v, n) => <div key={n} className="t-bar"><div style={{ width: `${Math.max(10, (v / total) * 100)}%`, background: '#1976d2' }}>{n}:{v}</div></div>)}
      </div>
    </div>
  );
}
