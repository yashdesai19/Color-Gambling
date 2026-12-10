import { useState } from 'react';
import { FEE, fmt, selectionBg, selectionLabel } from '../lib/game.js';

const CONTRACTS = [10, 100, 1000, 10000];

export default function BetModal({ selection, round, locked, coins, onConfirm, onClose }) {
  const [contract, setContract] = useState(10);
  const [qty, setQty] = useState(1);
  const [agree, setAgree] = useState(true);
  const [rule, setRule] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const total = contract * qty;
  const title = typeof selection === 'number' ? `Select ${selection}` : `Join ${selectionLabel(selection)}`;

  async function confirm() {
    if (busy) return; // one order per tap
    if (locked) return setError('Betting is closed for this period');
    if (!agree) return setError('Please agree to the presale rule');
    if (total > coins) return setError('Insufficient balance');
    setBusy(true);
    const err = await onConfirm(total);
    setBusy(false);
    if (err) setError(err);
  }

  return (
    <div className="d-backdrop sheet-mode" onClick={onClose}>
      <div className="bm" onClick={(e) => e.stopPropagation()}>
        <div className="bm-head" style={{ background: selectionBg(selection) }}>{title}</div>
        <div className="bm-body">
          <p className="bm-label">Contract Money</p>
          <div className="bm-chips">
            {CONTRACTS.map((c) => (
              <button key={c} className={c === contract ? 'on' : ''} style={c === contract ? { background: selectionBg(selection) } : undefined} onClick={() => setContract(c)}>{fmt(c)}</button>
            ))}
          </div>
          <p className="bm-label">Number</p>
          <div className="bm-qty">
            <button onClick={() => setQty((q) => Math.max(1, q - 1))}>-</button>
            <span>{qty}</span>
            <button onClick={() => setQty((q) => q + 1)}>+</button>
            <div className="bm-mult">{[1, 5, 10, 20].map((m) => <button key={m} className={qty === m ? 'on' : ''} onClick={() => setQty(m)}>x{m}</button>)}</div>
          </div>
          <p className="bm-total">Total contract money is <b>{fmt(total)}</b></p>
          <p className="bm-sub">Period {round.period} · {Math.round(FEE * 1000) / 10}% service fee · balance {fmt(coins)}</p>
          <label className="bm-agree">
            <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
            I agree <a onClick={() => setRule(!rule)}>PRESALE RULE</a>
          </label>
          {rule && <p className="bm-rule">A service fee is deducted from each order. Orders cannot be cancelled once confirmed. Results are settled automatically when the period ends. Coins are virtual.</p>}
          {error && <p className="error">{error}</p>}
        </div>
        <div className="d-actions">
          <button onClick={onClose}>CANCEL</button>
          <button onClick={confirm} disabled={locked || busy}>CONFIRM</button>
        </div>
      </div>
    </div>
  );
}
