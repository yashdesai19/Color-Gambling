import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useApp } from '../context/AppState.jsx';
import { CodeIcon, Field, KeyIcon, PhoneIcon, TopBar } from './Login.jsx';

export default function Register({ mode = 'register' }) {
  const { register, resetPassword, sendOtp: requestOtp, mode: dataMode } = useApp();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const forgot = mode === 'forgot';
  const [f, setF] = useState({ mobile: '', code: '', password: '', invite: params.get('r_code') || '' });
  const [error, setError] = useState('');
  const [sent, setSent] = useState(0);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: k === 'mobile' || k === 'code' ? e.target.value.replace(/\D/g, '') : e.target.value });
  useEffect(() => {
    if (sent <= 0) return undefined;
    const t = setTimeout(() => setSent(sent - 1), 1000);
    return () => clearTimeout(t);
  }, [sent]);

  async function sendOtp() {
    if (!/^\d{10}$/.test(f.mobile)) return setError('Please enter a valid mobile number');
    setSent(60);
    const err = await requestOtp(f.mobile, forgot ? 'forgot' : 'register');
    if (err) { setSent(0); return setError(err); }
    setError(dataMode === 'mock' || import.meta.env.DEV ? 'Test mode: any 4–6 digit code works' : 'Verification code sent');
  }
  async function submit(e) {
    e.preventDefault();
    if (busy) return;
    if (!/^\d{10}$/.test(f.mobile)) return setError('Please enter a valid mobile number');
    if (!/^\d{4,6}$/.test(f.code)) return setError('Please enter the verification code');
    if (f.password.length < 6) return setError('Password must be at least 6 characters');
    setBusy(true);
    const err = forgot ? await resetPassword(f.mobile, f.code, f.password) : await register(f.mobile, f.invite, f.password, f.code);
    setBusy(false);
    if (err) return setError(err);
    nav('/win');
  }
  return (
    <div className="ref-page">
      <TopBar title={forgot ? 'Reset Password' : 'Register'} />
      <form className="ref-form" onSubmit={submit}>
        <Field icon={<PhoneIcon />} inputMode="numeric" maxLength={10} placeholder="Mobile Number" value={f.mobile} onChange={set('mobile')} />
        <div className="ref-field with-btn">
          <CodeIcon />
          <input inputMode="numeric" maxLength={6} placeholder="Verification Code" value={f.code} onChange={set('code')} />
          <button type="button" className="otp-btn" disabled={sent > 0} onClick={sendOtp}>{sent ? `${sent}s` : 'OTP'}</button>
        </div>
        <Field icon={<KeyIcon />} type="password" placeholder={forgot ? 'New Password' : 'Password'} value={f.password} onChange={set('password')} />
        {!forgot && <Field icon={<CodeIcon />} placeholder="Recommendation Code" value={f.invite} onChange={set('invite')} />}
        {!forgot && <label className="ref-agree"><input type="checkbox" defaultChecked /> I agree <a onClick={() => nav('/about')}>PRIVACY POLICY</a></label>}
        {error && <p className="error center">{error}</p>}
        <button className="ref-submit" type="submit" disabled={busy}>{forgot ? 'Continue' : 'Register'}</button>
        {!forgot && <div className="ref-links"><button type="button" className="ref-small" onClick={() => nav('/login')}>Login</button></div>}
      </form>
    </div>
  );
}
