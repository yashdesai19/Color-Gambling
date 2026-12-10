import { useState } from 'react';
import { useApp } from '../context/AppState.jsx';
import { PageBar, TealTabs, Empty, usePaged } from '../components/Ui.jsx';
import { ALL_ROOMS, fmt, selectionBg, selectionLabel, FEE } from '../lib/game.js';

const TABS = [{ value: 'all', label: 'ALL' }, { value: 'pending', label: 'PENDING' }, { value: 'won', label: 'WIN' }, { value: 'lost', label: 'LOSE' }, { value: 'void', label: 'REFUND' }];

export default function Orders() {
  const { bets } = useApp();
  const [tab, setTab] = useState('all');
  const list = tab === 'all' ? bets : bets.filter((b) => b.status === tab);
  const { rows, footer } = usePaged(list);
  const roomName = (id) => ALL_ROOMS.find((r) => r.id === id)?.name || id;
  return (
    <div className="p-page">
      <PageBar title="Orders" />
      <TealTabs tabs={TABS} value={tab} onChange={setTab} />
      <div className="p-card">
        {rows.length === 0 && <Empty />}
        {rows.map((b) => (
          <div key={b.id} className="o-item">
            <div className="o-top">
              <span className="pill" style={{ background: selectionBg(b.selection) }}>{selectionLabel(b.selection)}</span>
              <span className="grow">{roomName(b.room)} · {b.period}</span>
              <span className={`status ${b.status}`}>{b.status === 'pending' ? 'Pending' : b.status === 'won' ? 'Success' : b.status === 'void' ? 'Refunded' : 'Fail'}</span>
            </div>
            <div className="o-grid">
              <span>Contract Money</span><b>{fmt(b.amount)}</b>
              <span>Delivery</span><b>{fmt(b.amount * (1 - FEE))}</b>
              <span>Fee</span><b>{fmt(b.amount * FEE)}</b>
              <span>Open Result</span><b>{b.result ?? '—'}</b>
              <span>Amount</span><b className={b.status === 'won' ? 'pos' : b.status === 'lost' ? 'neg' : ''}>{b.status === 'won' ? `+${fmt(b.payout)}` : b.status === 'lost' ? `-${fmt(b.amount)}` : b.status === 'void' ? `+${fmt(b.amount)} refund` : '—'}</b>
              <span>Create Time</span><b>{new Date(b.createdAt).toLocaleString('en-IN')}</b>
            </div>
          </div>
        ))}
        {footer}
      </div>
    </div>
  );
}
