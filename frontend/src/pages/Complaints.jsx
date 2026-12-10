import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppState.jsx';
import { PageBar, TealTabs, Empty, usePaged, PlusIcon, UField } from '../components/Ui.jsx';

export default function Complaints() {
  const { complaints } = useApp();
  const nav = useNavigate();
  const [tab, setTab] = useState('wait');
  const { rows, footer } = usePaged(complaints.filter((c) => c.status === tab));
  return (
    <div className="p-page">
      <PageBar title="Complaints & Suggestions" right={PlusIcon} onRight={() => nav('/addcomplaints')} />
      <TealTabs tabs={[{ value: 'completed', label: 'COMPLETED' }, { value: 'wait', label: 'WAIT' }]} value={tab} onChange={setTab} />
      <div className="p-card">
        {rows.length === 0 && <Empty />}
        {rows.map((c) => (
          <div key={c.id} className="o-item">
            <div className="o-top"><b className="grow">{c.type}</b><span className="muted">{new Date(c.createdAt).toLocaleString('en-IN')}</span></div>
            <p className="muted">{c.outId && `Order: ${c.outId} · `}{c.description}</p>
            {c.reply && <p className="reply">Support: {c.reply}</p>}
          </div>
        ))}
        {footer}
      </div>
    </div>
  );
}

export function AddComplaint() {
  const { addComplaint, content } = useApp();
  const nav = useNavigate();
  const [f, setF] = useState({ type: 'Suggestion', outId: '', whatsapp: '', description: '' });
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  async function submit() {
    if (busy) return;
    if (f.description.trim().length < 5) return setErr('Please describe the issue');
    setBusy(true);
    const error = await addComplaint(f);
    setBusy(false);
    if (error) return setErr(error);
    nav('/complaints');
  }
  return (
    <div className="p-page">
      <PageBar title="Add Complaints & Suggestion" />
      <div className="u-form">
        <UField label="Type" as="select" value={f.type} onChange={set('type')}>{['Suggestion', 'Order issue', 'Account issue', 'Other'].map((t) => <option key={t}>{t}</option>)}</UField>
        <UField label="Out Id (order period)" value={f.outId} onChange={set('outId')} />
        <UField label="WhatsApp" inputMode="numeric" value={f.whatsapp} onChange={set('whatsapp')} />
        <UField label="Description" as="textarea" value={f.description} onChange={set('description')} />
        <p className="muted">{content.support}</p>
        {err && <p className="error">{err}</p>}
        <button className="ref-submit" onClick={submit} disabled={busy}>Continue</button>
      </div>
    </div>
  );
}
