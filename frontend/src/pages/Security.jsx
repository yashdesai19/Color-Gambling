import { useState } from 'react';
import { PageBar, UField } from '../components/Ui.jsx';
import { useApp } from '../context/AppState.jsx';

export default function Security() {
  const { changePassword } = useApp();
  const [f, setF] = useState({ old: '', next: '', confirm: '' });
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  async function submit() {
    if (busy) return;
    if (f.old.length < 6) return setMsg('Enter your current password');
    if (f.next.length < 6) return setMsg('New password must be at least 6 characters');
    if (f.next !== f.confirm) return setMsg('Passwords do not match');
    setBusy(true);
    const err = await changePassword(f.old, f.next);
    setBusy(false);
    setMsg(err || 'Password updated');
    if (!err) setF({ old: '', next: '', confirm: '' });
  }
  return (
    <div className="p-page">
      <PageBar title="Account Security" />
      <div className="u-form">
        <UField label="Current Password" type="password" value={f.old} onChange={set('old')} />
        <UField label="New Password" type="password" value={f.next} onChange={set('next')} />
        <UField label="Confirm New Password" type="password" value={f.confirm} onChange={set('confirm')} />
        {msg && <p className="muted center">{msg}</p>}
        <button className="ref-submit" onClick={submit} disabled={busy}>Continue</button>
      </div>
    </div>
  );
}
