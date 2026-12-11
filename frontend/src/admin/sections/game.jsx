// Bets, Rounds, Gift codes, Red envelopes, Luck draw, Settings, Content, Tools — admin API (Chat 1).
import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { Ball, COLORS, ConfirmBtn, Filters, PagedTable, Pick, Stat, Status, Table, colorsOf, dt, fmt, numberBg, roundAt, tone, toMs, useAction, useLoad } from '../ui.jsx';
import { drawCols, envCols } from './people.jsx';

const ROOMS = ['sky', 'ember', 'ocean', 'nova'];

// ---------------------------------------------------------------- bets

export function BetsTable({ query, hideUser, openUser, canWrite, onData }) {
  const [version, setVersion] = useState(0);
  const [run, note] = useAction();
  return (
    <>
      {note}
      <PagedTable path="/bets" query={query} version={version} onData={onData} cols={[
        { key: 'createdAt', label: 'Time', render: (r) => dt(r.createdAt), sort: 'createdAt' },
        ...(hideUser ? [] : [{ key: 'mobile', label: 'User', render: (r) => <a onClick={(e) => { e.stopPropagation(); openUser?.(r.userId); }}>{r.mobile}</a> }]),
        { key: 'room', label: 'Room' }, { key: 'period', label: 'Period' },
        { key: 'selection', label: 'Pick', render: (r) => <Pick sel={r.selection} /> },
        { key: 'amount', label: 'Stake', render: (r) => fmt(r.amount), sort: 'amount' },
        { key: 'result', label: 'Result', render: (r) => <Ball n={r.result} /> },
        { key: 'status', label: 'Status', render: (r) => <Status s={r.status} /> },
        { key: 'payout', label: 'Payout', render: (r) => (r.status === 'won' ? fmt(r.payout) : r.status === 'lost' ? '0' : r.status === 'void' ? 'refunded' : '—'), cls: (r) => (r.status === 'won' ? 'pos' : ''), sort: 'payout' },
        ...(canWrite ? [{ key: 'act', label: '', render: (r) => (r.status === 'pending' ? <ConfirmBtn className="a-btn sm danger" label="Refund" onConfirm={() => run(() => api('POST', `/bets/${r.id}/refund`, { body: {} }), 'Refunded').then(() => setVersion((v) => v + 1))} /> : null) }] : []),
      ]} empty="No bets" />
    </>
  );
}

export function Bets({ openUser, canWrite }) {
  const [f, setF] = useState({ mobile: '', room: '', status: '', period: '', pick: '' });
  const [t, setT] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  return (
    <div className="a-panel">
      <Filters>
        <input className="a-input" placeholder="Mobile" value={f.mobile} onChange={set('mobile')} />
        <input className="a-input" placeholder="Period" value={f.period} onChange={set('period')} />
        <select className="a-input" value={f.room} onChange={set('room')}><option value="">All rooms</option>{ROOMS.map((r) => <option key={r}>{r}</option>)}</select>
        <select className="a-input" value={f.status} onChange={set('status')}><option value="">All status</option>{['pending', 'won', 'lost', 'void'].map((s) => <option key={s}>{s}</option>)}</select>
        <select className="a-input" value={f.pick} onChange={set('pick')}><option value="">All picks</option>{Object.entries(COLORS).map(([k, c]) => <option key={k} value={k}>{c.label}</option>)}{Array.from({ length: 10 }, (_, n) => <option key={n} value={n}>Number {n}</option>)}</select>
      </Filters>
      {t && <div className="a-stats mini"><Stat label="Bets" value={t.totals.bets} /><Stat label="Stake" value={fmt(t.totals.stake)} /><Stat label="Payout" value={fmt(t.totals.payout)} /><Stat label="House" value={fmt(t.totals.house)} tone={tone(t.totals.house)} /></div>}
      <BetsTable query={f} openUser={openUser} canWrite={canWrite} onData={setT} />
    </div>
  );
}

// ---------------------------------------------------------------- rounds

export function Rounds({ openUser, canWrite, isDev }) {
  const [room, setRoom] = useState('sky');
  const [now, setNow] = useState(Date.now());
  const { data: live, reload } = useLoad(() => api('GET', '/rounds/live'), []);
  const [run, note] = useAction();
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  const current = roundAt(now);
  useEffect(() => { const t = setInterval(reload, 5000); return () => clearInterval(t); }, [reload]);
  useEffect(reload, [current.period]); // eslint-disable-line react-hooks/exhaustive-deps
  const force = (r, period, n) => run(() => api('PUT', '/rounds/override', { body: { room: r, period, result: n } }), n === null ? 'Forced result cleared' : `Forced ${n}`).then(reload);
  return (
    <>
      {isDev && <div className="a-banner">Test mode (ENV=dev): forcing a result is only for checking settlement. This does not exist in production — live results come from the provably fair engine.</div>}
      {note}
      <div className="a-rooms">
        {(live || []).map((x) => {
          const pending = x.pending > 0;
          const next = roundAt(current.endsAt + 1).period;
          return (
            <div key={x.room} className="a-panel">
              <h3>{x.name} {!x.enabled && <span className="a-badge lost">closed</span>}</h3>
              <p>Live bets <b>{x.bets}</b> · stake <b>{fmt(x.stake)}</b> {x.round && <span className="muted">· {x.round.period}</span>}</p>
              <div className="a-chips">{Object.entries(x.byPick).map(([k, v]) => <span key={k}>{k}: {fmt(v)}</span>)}{!x.bets && <span className="muted">no bets</span>}</div>
              {isDev && x.round && <p className="muted">Natural result: {x.naturalResult} {x.forcedResult !== null && x.forcedResult !== undefined && <b className="neg">→ forced {x.forcedResult}</b>}</p>}
              <label className="a-label">Payout if result is… (exposure)</label>
              <div className="a-exposure">{x.exposure.map((v, n) => <span key={n}><Ball n={n} />{fmt(v)}</span>)}</div>
              {isDev && canWrite && x.round && (
                <>
                  <label className="a-label">Force this period ({x.round.period})</label>
                  <div className="a-nums">
                    {Array.from({ length: 10 }, (_, n) => <button key={n} className={x.forcedResult === n ? 'on' : ''} style={{ background: numberBg(n) }} onClick={() => force(x.room, x.round.period, n)}>{n}</button>)}
                    {x.forcedResult !== null && x.forcedResult !== undefined && <button className="clear" onClick={() => force(x.room, x.round.period, null)}>clear</button>}
                  </div>
                  <label className="a-label">Force next period ({next})</label>
                  <div className="a-nums">{Array.from({ length: 10 }, (_, n) => <button key={n} className="plain" onClick={() => force(x.room, next, n)}>{n}</button>)}</div>
                </>
              )}
              {canWrite && pending && x.round && <ConfirmBtn label={`Void period & refund ${x.pending} bets`} onConfirm={() => run(() => api('POST', `/rounds/${x.roundId}/void`, { body: {} }), (o) => `Voided, ${o.refunded} bets refunded`).then(reload)} />}
              {x.round && x.bets > 0 && <details><summary>Bet list</summary><BetsTable query={{ room: x.room, period: x.round.period }} openUser={openUser} canWrite={canWrite} /></details>}
            </div>
          );
        })}
      </div>
      <div className="a-panel" style={{ marginTop: 16 }}>
        <h3>Round history</h3>
        <Filters><select className="a-input" value={room} onChange={(e) => setRoom(e.target.value)}>{ROOMS.map((r) => <option key={r}>{r}</option>)}</select></Filters>
        <PagedTable path="/rounds/history" query={{ room }} cols={[
          { key: 'period', label: 'Period', sort: 'period' },
          { key: 'result', label: 'Result', render: (r) => <>{<Ball n={r.result} />} {r.forced && <span className="a-badge lost">forced</span>}</> },
          { key: 'colors', label: 'Colour', render: (r) => (r.result === null ? r.status : colorsOf(r.result).map((c) => COLORS[c].label).join(' + ')) },
          { key: 'bets', label: 'Bets' }, { key: 'stake', label: 'Stake', render: (r) => fmt(r.stake) }, { key: 'payout', label: 'Payout', render: (r) => fmt(r.payout) },
          { key: 'house', label: 'House', render: (r) => fmt(r.house), cls: (r) => tone(r.house) },
          ...(canWrite ? [{ key: 'x', label: '', render: (r) => (['open', 'locked'].includes(r.status) ? <ConfirmBtn className="a-btn sm danger" label="Void" onConfirm={() => run(() => api('POST', `/rounds/${r.id}/void`, { body: {} }), (o) => `Voided, ${o.refunded} bets refunded`).then(reload)} /> : null) }] : []),
        ]} empty="No rounds yet" />
      </div>
    </>
  );
}

// ---------------------------------------------------------------- gift codes

export function GiftCodes({ canWrite }) {
  const [f, setF] = useState({ code: '', amount: 100, maxUses: 100, expires: '', note: '' });
  const [open, setOpen] = useState(null);
  const [version, setVersion] = useState(0);
  const [run, note] = useAction();
  const { data: used } = useLoad(() => (open ? api('GET', `/gift-codes/${open}/redemptions`) : Promise.resolve(null)), [open, version]);
  const create = () => run(() => api('POST', '/gift-codes', { body: { code: f.code || null, amount: +f.amount, maxUses: +f.maxUses || 0, expiresAt: toMs(f.expires), note: f.note } }), (g) => `Created ${g.code}`)
    .then((r) => { if (r) { setF({ ...f, code: '', note: '' }); setVersion((v) => v + 1); } });
  return (
    <div className="a-grid2">
      {canWrite && (
        <div className="a-panel a-form">
          <h3>Create gift code</h3>
          <p className="muted">Players redeem codes on My → Red Envelope. Each player can use a code once.</p>
          <label className="a-field"><span>Code (blank = random)</span><input className="a-input" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '') })} /></label>
          <label className="a-field"><span>Coins per use</span><input className="a-input" type="number" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></label>
          <label className="a-field"><span>Max uses (0 = unlimited)</span><input className="a-input" type="number" value={f.maxUses} onChange={(e) => setF({ ...f, maxUses: e.target.value })} /></label>
          <label className="a-field"><span>Expires</span><input className="a-input" type="datetime-local" value={f.expires} onChange={(e) => setF({ ...f, expires: e.target.value })} /></label>
          <label className="a-field"><span>Internal note</span><input className="a-input" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
          <button className="a-btn primary" onClick={create}>Create code</button>
          {note}
        </div>
      )}
      <div className="a-panel">
        <h3>Codes</h3>
        <PagedTable path="/gift-codes" version={version} cols={[
          { key: 'code', label: 'Code' }, { key: 'amount', label: 'Coins', render: (r) => fmt(r.amount) },
          { key: 'used', label: 'Used', render: (r) => `${r.used}/${r.maxUses || '∞'}`, sort: 'used' },
          { key: 'given', label: 'Given', render: (r) => fmt(r.given) }, { key: 'expiresAt', label: 'Expires', render: (r) => dt(r.expiresAt) },
          { key: 'status', label: 'Status', render: (r) => <Status s={r.status} /> },
          ...(canWrite ? [{ key: 'x', label: '', render: (r) => <button className="a-btn sm" onClick={(e) => { e.stopPropagation(); run(() => api('POST', `/gift-codes/${r.code}/toggle`), 'Saved').then(() => setVersion((v) => v + 1)); }}>{r.active ? 'Disable' : 'Enable'}</button> }] : []),
        ]} onRow={(r) => setOpen(r.code)} selected={(r) => r.code === open} empty="No gift codes yet" />
        {open && <><h3>Redeemed ({used?.length ?? 0})</h3><Table cols={[{ key: 'mobile', label: 'User' }, { key: 'amount', label: 'Coins', render: (r) => fmt(r.amount) }, { key: 'at', label: 'Time', render: (r) => dt(r.at) }]} rows={used} empty="Nobody yet" /></>}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- red envelopes, luck draw

export function Envelopes({ canWrite }) {
  const [st, setSt] = useState('');
  const [sum, setSum] = useState(null);
  const [version, setVersion] = useState(0);
  const [run, note] = useAction();
  return (
    <div className="a-panel">
      {sum && <div className="a-stats mini">
        <Stat label="Waiting" value={sum.stats.waiting || 0} sub={`${fmt(sum.waitingCoins)} coins locked`} />
        <Stat label="Claimed" value={sum.stats.claimed || 0} /><Stat label="Revoked" value={sum.stats.revoked || 0} />
      </div>}
      <Filters><select className="a-input" value={st} onChange={(e) => setSt(e.target.value)}><option value="">All</option><option>waiting</option><option>claimed</option><option>revoked</option></select></Filters>
      {note}
      <PagedTable path="/envelopes" query={{ status: st }} version={version} onData={setSum} cols={[...envCols,
        ...(canWrite ? [{ key: 'x', label: '', render: (r) => (r.status === 'waiting' ? <ConfirmBtn className="a-btn sm danger" label="Revoke + refund" onConfirm={() => run(() => api('POST', `/envelopes/${r.code}/revoke`), (o) => `Refunded ${fmt(o.refunded)}`).then(() => setVersion((v) => v + 1))} /> : null) }] : []),
      ]} empty="No red envelopes" />
    </div>
  );
}

export function Draws() {
  const [sum, setSum] = useState(null);
  return (
    <div className="a-panel">
      {sum && <div className="a-stats mini"><Stat label="Draws" value={sum.stats.draws} /><Stat label="Coins given" value={fmt(sum.stats.given)} /><Stat label="Average prize" value={fmt(sum.stats.average)} /><Stat label="Jackpots (500+)" value={sum.stats.jackpots} /></div>}
      <PagedTable path="/luck-draws" onData={setSum} cols={drawCols} empty="No draws yet" />
    </div>
  );
}

// ---------------------------------------------------------------- settings, content

const FIELDS = [
  ['Game', [['fee', 'Service fee (0.02 = 2%)', 0.001], ['lockSec', 'Betting lock before result (seconds)', 1], ['minBet', 'Minimum order', 1], ['maxBet', 'Maximum order', 1]]],
  ['Payout multipliers', [['multColor', 'Green / Red', 0.1], ['multColorHalf', 'Green/Red when result is 0 or 5', 0.1], ['multViolet', 'Violet (0 or 5)', 0.1], ['multNumber', 'Exact number', 0.1]]],
  ['Rewards (coins)', [['dailyBonus', 'Daily bonus / register bonus', 1], ['inviteBonus', 'Invite bonus (each side)', 1], ['signBase', 'Sign-in base', 1], ['signStep', 'Sign-in step per streak day', 1], ['signMax', 'Sign-in max per day', 1], ['envelopeMin', 'Red envelope minimum', 1]]],
  ['Luck draw', [['freeDraws', 'Free draws per day', 1], ['drawPerBets', '+1 draw every N bets', 1]]],
  ['Alerts', [['alertBigWin', 'Flag a single win above (coins)', 1], ['alertBetsPerPeriod', 'Flag a user with more bets in one period than', 1]]],
];

export function Settings({ canWrite }) {
  const { data, reload } = useLoad(() => api('GET', '/settings'), []);
  const [s, setS] = useState(null);
  const [run, note] = useAction();
  useEffect(() => { if (data) setS(data.settings); }, [data]);
  if (!s) return <p className="muted">Loading…</p>;
  const num = (k) => (e) => setS({ ...s, [k]: e.target.value === '' ? '' : Number(e.target.value) });
  const save = () => run(() => api('PUT', '/settings', { body: s }), 'Saved — applied to every player at once').then((r) => r && reload());
  const r = data.rtp;
  return (
    <div className="a-grid2">
      <div className="a-panel a-form">
        {FIELDS.map(([group, fields]) => (
          <fieldset key={group}><legend>{group}</legend>
            {fields.map(([k, label, step]) => <label key={k} className="a-field"><span>{label}</span><input className="a-input" type="number" step={step} value={s[k]} onChange={num(k)} /></label>)}
          </fieldset>
        ))}
        <fieldset><legend>Rooms</legend>
          {Object.entries(s.rooms).map(([id, room]) => (
            <div key={id} className="a-row">
              <input className="a-input" value={room.name} onChange={(e) => setS({ ...s, rooms: { ...s.rooms, [id]: { ...room, name: e.target.value } } })} />
              <label className="a-check"><input type="checkbox" checked={room.enabled} onChange={(e) => setS({ ...s, rooms: { ...s.rooms, [id]: { ...room, enabled: e.target.checked } } })} /> Open</label>
            </div>
          ))}
        </fieldset>
        <fieldset><legend>VIP levels (lifetime stake needed for V0, V1, V2…)</legend>
          <input className="a-input" value={s.vipLevels.join(', ')} onChange={(e) => setS({ ...s, vipLevels: e.target.value.split(',').map((x) => Number(x.trim())).filter((x) => !Number.isNaN(x)) })} />
        </fieldset>
        <label className="a-check big"><input type="checkbox" checked={s.maintenance} onChange={(e) => setS({ ...s, maintenance: e.target.checked })} /> Maintenance mode (blocks new orders)</label>
        {canWrite && <div className="a-row"><button className="a-btn primary" onClick={save}>Save settings</button><button className="a-btn" onClick={() => setS(data.defaults)}>Load defaults</button></div>}
        {note}
      </div>
      <div className="a-panel">
        <h3>Return-to-player check</h3>
        <p className="muted">With fair random results, the expected coins returned per 100 staked (saved settings):</p>
        <div className="a-stats mini">
          <Stat label="Green / Red" value={fmt(r.color * 100)} tone={r.color <= 1 ? 'pos' : 'neg'} />
          <Stat label="Violet" value={fmt(r.violet * 100)} tone={r.violet <= 1 ? 'pos' : 'neg'} />
          <Stat label="Number" value={fmt(r.number * 100)} tone={r.number <= 1 ? 'pos' : 'neg'} />
        </div>
        <p className="muted">Above 100 means players gain coins on average and the coin economy inflates. Round length is fixed at 180 s (480 periods a day).</p>
      </div>
    </div>
  );
}

const CONTENT_FIELDS = [
  ['welcomeTitle', 'Home — welcome title'], ['welcomeSub', 'Home — welcome subtitle'], ['bannerTitle', 'Home — banner title'], ['bannerSub', 'Home — banner subtitle'],
  ['howToExtra', 'Extra "How to play" text', true], ['privacy', 'Privacy policy', true], ['risk', 'Risk disclosure', true], ['support', 'Support hours (complaint form)'],
];

export function Content({ canWrite }) {
  const { data } = useLoad(() => api('GET', '/content'), []);
  const [c, setC] = useState(null);
  const [run, note] = useAction();
  useEffect(() => { if (data) setC(data.content); }, [data]);
  if (!c) return <p className="muted">Loading…</p>;
  return (
    <div className="a-grid2">
      <div className="a-panel a-form">
        {CONTENT_FIELDS.map(([k, label, long]) => (
          <label key={k} className="a-stack"><span>{label}</span>
            {long ? <textarea className="a-input" rows={4} value={c[k]} onChange={(e) => setC({ ...c, [k]: e.target.value })} /> : <input className="a-input" value={c[k]} onChange={(e) => setC({ ...c, [k]: e.target.value })} />}
          </label>
        ))}
        {canWrite && <div className="a-row"><button className="a-btn primary" onClick={() => run(() => api('PUT', '/content', { body: c }), 'Saved — live on the player site')}>Save content</button><button className="a-btn" onClick={() => setC(data.defaults)}>Load defaults</button></div>}
        {note}
      </div>
      <div className="a-panel">
        <h3>Preview — Home</h3>
        <div className="a-preview">
          <h1>{c.welcomeTitle}</h1><p>{c.welcomeSub}</p>
          <div className="a-preview-banner"><h2>{c.bannerTitle}</h2><p>{c.bannerSub}</p></div>
          {c.howToExtra && <p className="muted" style={{ whiteSpace: 'pre-wrap' }}>{c.howToExtra}</p>}
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- tools (dev only)

export function Tools() {
  const [n, setN] = useState(5);
  const [run, note] = useAction();
  return (
    <div className="a-panel tools">
      <div className="a-banner">Dev only: these tools don't exist in production.</div>
      <div className="a-row"><input className="a-input small" type="number" min="1" max="50" value={n} onChange={(e) => setN(Math.max(1, Math.min(50, +e.target.value || 1)))} /><button className="a-btn primary" onClick={() => run(() => api('POST', '/tools/seed-users', { body: { count: n } }), (o) => `Seeded ${o.mobiles.length} users (password ${o.password}) with 10,000 coins`)}>Seed test users</button></div>
      <div className="a-row"><button className="a-btn" onClick={() => run(() => api('POST', '/tools/simulate-bets'), (o) => `Placed ${o.placed} random bets in the current period`)}>Simulate random bets (current period, open rooms)</button></div>
      <div className="a-row"><button className="a-btn" onClick={() => run(() => api('POST', '/tools/settle-now'), (o) => `Settled ${o.settled} finished rounds`)}>Settle finished rounds now</button></div>
      {note}
    </div>
  );
}
