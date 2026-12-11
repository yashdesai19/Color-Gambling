// Shared admin UI (Chat 1): formatting, colours, server-paginated table, small widgets. Same classes as admin.css.
import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api.js';

export const COLORS = { teal: { label: 'Green', hex: '#4caf50' }, amber: { label: 'Red', hex: '#f44336' }, indigo: { label: 'Violet', hex: '#9c27b0' } };
export function colorsOf(n) {
  if (n === 0) return ['amber', 'indigo'];
  if (n === 5) return ['teal', 'indigo'];
  return n % 2 ? ['teal'] : ['amber'];
}
export function numberBg(n) {
  const c = colorsOf(n).map((k) => COLORS[k].hex);
  return c.length === 1 ? c[0] : `linear-gradient(135deg, ${c[1]} 50%, ${c[0]} 50%)`;
}
export const pickLabel = (s) => (typeof s === 'number' ? `Number ${s}` : COLORS[s]?.label || s);
export const fmt = (n) => (n === null || n === undefined ? '—' : Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 }));
export const dt = (t) => (t ? new Date(t).toLocaleString('en-IN', { dateStyle: 'short', timeStyle: 'medium' }) : '—');
export const toMs = (local) => (local ? new Date(local).getTime() : null);

// IST round of a timestamp (same as the server's periods): YYYYMMDD + 001-480
export function roundAt(ts) {
  const IST = 5.5 * 3600e3, DAY = 864e5, R = 180e3;
  const t = ts + IST;
  const dayStart = Math.floor(t / DAY) * DAY;
  const idx = Math.floor((t - dayStart) / R) + 1;
  const d = new Date(dayStart);
  const ymd = `${d.getUTCFullYear()}${String(d.getUTCMonth() + 1).padStart(2, '0')}${String(d.getUTCDate()).padStart(2, '0')}`;
  const startsAt = dayStart + (idx - 1) * R - IST;
  return { period: `${ymd}${String(idx).padStart(3, '0')}`, startsAt, endsAt: startsAt + R };
}

/** Load once (and again when deps change). Returns { data, error, loading, reload }. */
export function useLoad(fn, deps) {
  const [state, set] = useState({ data: null, error: '', loading: true });
  const seq = useRef(0);
  const reload = useCallback(() => {
    const n = ++seq.current;
    set((s) => ({ ...s, loading: true }));
    fn().then((data) => n === seq.current && set({ data, error: '', loading: false }))
      .catch((e) => n === seq.current && set((s) => ({ ...s, error: e.message, loading: false })));
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { reload(); }, [reload]);
  return { ...state, reload };
}

/** Run a write and report its message. Returns [run, note]. */
export function useAction() {
  const [note, setNote] = useState(null);
  const run = useCallback(async (fn, ok) => {
    try {
      const out = await fn();
      setNote({ ok: true, text: typeof ok === 'function' ? ok(out) : ok || 'Saved' });
      return out;
    } catch (e) {
      setNote({ ok: false, text: e.message });
      return undefined;
    }
  }, []);
  return [run, note && <p className={note.ok ? 'pos' : 'neg'}>{note.text}</p>];
}

/**
 * Server-paginated table. `path` + `query` go to the admin API; the response is {items,total,page,size,...}.
 * `onData` receives the whole response (totals etc.). Bump `version` to reload.
 */
export function PagedTable({ path, query, cols, onRow, selected, empty = 'No data', pageSize = 25, version = 0, onData }) {
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(pageSize);
  const [sort, setSort] = useState(null);
  const key = JSON.stringify(query || {});
  useEffect(() => setPage(1), [key, size]);
  const { data, error, loading } = useLoad(
    () => api('GET', path, { query: { ...(query || {}), page, size, ...(sort ? { sort: sort.key, dir: sort.dir } : {}) } })
      .then((d) => { onData?.(d); return d; }),
    [path, key, page, size, sort?.key, sort?.dir, version],
  );
  const rows = data?.items || [];
  const total = data?.total || 0;
  const pages = Math.max(1, Math.ceil(total / size));
  return (
    <div className="a-tablewrap">
      <div className="a-scroll">
        <table className="a-table">
          <thead>
            <tr>
              {cols.map((c) => (
                <th key={c.key} onClick={() => c.sort && setSort((s) => ({ key: c.sort, dir: s?.key === c.sort && s.dir === 'desc' ? 'asc' : 'desc' }))}>
                  {c.label}{sort?.key === c.sort && c.sort ? (sort.dir === 'asc' ? ' ▲' : ' ▼') : ''}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={r.id ?? r.code ?? i} className={selected && selected(r) ? 'sel' : ''} onClick={onRow ? () => onRow(r) : undefined}>
                {cols.map((c) => <td key={c.key} className={c.cls ? c.cls(r) : ''}>{c.render ? c.render(r) : r[c.key]}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
        {error && <p className="neg pad">{error}</p>}
        {!error && !loading && rows.length === 0 && <p className="muted pad">{empty}</p>}
      </div>
      <div className="a-pager">
        <span>{loading ? 'Loading…' : total ? `${(page - 1) * size + 1}–${Math.min(total, page * size)} of ${total}` : '0 rows'}</span>
        <select value={size} onChange={(e) => setSize(+e.target.value)}>{[10, 25, 50, 100].map((n) => <option key={n}>{n}</option>)}</select>
        <button disabled={page <= 1} onClick={() => setPage(page - 1)}>‹</button>
        <button disabled={page >= pages} onClick={() => setPage(page + 1)}>›</button>
      </div>
    </div>
  );
}

/** Plain table for small, already-loaded lists. */
export function Table({ cols, rows, onRow, empty = 'No data' }) {
  return (
    <div className="a-tablewrap"><div className="a-scroll">
      <table className="a-table">
        <thead><tr>{cols.map((c) => <th key={c.key}>{c.label}</th>)}</tr></thead>
        <tbody>
          {(rows || []).map((r, i) => (
            <tr key={r.id ?? r.code ?? i} onClick={onRow ? () => onRow(r) : undefined}>
              {cols.map((c) => <td key={c.key} className={c.cls ? c.cls(r) : ''}>{c.render ? c.render(r) : r[c.key]}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      {(!rows || rows.length === 0) && <p className="muted pad">{empty}</p>}
    </div></div>
  );
}

export function ConfirmBtn({ label, onConfirm, className = 'a-btn danger' }) {
  const [armed, setArmed] = useState(false);
  return (
    <button className={className} onClick={(e) => { e.stopPropagation(); if (armed) { setArmed(false); onConfirm(); } else { setArmed(true); setTimeout(() => setArmed(false), 3000); } }}>
      {armed ? 'Tap again to confirm' : label}
    </button>
  );
}

export const Stat = ({ label, value, tone, sub }) => <div className="a-stat"><span>{label}</span><b className={tone}>{value}</b>{sub && <small>{sub}</small>}</div>;
export const Pick = ({ sel }) => <span className="a-pick" style={{ background: typeof sel === 'number' ? numberBg(sel) : COLORS[sel]?.hex }}>{pickLabel(sel)}</span>;
export const Ball = ({ n }) => (n === undefined || n === null ? '—' : <span className="a-ball" style={{ background: numberBg(n) }}>{n}</span>);
export const Status = ({ s }) => <span className={`a-badge ${s}`}>{s}</span>;
export const Tabs = ({ items, value, onChange }) => <div className="a-tabs">{items.map((t) => <button key={t} className={t === value ? 'on' : ''} onClick={() => onChange(t)}>{t}</button>)}</div>;
export const Filters = ({ children }) => <div className="a-filters">{children}</div>;
export const tone = (n) => (Number(n) >= 0 ? 'pos' : 'neg');
