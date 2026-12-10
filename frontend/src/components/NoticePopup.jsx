import { useApp } from '../context/AppState.jsx';
import { Dialog } from './Ui.jsx';

// Shows each active "popup" notice once per player
export default function NoticePopup() {
  const { popup, seeNotice } = useApp();
  if (!popup) return null;
  return (
    <Dialog title={popup.title} onClose={() => seeNotice(popup.id)} actions={[{ label: 'OK', onClick: () => seeNotice(popup.id) }]}>
      <p style={{ whiteSpace: 'pre-wrap' }}>{popup.body}</p>
    </Dialog>
  );
}
