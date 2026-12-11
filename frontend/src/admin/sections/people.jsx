// Users, Referrals, Complaints, Messages, Notices, Admin accounts — admin API (Chat 1).
import { useState } from 'react';
import { api } from '../api.js';
import { ConfirmBtn, Filters, PagedTable, Stat, Status, Table, Tabs, dt, fmt, tone, toMs, useAction, useLoad } from '../ui.jsx';
import { BetsTable } from './game.jsx';
import { ledgerCols } from './overview.jsx';

// ---------------------------------------------------------------- users

export function Users({ focus, setFocus, canWrite }) {
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('all');
  const [picked, setPicked] = useState([]);
  const [bulkAmt, setBulkAmt] = useState('');
  const [bulkMsg, setBulkMsg] = useState('');
  const [version, setVersion] = useState(0);
  const [run, note] = useAction();
  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  const bulk = (body, label) => run(() => api('POST', '/users/bulk', { body: { userIds: picked, ...body } }), (o) => `${label}: ${o.affected} users`).then(() => setVersion((v) => v + 1));
  return (
    <div className="a-split">
      <div className="a-panel">
        <Filters>
          <input className="a-input" placeholder="Search mobile / nickname" value={search} onChange={(e) => setSearch(e.target.value)} />
          <select className="a-input" value={status} onChange={(e) => setStatus(e.target.value)}><option value="all">All</option><option value="active">Active</option><option value="disabled">Disabled</option><option value="vip">VIP 2+</option></select>
          {picked.length > 0 && <button className="a-btn sm" onClick={() => setPicked([])}>Clear selection ({picked.length})</button>}
        </Filters>
        {canWrite && picked.length > 0 && (
          <div className="a-bulk">
            <b>{picked.length} selected</b>
            <input className="a-input small" placeholder="Coins" value={bulkAmt} onChange={(e) => setBulkAmt(e.target.value.replace(/[^\d.]/g, ''))} />
            <button className="a-btn" onClick={() => +bulkAmt > 0 && bulk({ action: 'coins', amount: +bulkAmt, reason: 'bulk top-up' }, `+${bulkAmt} coins`)}>+ Coins</button>
            <button className="a-btn" onClick={() => bulk({ action: 'disable' }, 'Disabled')}>Disable</button>
            <button className="a-btn" onClick={() => bulk({ action: 'enable' }, 'Enabled')}>Enable</button>
            <input className="a-input grow" placeholder="Message to selected users" value={bulkMsg} onChange={(e) => setBulkMsg(e.target.value)} />
            <button className="a-btn primary" onClick={() => bulkMsg.trim() && bulk({ action: 'message', title: 'Message from support', body: bulkMsg.trim() }, 'Message sent').then(() => setBulkMsg(''))}>Send</button>
          </div>
        )}
        {note}
        <PagedTable path="/users" query={{ search, status }} version={version} cols={[
          { key: 'pick', label: '✓', render: (r) => <input type="checkbox" checked={picked.includes(r.id)} onClick={(e) => e.stopPropagation()} onChange={() => toggle(r.id)} /> },
          { key: 'mobile', label: 'Mobile', sort: 'mobile' },
          { key: 'vip', label: 'VIP', render: (r) => `V${r.vip}`, sort: 'staked' },
          { key: 'nickname', label: 'Nick', render: (r) => r.nickname || '—' },
          { key: 'coins', label: 'Coins', render: (r) => fmt(r.coins), sort: 'coins' },
          { key: 'bets', label: 'Bets', sort: 'bets' },
          { key: 'net', label: 'Net', render: (r) => fmt(r.net), cls: (r) => tone(r.net), sort: 'net' },
          { key: 'createdAt', label: 'Joined', render: (r) => dt(r.createdAt), sort: 'createdAt' },
          { key: 'disabled', label: 'Status', render: (r) => <Status s={r.disabled ? 'disabled' : 'active'} /> },
        ]} onRow={(r) => setFocus(r.id)} selected={(r) => r.id === focus} empty="No users" />
      </div>
      {focus ? <UserDetail key={focus} id={focus} canWrite={canWrite} onChange={() => setVersion((v) => v + 1)} onGone={() => setFocus(null)} /> : <div className="a-panel muted">Select a user to see full details.</div>}
    </div>
  );
}

function UserDetail({ id, canWrite, onChange, onGone }) {
  const [tab, setTab] = useState('Overview');
  const { data: u, error, reload } = useLoad(() => api('GET', `/users/${id}`), [id]);
  const [amt, setAmt] = useState('');
  const [reason, setReason] = useState('test top-up');
  const [form, setForm] = useState(null);
  const [tag, setTag] = useState('');
  const [dm, setDm] = useState('');
  const [run, note] = useAction();
  if (error) return <div className="a-panel neg">{error}</div>;
  if (!u) return <div className="a-panel muted">Loading…</div>;
  const f = form || { nickname: u.nickname, note: u.note };
  const done = (fn, msg) => run(fn, msg).then((r) => { reload(); onChange(); return r; });
  const adjust = (sign, n = Number(amt)) => (n > 0 ? done(() => api('POST', `/users/${id}/coins`, { body: { amount: sign * n, reason: reason || 'admin' } }), `${sign > 0 ? 'Added' : 'Removed'} ${fmt(n)} coins`).then(() => setAmt('')) : null);
  const post = (path, msg) => done(() => api('POST', `/users/${id}/${path}`), msg);
  return (
    <div className="a-panel">
      <div className="a-userhead">
        <div className="a-avatar">{(u.nickname || u.mobile).slice(-1).toUpperCase()}</div>
        <div>
          <h3>{u.mobile} {u.nickname && <small>({u.nickname})</small>} <span className="a-badge vip">VIP {u.vip}</span> {u.tags.map((t) => <span key={t} className="a-badge">{t}</span>)}</h3>
          <p className="muted">ID {u.id} · invite code {u.inviteCode} · invited by {u.invitedBy || '—'} · {u.invites} invited · joined {dt(u.createdAt)} · last login {dt(u.lastLoginAt)}</p>
        </div>
        <Status s={u.disabled ? 'disabled' : 'active'} />
      </div>
      <div className="a-stats mini">
        <Stat label="Coins" value={fmt(u.coins)} /><Stat label="Bets" value={u.bets} sub={`${u.pending} pending`} />
        <Stat label="Staked" value={fmt(u.totalStaked)} /><Stat label="Win rate" value={u.winRate === null ? '—' : `${Math.round(u.winRate * 100)}%`} />
        <Stat label="Net P/L" value={fmt(u.net)} tone={tone(u.net)} /><Stat label="Sign-in streak" value={u.signInStreak} />
      </div>
      <Tabs items={['Overview', 'Bets', 'Ledger', 'Invites', 'Envelopes', 'Draws', 'Complaints', 'Logins']} value={tab} onChange={setTab} />
      {tab === 'Overview' && canWrite && (
        <div className="a-form">
          <label>Coins</label>
          <div className="a-row">
            <input className="a-input" inputMode="decimal" placeholder="Amount" value={amt} onChange={(e) => setAmt(e.target.value.replace(/[^\d.]/g, ''))} />
            <input className="a-input" placeholder="Reason" value={reason} onChange={(e) => setReason(e.target.value)} />
            <button className="a-btn primary" onClick={() => adjust(1)}>+ Add</button>
            <button className="a-btn" onClick={() => adjust(-1)}>− Remove</button>
          </div>
          <div className="a-row">{[1000, 10000, 100000].map((n) => <button key={n} className="a-btn" onClick={() => adjust(1, n)}>+{fmt(n)}</button>)}</div>
          <label>Profile</label>
          <div className="a-row">
            <input className="a-input" placeholder="Nickname" value={f.nickname} onChange={(e) => setForm({ ...f, nickname: e.target.value })} />
            <input className="a-input grow" placeholder="Internal admin note" value={f.note} onChange={(e) => setForm({ ...f, note: e.target.value })} />
            <button className="a-btn" onClick={() => done(() => api('PATCH', `/users/${id}`, { body: f }), 'Profile saved')}>Save</button>
          </div>
          <label>Tags</label>
          <div className="a-row">
            {u.tags.map((t) => <button key={t} className="a-btn sm" onClick={() => done(() => api('PATCH', `/users/${id}`, { body: { tags: u.tags.filter((x) => x !== t) } }), 'Tag removed')}>{t} ✕</button>)}
            <input className="a-input small" placeholder="tag" value={tag} onChange={(e) => setTag(e.target.value)} />
            <button className="a-btn" onClick={() => tag.trim() && done(() => api('PATCH', `/users/${id}`, { body: { tags: [...u.tags, tag.trim()] } }), 'Tag added').then(() => setTag(''))}>Add tag</button>
          </div>
          <label>Send message</label>
          <div className="a-row">
            <input className="a-input grow" placeholder="Message to this user's inbox" value={dm} onChange={(e) => setDm(e.target.value)} />
            <button className="a-btn primary" onClick={() => dm.trim() && done(() => api('POST', '/users/bulk', { body: { userIds: [id], action: 'message', title: 'Message from support', body: dm.trim() } }), 'Message sent').then(() => setDm(''))}>Send</button>
          </div>
          <label>Account</label>
          <div className="a-row">
            <button className="a-btn" onClick={() => post(u.disabled ? 'enable' : 'disable', u.disabled ? 'Enabled' : 'Disabled (logged out)')}>{u.disabled ? 'Enable account' : 'Disable account'}</button>
            <button className="a-btn" onClick={() => post('reset-limits', 'Daily bonus available again')}>Reset daily limits</button>
            <button className="a-btn" onClick={() => post('force-logout', 'Logged out everywhere')}>Force logout</button>
            <ConfirmBtn label="Reset user" onConfirm={() => post('reset', 'Coins set to 0, profile cleared')} />
            <ConfirmBtn label="Delete user" onConfirm={() => run(() => api('DELETE', `/users/${id}`), 'Deleted').then(() => { onChange(); onGone(); })} />
          </div>
          {note}
        </div>
      )}
      {tab === 'Bets' && <BetsTable query={{ userId: id }} hideUser canWrite={canWrite} />}
      {tab === 'Ledger' && <PagedTable path={`/users/${id}/ledger`} cols={ledgerCols(null, true)} empty="No ledger rows" />}
      {tab === 'Invites' && <InvitesTab id={id} />}
      {tab === 'Envelopes' && <PagedTable path="/envelopes" query={{ userId: id }} cols={envCols} empty="No red envelopes" />}
      {tab === 'Draws' && <PagedTable path="/luck-draws" query={{ userId: id }} cols={drawCols} empty="No draws" />}
      {tab === 'Complaints' && <PagedTable path="/complaints" query={{ userId: id }} cols={[{ key: 'createdAt', label: 'Time', render: (r) => dt(r.createdAt) }, { key: 'type', label: 'Type' }, { key: 'description', label: 'Description' }, { key: 'status', label: 'Status', render: (r) => <Status s={r.status} /> }, { key: 'reply', label: 'Reply' }]} empty="No complaints" />}
      {tab === 'Logins' && <Table cols={[{ key: 'at', label: 'Login time', render: (r) => dt(r.at) }, { key: 'ip', label: 'IP' }, { key: 'userAgent', label: 'Device' }]} rows={u.logins} empty="No logins recorded" />}
    </div>
  );
}

function InvitesTab({ id }) {
  const { data } = useLoad(() => api('GET', `/users/${id}/invites`), [id]);
  return <Table cols={[{ key: 'mobile', label: 'Invited user' }, { key: 'createdAt', label: 'Joined', render: (r) => dt(r.createdAt) }, { key: 'coins', label: 'Coins', render: (r) => fmt(r.coins) }]} rows={data} empty="No invites" />;
}

export const envCols = [
  { key: 'code', label: 'Code' }, { key: 'ownerId', label: 'Created by (id)' }, { key: 'amount', label: 'Amount', render: (r) => fmt(r.amount) },
  { key: 'createdAt', label: 'Created', render: (r) => dt(r.createdAt), sort: 'createdAt' }, { key: 'status', label: 'Status', render: (r) => <Status s={r.status} /> },
  { key: 'claimedBy', label: 'Claimed by (id)', render: (r) => r.claimedBy || '—' }, { key: 'claimedAt', label: 'Claimed at', render: (r) => dt(r.claimedAt) },
];
export const drawCols = [{ key: 'at', label: 'Time', render: (r) => dt(r.at), sort: 'at' }, { key: 'mobile', label: 'User' }, { key: 'prize', label: 'Prize', render: (r) => fmt(r.prize), sort: 'prize' }];

// ---------------------------------------------------------------- referrals

export function Referrals({ openUser }) {
  const [sum, setSum] = useState(null);
  const [open, setOpen] = useState(null);
  return (
    <div className="a-split">
      <div className="a-panel">
        {sum && <div className="a-stats mini"><Stat label="Referred users" value={sum.referredUsers} /><Stat label="Active inviters" value={sum.total} /><Stat label="Invite bonus paid" value={fmt(sum.inviteBonusPaid)} /></div>}
        <PagedTable path="/referrals" onData={setSum} cols={[{ key: 'mobile', label: 'Inviter' }, { key: 'code', label: 'Code' }, { key: 'invited', label: 'Invited', sort: 'invited' }, { key: 'earned', label: 'Earned', render: (r) => fmt(r.earned) }]} onRow={(r) => setOpen(r)} selected={(r) => r.id === open?.id} empty="No referrals yet" />
      </div>
      <div className="a-panel">
        {open ? <><h3>Invited by {open.mobile} <a onClick={() => openUser(open.id)}>open user →</a></h3><InvitesTab id={open.id} /></> : <p className="muted">Select an inviter.</p>}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- complaints

export function Complaints({ openUser, canWrite }) {
  const [tab, setTab] = useState('wait');
  const [reply, setReply] = useState({});
  const { data, reload } = useLoad(() => api('GET', '/complaints', { query: { status: tab, size: 100 } }), [tab]);
  const [run, note] = useAction();
  const act = (fn, msg) => run(fn, msg).then(reload);
  return (
    <div className="a-panel">
      <Tabs items={['wait', 'completed']} value={tab} onChange={setTab} />
      {note}
      {data?.items.length === 0 && <p className="muted">Nothing here.</p>}
      {data?.items.map((c) => (
        <div key={c.id} className="a-ticket">
          <p><b>{c.type}</b> · <a onClick={() => openUser(c.userId)}>{c.mobile}</a> · {dt(c.createdAt)} · <Status s={c.status} /></p>
          <p>{c.outId && <>Order <b>{c.outId}</b> · </>}{c.whatsapp && <>WhatsApp {c.whatsapp} · </>}{c.description}</p>
          {canWrite && (c.status === 'wait' ? (
            <div className="a-row">
              <input className="a-input grow" placeholder="Reply to user" value={reply[c.id] || ''} onChange={(e) => setReply({ ...reply, [c.id]: e.target.value })} />
              <button className="a-btn primary" onClick={() => act(() => api('POST', `/complaints/${c.id}/reply`, { body: { reply: reply[c.id] || 'Resolved' } }), 'Replied')}>Reply &amp; complete</button>
            </div>
          ) : (
            <div className="a-row"><span className="muted">Reply: {c.reply} · {dt(c.repliedAt)}</span><button className="a-btn sm" onClick={() => act(() => api('POST', `/complaints/${c.id}/reopen`), 'Reopened')}>Reopen</button></div>
          ))}
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- messages

export function Messages({ canWrite }) {
  const [f, setF] = useState({ to: 'all', mobiles: '', title: '', body: '' });
  const [version, setVersion] = useState(0);
  const [run, note] = useAction();
  const send = () => {
    const to = f.to === 'all' ? 'all' : f.mobiles.split(/[\s,]+/).filter(Boolean);
    run(() => api('POST', '/messages', { body: { to, title: f.title, body: f.body } }), 'Sent').then((r) => { if (r) { setF({ ...f, title: '', body: '' }); setVersion((v) => v + 1); } });
  };
  return (
    <div className="a-grid2">
      {canWrite && (
        <div className="a-panel a-form">
          <h3>Send message</h3>
          <p className="muted">Messages go to the player's inbox (My → Messages) with an unread badge.</p>
          <select className="a-input" value={f.to} onChange={(e) => setF({ ...f, to: e.target.value })}><option value="all">All users</option><option value="list">Specific mobiles</option></select>
          {f.to === 'list' && <textarea className="a-input" rows={2} placeholder="Mobiles, comma or space separated" value={f.mobiles} onChange={(e) => setF({ ...f, mobiles: e.target.value })} />}
          <input className="a-input" placeholder="Title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
          <textarea className="a-input" rows={5} placeholder="Message" value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
          <button className="a-btn primary" onClick={send}>Send</button>
          {note}
        </div>
      )}
      <div className="a-panel">
        <h3>Sent messages</h3>
        <PagedTable path="/messages" version={version} cols={[
          { key: 'at', label: 'Time', render: (r) => dt(r.at), sort: 'at' }, { key: 'title', label: 'Title' },
          { key: 'audience', label: 'To', render: (r) => (r.audience === 'all' ? 'All users' : `${r.reach} users`) },
          { key: 'read', label: 'Read', render: (r) => `${r.read}/${r.reach}` },
          ...(canWrite ? [{ key: 'x', label: '', render: (r) => <ConfirmBtn className="a-btn sm danger" label="Delete" onConfirm={() => run(() => api('DELETE', `/messages/${r.id}`), 'Deleted').then(() => setVersion((v) => v + 1))} /> }] : []),
        ]} empty="No messages sent" />
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- notices

export function Notices({ canWrite }) {
  const [f, setF] = useState({ title: '', body: '', type: 'bell', start: '', end: '' });
  const { data: list, reload } = useLoad(() => api('GET', '/notices'), []);
  const [run, note] = useAction();
  const add = () => run(() => api('POST', '/notices', { body: { title: f.title, body: f.body, type: f.type, startAt: toMs(f.start), endAt: toMs(f.end) } }), 'Published')
    .then((r) => { if (r) { setF({ title: '', body: '', type: 'bell', start: '', end: '' }); reload(); } });
  return (
    <div className="a-grid2">
      {canWrite && (
        <div className="a-panel a-form">
          <h3>New notice</h3>
          <p className="muted">Bell notices appear under 🔔 on My. Popup notices open once for every player.</p>
          <select className="a-input" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}><option value="bell">Bell (inbox style)</option><option value="popup">Popup (shown once)</option></select>
          <div className="a-row"><label className="a-check">Start <input className="a-input" type="datetime-local" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></label><label className="a-check">End <input className="a-input" type="datetime-local" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} /></label></div>
          <input className="a-input" placeholder="Title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
          <textarea className="a-input" rows={5} placeholder="Message" value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
          <button className="a-btn primary" onClick={add}>Publish</button>
          {note}
        </div>
      )}
      <div className="a-panel">
        <h3>All notices</h3>
        {list?.length === 0 && <p className="muted">No notices.</p>}
        {list?.map((n) => (
          <div key={n.id} className="a-ticket">
            <p><b>{n.title}</b> · {n.type} · {dt(n.at)} · <Status s={n.active ? 'active' : 'hidden'} />{(n.startAt || n.endAt) && <span className="muted"> · {dt(n.startAt)} → {dt(n.endAt)}</span>}</p>
            <p>{n.body}</p>
            {canWrite && <div className="a-row">
              <button className="a-btn sm" onClick={() => run(() => api('PATCH', `/notices/${n.id}`, { body: { active: !n.active } }), 'Saved').then(reload)}>{n.active ? 'Hide' : 'Show'}</button>
              <ConfirmBtn className="a-btn sm danger" label="Delete" onConfirm={() => run(() => api('DELETE', `/notices/${n.id}`), 'Deleted').then(reload)} />
            </div>}
          </div>
        ))}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- admin accounts

export function Admins({ me, roles }) {
  const { data: list, reload } = useLoad(() => api('GET', '/admins'), []);
  const [f, setF] = useState({ username: '', password: '', role: 'support' });
  const [pw, setPw] = useState({});
  const [run, note] = useAction();
  const save = (a, body, msg) => run(() => api('PATCH', `/admins/${a.id}`, { body }), msg).then(reload);
  return (
    <div className="a-grid2">
      <div className="a-panel a-form">
        <h3>New admin</h3>
        <input className="a-input" placeholder="Username" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} autoCapitalize="none" />
        <input className="a-input" type="password" placeholder="Password (6+ characters)" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
        <select className="a-input" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{Object.entries(roles).map(([k, r]) => <option key={k} value={k}>{r.label}</option>)}</select>
        <button className="a-btn primary" onClick={() => run(() => api('POST', '/admins', { body: f }), (a) => `Created ${a.username}`).then((r) => { if (r) { setF({ username: '', password: '', role: 'support' }); reload(); } })}>Create admin</button>
        {note}
        <h3>Role permissions</h3>
        {Object.entries(roles).map(([k, r]) => <p key={k} className="muted"><b>{r.label}</b>: {r.sections.join(', ')}{r.write ? '' : ' (read-only)'}</p>)}
        <p className="muted">Changing an admin's role, status or password logs them out so the new rights apply at once.</p>
      </div>
      <div className="a-panel">
        <h3>Admin accounts</h3>
        {list?.map((a) => (
          <div key={a.id} className="a-ticket">
            <p><b>{a.username}</b> {a.id === me.id && <span className="a-badge online">you</span>} · <Status s={a.active ? 'active' : 'disabled'} /> · created {dt(a.createdAt)}</p>
            <div className="a-row">
              <select className="a-input" value={a.role} onChange={(e) => save(a, { role: e.target.value }, `Role → ${e.target.value}`)}>{Object.entries(roles).map(([k, r]) => <option key={k} value={k}>{r.label}</option>)}</select>
              <button className="a-btn" onClick={() => save(a, { active: !a.active }, a.active ? 'Disabled' : 'Enabled')}>{a.active ? 'Disable' : 'Enable'}</button>
              <input className="a-input small" type="password" placeholder="New password" value={pw[a.id] || ''} onChange={(e) => setPw({ ...pw, [a.id]: e.target.value })} />
              <button className="a-btn" onClick={() => save(a, { password: pw[a.id] || '' }, `Password updated for ${a.username}`).then(() => setPw({ ...pw, [a.id]: '' }))}>Set password</button>
              {a.id !== me.id && <ConfirmBtn className="a-btn sm danger" label="Delete" onConfirm={() => run(() => api('DELETE', `/admins/${a.id}`), 'Deleted').then(reload)} />}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
