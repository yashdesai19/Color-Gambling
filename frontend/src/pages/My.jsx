import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppState.jsx';
import { Dialog } from '../components/Ui.jsx';
import { fmt, SETTINGS, vipOf } from '../lib/game.js';

const I = {
  signin: 'M19 4h-1V2h-2v2H8V2H6v2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2zm0 16H5V9h14zm-9.5-2.5L6 14l1.4-1.4 2.1 2.1 5.1-5.1L16 11z',
  orders: 'M19 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2zm0 16H5V5h14zM7 7h10v2H7zm0 4h10v2H7zm0 4h7v2H7z',
  promo: 'M20 6h-2.2A3 3 0 0 0 12 3.8 3 3 0 0 0 6.2 6H4a2 2 0 0 0-2 2v3h20V8a2 2 0 0 0-2-2zM9 4a1 1 0 1 1 0 2 1 1 0 0 1 0-2zm6 0a1 1 0 1 1 0 2 1 1 0 0 1 0-2zM3 13v7a1 1 0 0 0 1 1h7v-8zm10 8h7a1 1 0 0 0 1-1v-7h-8z',
  bag: 'M12 8c-3.9 0-7 1.3-7 3v8c0 1.1.9 2 2 2h10a2 2 0 0 0 2-2v-8c0-1.7-3.1-3-7-3zm0 9a2 2 0 1 1 0-4 2 2 0 0 1 0 4zM9 2h6l-1.5 4h-3z',
  security: 'M12 1 3 5v6c0 5.6 3.8 10.7 9 12 5.2-1.3 9-6.4 9-12V5zm0 6a3 3 0 0 1 3 3h-1.5a1.5 1.5 0 0 0-3 0v1H15v6H9v-6h.5v-1A2.5 2.5 0 0 1 12 7z',
  download: 'M5 20h14v-2H5zm14-11h-4V3H9v6H5l7 7z',
  complaint: 'M20 2H4a2 2 0 0 0-2 2v18l4-4h14a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2zm-7 12h-2v-2h2zm0-4h-2V6h2z',
  about: 'M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2zm1 15h-2v-6h2zm0-8h-2V7h2z',
};
const Icon = ({ k, c = '#555' }) => <svg viewBox="0 0 24 24" width="24" height="24" fill={c}><path d={I[k]} /></svg>;
const Right = () => <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="#9e9e9e" strokeWidth="2.2"><path d="M9 6l6 6-6 6" /></svg>;

export default function My() {
  const app = useApp();
  const { user, coins, sign, signedToday, draws, nickname, notices, unread, bets } = app;
  const vip = vipOf(bets.reduce((s, b) => s + (b.status === 'void' ? 0 : b.amount), 0));
  const nav = useNavigate();
  const [dlg, setDlg] = useState(null);
  const [nick, setNick] = useState(nickname);
  const [msg, setMsg] = useState('');
  const invites = app.myInvites().length;
  const drawTotal = draws.reduce((s, d) => s + d.prize, 0);
  const flash = (m) => { setMsg(m); setTimeout(() => setMsg(''), 2500); };
  async function bonus() {
    flash((await app.claimBonus()) || 'Daily bonus added');
  }
  const rows = [
    { k: 'signin', label: 'Sign In', go: () => setDlg('sign') },
    { k: 'orders', label: 'Orders', go: () => nav('/orders') },
    { k: 'complaint', label: 'Messages', badge: unread, go: () => nav('/inbox') },
    { k: 'promo', label: 'Promotion', go: () => nav('/promotion') },
    { k: 'bag', c: '#26a69a', label: 'Red Envelope', go: () => nav('/redenvelope') },
    { k: 'bag', c: '#26a69a', label: 'Luck Draw', go: () => nav('/luckdraw') },
    { k: 'security', label: 'Account Security', go: () => nav('/security') },
    { k: 'download', label: 'App Download', go: () => setDlg('app') },
    { k: 'complaint', label: 'Complaints & Suggestions', go: () => nav('/complaints') },
    { k: 'about', label: 'About', go: () => nav('/about') },
  ];
  return (
    <div className="m-page">
      <div className="m-info">
        <div className="m-user">
          <button className="m-photo" onClick={() => setDlg('nick')}>{(nickname || user.mobile).slice(-1).toUpperCase()}</button>
          <ul><li>User：{nickname || `91${user.mobile}`}</li><li>ID：{user.mobile.slice(-5)} <span className="vip">VIP {vip}</span></li></ul>
          <button className="m-bell" onClick={() => setDlg('notice')}>
            {notices.length > 0 && <em className="m-dot" />}
            <svg viewBox="0 0 24 24" width="20" height="20" fill="#555"><path d="M12 22a2 2 0 0 0 2-2h-4a2 2 0 0 0 2 2zm6-6v-5a6 6 0 0 0-5-5.9V4a1 1 0 0 0-2 0v1.1A6 6 0 0 0 6 11v5l-2 2v1h16v-1z" /></svg>
          </button>
        </div>
        <div className="m-stats">
          <div><span>{fmt(coins)}</span><p>Balance</p><button onClick={bonus}>Bonus</button></div>
          <div><span>{invites * SETTINGS.inviteBonus}</span><p>Commission</p><button onClick={() => nav('/promotion')}>See</button></div>
          <div><span>{drawTotal}</span><p>Lucky</p><button onClick={() => nav('/luckdraw')}>See</button></div>
        </div>
      </div>
      <div className="m-nav">
        {rows.map((r) => <div key={r.label} className="m-row" onClick={r.go}><Icon k={r.k} c={r.c} /><span>{r.label}</span>{r.badge > 0 && <em className="badge">{r.badge}</em>}<Right /></div>)}
      </div>
      <div className="m-out"><button onClick={() => setDlg('logout')}>Logout</button></div>
      <button className="m-slot" onClick={() => nav('/luckdraw')} aria-label="Luck Draw">
        <svg viewBox="0 0 64 64" width="64" height="64"><rect x="8" y="10" width="48" height="44" rx="6" fill="#ff9800" /><rect x="8" y="4" width="48" height="12" rx="6" fill="#f44336" /><rect x="14" y="20" width="36" height="16" rx="3" fill="#fff" /><text x="32" y="33" textAnchor="middle" fontSize="12" fontWeight="700" fill="#333">7 7 7</text><rect x="20" y="41" width="24" height="7" rx="3.5" fill="#e53935" /><text x="32" y="47" textAnchor="middle" fontSize="5" fill="#fff">Start</text></svg>
      </button>
      <a className="m-online" onClick={() => nav('/complaints')}>
        <svg viewBox="0 0 24 24" width="30" height="30" fill="#009688"><path d="M12 1a9 9 0 0 0-9 9v7a3 3 0 0 0 3 3h3v-8H5v-2a7 7 0 0 1 14 0v2h-4v8h4v1h-7v2h6a3 3 0 0 0 3-3V10a9 9 0 0 0-9-9z" /></svg>
        <p>Online</p>
      </a>
      {msg && <div className="toast">{msg}</div>}
      {dlg === 'sign' && (
        <Dialog title="Sign In" onClose={() => setDlg(null)} actions={[{ label: 'CANCEL', onClick: () => setDlg(null) }, { label: 'SIGN IN', disabled: signedToday, onClick: async () => { setDlg(null); flash((await app.signIn()) || 'Signed in!'); } }]}>
          <p>Total：{sign.days} Days</p>
          <p>Today Rewards：{signedToday ? sign.today : 0} coins</p>
          <p>Total Rewards：{sign.total} coins</p>
          <p>Status：{signedToday ? 'Signed in' : 'No sign in'}</p>
        </Dialog>
      )}
      {dlg === 'notice' && (
        <Dialog title="Notice" onClose={() => setDlg(null)} actions={[{ label: 'CLOSE', onClick: () => setDlg(null) }]}>
          {notices.length === 0 ? <p>no notice</p> : notices.map((n) => <div key={n.id}><b>{n.title}</b><p style={{ whiteSpace: 'pre-wrap' }}>{n.body}</p><small className="muted">{new Date(n.at).toLocaleString('en-IN')}</small></div>)}
        </Dialog>
      )}
      {dlg === 'nick' && (
        <Dialog title="Change Nick Name" onClose={() => setDlg(null)} actions={[{ label: 'CANCEL', onClick: () => setDlg(null) }, { label: 'CONFIRM', onClick: async () => { setDlg(null); const err = await app.setNickname(nick.trim().slice(0, 20)); if (err) flash(err); } }]}>
          <input className="d-input" placeholder="Nick Name" value={nick} onChange={(e) => setNick(e.target.value)} />
        </Dialog>
      )}
      {dlg === 'app' && (
        <Dialog title="App Download" onClose={() => setDlg(null)} actions={[{ label: 'CLOSE', onClick: () => setDlg(null) }]}>
          <p>Install on your phone: open this site in Chrome → menu ⋮ → <b>Add to Home screen</b>. On iPhone: Share → <b>Add to Home Screen</b>.</p>
        </Dialog>
      )}
      {dlg === 'logout' && (
        <Dialog title="Confirm" onClose={() => setDlg(null)} actions={[{ label: 'CANCEL', onClick: () => setDlg(null) }, { label: 'YES', onClick: async () => { await app.logout(); nav('/login'); } }]}>
          <p>Do you want to logout?</p>
        </Dialog>
      )}
    </div>
  );
}
