import { useState } from 'react';
import { useApp } from '../context/AppState.jsx';
import { PageBar, Dialog, Empty } from '../components/Ui.jsx';
import { SETTINGS } from '../lib/game.js';

export default function LuckDraw() {
  const { draws, drawChances, spin } = useApp();
  const [digits, setDigits] = useState('00000');
  const [rolling, setRolling] = useState(false);
  const [view, setView] = useState(null);
  const [won, setWon] = useState(null);
  const [note, setNote] = useState('');
  const total = draws.reduce((s, d) => s + d.prize, 0);
  function start() {
    if (rolling || drawChances <= 0) return;
    setRolling(true);
    const result = Promise.resolve(spin()); // the server picks the prize; the reel spins at least 1.8s
    const t = setInterval(() => setDigits(String(Math.floor(Math.random() * 100000)).padStart(5, '0')), 60);
    setTimeout(async () => {
      const res = await result;
      clearInterval(t);
      setRolling(false);
      if (res.error) {
        setDigits('00000');
        return setNote(res.error);
      }
      setDigits(String(Math.round(res.prize * 100)).padStart(5, '0'));
      setWon(res.prize);
    }, 1800);
  }
  return (
    <div className="p-page">
      <PageBar title="Luck Draw" />
      <div className="ld-hero">
        <div className="ld-panel">
          <div className="ld-total">Winning {total.toFixed(2)}</div>
          <div className={`ld-digits ${rolling ? 'rolling' : ''}`}>
            {digits.slice(0, 3).split('').map((d, i) => <i key={i}>{d}</i>)}<b>.</b>{digits.slice(3).split('').map((d, i) => <i key={i + 3}>{d}</i>)}
          </div>
          <button className="ld-start" disabled={rolling || drawChances <= 0} onClick={start}>{rolling ? 'Drawing…' : `Start(${drawChances})`}</button>
          <div className="ld-links">
            <button onClick={() => setView('record')}>Lottery Record</button>
            <button onClick={() => setView('rule')}>Rule Description</button>
          </div>
        </div>
      </div>
      {won !== null && <Dialog title="Congratulations" onClose={() => setWon(null)} actions={[{ label: 'OK', onClick: () => setWon(null) }]}><p>You won <b>{won}</b> coins!</p></Dialog>}
      {note && <Dialog title="Notice" onClose={() => setNote('')} actions={[{ label: 'OK', onClick: () => setNote('') }]}><p>{note}</p></Dialog>}
      {view === 'record' && (
        <Dialog title="Lottery Record" onClose={() => setView(null)} actions={[{ label: 'CLOSE', onClick: () => setView(null) }]}>
          {draws.length === 0 ? <Empty /> : <table className="w-table"><tbody>{draws.slice(0, 30).map((d) => <tr key={d.at}><td>{new Date(d.at).toLocaleString('en-IN')}</td><td>+{d.prize}</td></tr>)}</tbody></table>}
        </Dialog>
      )}
      {view === 'rule' && (
        <Dialog title="Rule Description" onClose={() => setView(null)} actions={[{ label: 'CLOSE', onClick: () => setView(null) }]}>
          <p>• {SETTINGS.freeDraws} free draw(s) every day.</p>
          <p>• +1 draw for every {SETTINGS.drawPerBets} orders placed today.</p>
          <p>• Prizes range from 5 to 500 coins. Coins are virtual and cannot be withdrawn.</p>
        </Dialog>
      )}
    </div>
  );
}
