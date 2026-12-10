import { useState } from 'react';
import { PageBar } from '../components/Ui.jsx';
import { useApp } from '../context/AppState.jsx';
import { COLORS, SETTINGS } from '../lib/game.js';

export default function About() {
  const [open, setOpen] = useState('How to Play');
  const S = SETTINGS;
  const { content } = useApp();
  const sections = {
    'How to Play': (
      <>
        <p>Each round lasts 3 minutes. Orders close {S.lockSec} seconds before the result, which is a number 0–9.</p>
        <p><b style={{ color: COLORS.teal.hex }}>{COLORS.teal.label}</b>: 1,3,7,9 pay ×{S.multColor} · 5 pays ×{S.multColorHalf}</p>
        <p><b style={{ color: COLORS.amber.hex }}>{COLORS.amber.label}</b>: 2,4,6,8 pay ×{S.multColor} · 0 pays ×{S.multColorHalf}</p>
        <p><b style={{ color: COLORS.indigo.hex }}>{COLORS.indigo.label}</b>: 0 or 5 pays ×{S.multViolet} · Number: exact match ×{S.multNumber}</p>
        <p>A {Math.round(S.fee * 1000) / 10}% service fee is deducted from each order.</p>
        {content.howToExtra && <p style={{ whiteSpace: 'pre-wrap' }}>{content.howToExtra}</p>}
      </>
    ),
    'Privacy Policy': <p style={{ whiteSpace: 'pre-wrap' }}>{content.privacy}</p>,
    'Risk Disclosure': <p style={{ whiteSpace: 'pre-wrap' }}>{content.risk}</p>,
  };
  return (
    <div className="p-page">
      <PageBar title="About" />
      <div className="p-card">
        {Object.entries(sections).map(([k, v]) => (
          <div key={k}>
            <div className="m-row" onClick={() => setOpen(open === k ? null : k)}><span>{k}</span><span>{open === k ? '−' : '+'}</span></div>
            {open === k && <div className="m-body">{v}</div>}
          </div>
        ))}
      </div>
    </div>
  );
}
