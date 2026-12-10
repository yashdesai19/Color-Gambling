import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppState.jsx';

export const PhoneIcon = () => <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="#777" strokeWidth="1.6"><rect x="7" y="2.5" width="10" height="19" rx="2" /><path d="M11 18.5h2" /></svg>;
export const KeyIcon = () => <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="#777" strokeWidth="1.6"><circle cx="7.5" cy="12" r="3.5" /><path d="M11 12h10M17 12v3M20 12v2" /></svg>;
export const CodeIcon = () => <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="#777" strokeWidth="1.6"><path d="M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z" /><path d="M9 12l2 2 4-4" /></svg>;

export function TopBar({ title, back = true }) {
  const nav = useNavigate();
  return (
    <header className="red-bar">
      {back && <button onClick={() => nav(-1)} aria-label="Back"><svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="#fff" strokeWidth="2.2"><path d="M20 12H5m6-7l-7 7 7 7" /></svg></button>}
      <span>{title}</span>
    </header>
  );
}
export function Field({ icon, ...props }) {
  return <label className="ref-field">{icon}<input {...props} /></label>;
}

export default function Login() {
  const { login } = useApp();
  const nav = useNavigate();
  const [mobile, setMobile] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    if (busy) return;
    if (!/^\d{10}$/.test(mobile)) return setError('Please enter a valid mobile number');
    if (password.length < 6) return setError('Password must be at least 6 characters');
    setBusy(true);
    const err = await login(mobile, password);
    setBusy(false);
    if (err) return setError(err);
    nav('/win');
  }
  return (
    <div className="ref-page">
      <TopBar title="Login" />
      <form className="ref-form" onSubmit={submit}>
        <Field icon={<PhoneIcon />} inputMode="numeric" maxLength={10} placeholder="Mobile Number" value={mobile} onChange={(e) => setMobile(e.target.value.replace(/\D/g, ''))} />
        <Field icon={<KeyIcon />} type="password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p className="error center">{error}</p>}
        <button className="ref-submit" type="submit" disabled={busy}>Login</button>
        <div className="ref-links">
          <Link className="ref-small" to="/register">Register</Link>
          <Link className="ref-small" to="/forgot">Forgot Password?</Link>
        </div>
        <Link className="admin-link" to="/admin">Admin panel →</Link>
      </form>
    </div>
  );
}
