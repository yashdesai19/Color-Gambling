import { useState } from 'react';
import { useNavigate } from 'react-router-dom';

export function PageBar({ title, right, onRight }) {
  const nav = useNavigate();
  return (
    <header className="p-bar">
      <button onClick={() => nav(-1)} aria-label="Back">
        <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="#fff" strokeWidth="2.2"><path d="M20 12H5m6-7l-7 7 7 7" /></svg>
      </button>
      <span className="grow">{title}</span>
      {right && <button onClick={onRight} aria-label="Action">{right}</button>}
    </header>
  );
}
export const PlusIcon = <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="#fff" strokeWidth="2.4"><path d="M12 4v16M4 12h16" /></svg>;
export const MenuIcon = <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="#fff" strokeWidth="2"><path d="M4 7h16M8 12h12M12 17h8" /></svg>;

export function TealTabs({ tabs, value, onChange }) {
  return (
    <div className="p-tabs">
      {tabs.map((t) => <button key={t.value} className={t.value === value ? 'on' : ''} onClick={() => onChange(t.value)}>{t.label}</button>)}
    </div>
  );
}

export function Dialog({ title, children, actions, onClose }) {
  return (
    <div className="d-backdrop" onClick={onClose}>
      <div className="d-box" onClick={(e) => e.stopPropagation()}>
        {title && <h3>{title}</h3>}
        <div className="d-body">{children}</div>
        <div className="d-actions">
          {actions.map((a) => <button key={a.label} onClick={a.onClick} disabled={a.disabled}>{a.label}</button>)}
        </div>
      </div>
    </div>
  );
}

export function usePaged(list, initial = 10) {
  const [page, setPage] = useState(0);
  const [size, setSize] = useState(initial);
  const pages = Math.max(1, Math.ceil(list.length / size));
  const p = Math.min(page, pages - 1);
  return {
    rows: list.slice(p * size, p * size + size),
    footer: (
      <div className="p-foot">
        <span>{list.length ? `${p * size + 1}-${Math.min(list.length, p * size + size)}` : '1-10'} of {list.length || ''}</span>
        <button disabled={p === 0} onClick={() => setPage(p - 1)}>‹</button>
        <button disabled={p >= pages - 1} onClick={() => setPage(p + 1)}>›</button>
        <span className="rpp">Rows per page:
          <select value={size} onChange={(e) => { setSize(+e.target.value); setPage(0); }}>{[10, 20, 50].map((n) => <option key={n}>{n}</option>)}</select>
        </span>
      </div>
    ),
  };
}

export const Empty = () => <p className="p-empty">No data available</p>;

export function UField({ label, as, children, ...props }) {
  return (
    <label className="u-field">
      <span>{label}</span>
      {as === 'select' ? <select {...props}>{children}</select> : as === 'textarea' ? <textarea rows={3} {...props} /> : <input {...props} />}
    </label>
  );
}
