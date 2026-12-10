import { useState } from 'react';
import { useApp } from '../context/AppState.jsx';
import { PageBar, Empty } from '../components/Ui.jsx';

export default function Inbox() {
  const { inbox, readMessage, user } = useApp();
  const [open, setOpen] = useState(null);
  const list = [...inbox].sort((a, b) => b.at - a.at);
  return (
    <div className="p-page">
      <PageBar title="Messages" />
      <div className="p-card">
        {list.length === 0 && <Empty />}
        {list.map((m) => {
          const unread = !(m.readBy || []).includes(user.mobile);
          return (
            <div key={m.id} className={`msg ${unread ? 'unread' : ''}`} onClick={() => { setOpen(open === m.id ? null : m.id); if (unread) readMessage(m.id); }}>
              <div className="o-top"><b className="grow">{m.title}</b><span className="muted">{new Date(m.at).toLocaleString('en-IN')}</span></div>
              <p className={open === m.id ? 'msg-body' : 'msg-body clip'}>{m.body}</p>
            </div>
          );
        })}
      </div>
    </div>
  );
}
