import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppState.jsx';
import { PageBar, Empty, usePaged, PlusIcon, UField } from '../components/Ui.jsx';
import { fmt, SETTINGS } from '../lib/game.js';

export default function RedEnvelope() {
  const app = useApp();
  const nav = useNavigate();
  const [code, setCode] = useState('');
  const [msg, setMsg] = useState('');
  const mine = app.envelopes().filter((e) => e.owner === app.user.mobile);
  const { rows, footer } = usePaged(mine);
  function receive() {
    const err = app.redeemEnvelope(code);
    setMsg(err || 'Received successfully!');
    if (!err) setCode('');
  }
  return (
    <div className="p-page">
      <PageBar title="RedEnvelope" right={PlusIcon} onRight={() => nav('/addredenvelope')} />
      <div className="p-card pad">
        <div className="inline-form">
          <input placeholder="Red envelope or gift code" value={code} onChange={(e) => setCode(e.target.value)} />
          <button className="w-btn blue" onClick={receive}>Receive</button>
        </div>
        {msg && <p className="muted" style={{ marginTop: 8 }}>{msg}</p>}
      </div>
      <div className="p-card">
        <table className="w-table">
          <thead><tr><th>Code</th><th>Amount</th><th>Status</th></tr></thead>
          <tbody>{rows.map((e) => <tr key={e.code}><td>{e.code}</td><td>{fmt(e.amount)}</td><td>{e.revoked ? 'Revoked' : e.claimedBy ? `Received by ${e.claimedBy.slice(-4)}` : 'Waiting'}</td></tr>)}</tbody>
        </table>
        {rows.length === 0 && <Empty />}
        {footer}
      </div>
    </div>
  );
}

export function AddRedEnvelope() {
  const app = useApp();
  const [amount, setAmount] = useState('');
  const [pw, setPw] = useState('');
  const [res, setRes] = useState(null);
  function launch() {
    if (pw.length < 6) return setRes({ error: 'Enter your login password' });
    setRes(app.createEnvelope(Number(amount)));
  }
  return (
    <div className="p-page">
      <PageBar title="Add Red Envelope" />
      <div className="u-form">
        <UField label={`Fixed Money (min ${SETTINGS.envelopeMin} coins)`} inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ''))} />
        <UField label="Enter Your Login Password" type="password" value={pw} onChange={(e) => setPw(e.target.value)} />
        <button className="ref-submit" onClick={launch}>Launch</button>
        {res?.error && <p className="error center">{res.error}</p>}
        {res?.code && <p className="center">Envelope created. Share this code: <b className="code">{res.code}</b></p>}
      </div>
    </div>
  );
}
