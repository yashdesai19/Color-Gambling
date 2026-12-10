import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useApp } from '../context/AppState.jsx';
import { CodeIcon, Field, KeyIcon, PhoneIcon, TopBar } from './Login.jsx';

export default function Register({ mode = 'register' }) {
  const { register, login } = useApp();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const forgot = mode === 'forgot';
  const [f, setF] = useState({ mobile: '', code: '', password: '', invite: params.get('r_code') || '' });
  const [error, setError] = useState('');
  const [sent, setSent] = useState(0);
  const set = (k) => (e) => setF({ ...f, [k]: k === 'mobile' || k === 'code' ? e.target.value.replace(/\D/g, '') : e.target.value });

  function sendOtp() {
    if (!/^\d{10}$/.test(f.mobile)) return setError('Please enter a valid mobile number');
    setError('Test mode: any 4–6 digit code works');
    setSent(60);
    const t = setInterval(() => setSent((s) => (s <= 1 ? (clearInterval(t), 0) : s - 1)), 1000);
  }
  function submit(e) {
    e.preventDefault();
    if (!/^\d{10}$/.test(f.mobile)) return setError('Please enter a valid mobile number');
    if (!/^\d{4,6}$/.test(f.code)) return setError('Please enter the verification code');
    if (f.password.length < 6) return setError('Password must be at least 6 characters');
    const err = forgot ? login(f.mobile) : register(f.mobile, f.invite);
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
        <button className="ref-submit" type="submit">{forgot ? 'Continue' : 'Register'}</button>
        {!forgot && <div className="ref-links"><button type="button" className="ref-small" onClick={() => nav('/login')}>Login</button></div>}
      </form>
    </div>
  );
}
