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
  const [busy, setBusy] = useState(false);
  async function receive() {
    if (busy || !code.trim()) return;
    setBusy(true);
    const err = await app.redeemEnvelope(code);
    setBusy(false);
    setMsg(err || 'Received successfully!');
    if (!err) setCode('');
  }
  return (
    <div className="p-page">
      <PageBar title="RedEnvelope" right={PlusIcon} onRight={() => nav('/addredenvelope')} />
      <div className="p-card pad">
        <div className="inline-form">
          <input placeholder="Red envelope or gift code" value={code} onChange={(e) => setCode(e.target.value)} />
          <button className="w-btn blue" onClick={receive} disabled={busy}>Receive</button>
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
  const [busy, setBusy] = useState(false);
  async function launch() {
    if (busy) return;
    if (!amount && res?.code) return; // just created one: keep its code on screen
    if (!amount) return setRes({ error: 'Enter an amount' });
    if (pw.length < 6) return setRes({ error: 'Enter your login password' });
    setBusy(true);
    const res = await app.createEnvelope(Number(amount), pw);
    setRes(res);
    if (res?.code) { setAmount(''); setPw(''); } // a second tap cannot create a second envelope
    setBusy(false);
  }
  return (
    <div className="p-page">
      <PageBar title="Add Red Envelope" />
      <div className="u-form">
        <UField label={`Fixed Money (min ${SETTINGS.envelopeMin} coins)`} inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ''))} />
        <UField label="Enter Your Login Password" type="password" value={pw} onChange={(e) => setPw(e.target.value)} />
        <button className="ref-submit" onClick={launch} disabled={busy}>Launch</button>
        {res?.error && <p className="error center">{res.error}</p>}
        {res?.code && <p className="center">Envelope created. Share this code: <b className="code">{res.code}</b></p>}
      </div>
    </div>
  );
}
