import { Link } from 'react-router-dom';
import { useApp } from '../context/AppState.jsx';
import { COLORS, ROOMS, SETTINGS, fmt, numberBg } from '../lib/game.js';

export default function Home() {
  const { user, coins, content } = useApp();
  return (
    <div>
      <header className="app-bar">
        <div className="logo sm">CR</div>
        <span className="grow">ColorRush</span>
        <Link to="/about" className="app-bar-link">Rules</Link>
        <Link to="/admin" className="app-bar-link admin">Admin</Link>
      </header>
      <section className="welcome">
        <h1>{content.welcomeTitle}</h1>
        <p>{content.welcomeSub}</p>
      </section>
      <section className="banner">
        <div className="banner-art">{Array.from({ length: 10 }, (_, n) => <span key={n} style={{ background: numberBg(n) }}>{n}</span>)}</div>
        <div className="banner-text">
          <h2>{content.bannerTitle}</h2>
          <p>{content.bannerSub}</p>
          <Link className="w-btn blue" to={user ? '/win' : '/login'}>{user ? `Play now · ${fmt(coins)} coins` : 'Login'}</Link>
        </div>
      </section>
      <div className="home-list">
        {ROOMS.map((r, i) => (
          <Link key={r.id} to={`/win?room=${r.id}`} className="home-row">
            <span className="dot" style={{ background: Object.values(COLORS)[i % 3].hex }} />
            <span className="grow">{r.name}</span>
            <small>3 min</small>
            <span className="arrow">›</span>
          </Link>
        ))}
      </div>
      <div className="card rules">
        <h4>How to play</h4>
        <ul>
          <li><b style={{ color: COLORS.teal.hex }}>{COLORS.teal.label}</b>: 1, 3, 7, 9 pay ×{SETTINGS.multColor} · 5 pays ×{SETTINGS.multColorHalf}</li>
          <li><b style={{ color: COLORS.amber.hex }}>{COLORS.amber.label}</b>: 2, 4, 6, 8 pay ×{SETTINGS.multColor} · 0 pays ×{SETTINGS.multColorHalf}</li>
          <li><b style={{ color: COLORS.indigo.hex }}>{COLORS.indigo.label}</b>: 0 or 5 pays ×{SETTINGS.multViolet}</li>
          <li><b>Number</b>: exact match pays ×{SETTINGS.multNumber}</li>
        </ul>
        <p className="muted">Betting closes {SETTINGS.lockSec}s before each result. {Math.round(SETTINGS.fee * 1000) / 10}% fee per order. Coins are virtual.</p>
        {content.howToExtra && <p style={{ whiteSpace: 'pre-wrap', marginTop: 8 }}>{content.howToExtra}</p>}
      </div>
    </div>
  );
}
