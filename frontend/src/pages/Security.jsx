import { useState } from 'react';
import { PageBar, UField } from '../components/Ui.jsx';

export default function Security() {
  const [f, setF] = useState({ old: '', next: '', confirm: '' });
  const [msg, setMsg] = useState('');
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  function submit() {
    if (f.old.length < 6) return setMsg('Enter your current password');
    if (f.next.length < 6) return setMsg('New password must be at least 6 characters');
    if (f.next !== f.confirm) return setMsg('Passwords do not match');
    setMsg('Password will be updated once the backend is connected.');
  }
  return (
    <div className="p-page">
      <PageBar title="Account Security" />
      <div className="u-form">
        <UField label="Current Password" type="password" value={f.old} onChange={set('old')} />
        <UField label="New Password" type="password" value={f.next} onChange={set('next')} />
        <UField label="Confirm New Password" type="password" value={f.confirm} onChange={set('confirm')} />
        {msg && <p className="muted center">{msg}</p>}
        <button className="ref-submit" onClick={submit}>Continue</button>
      </div>
    </div>
  );
}
