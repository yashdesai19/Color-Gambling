import { useState } from 'react';
import { useApp } from '../context/AppState.jsx';
import { PageBar, TealTabs, Dialog, Empty, usePaged, MenuIcon } from '../components/Ui.jsx';
import { SETTINGS } from '../lib/game.js';

export default function Promotion() {
  const { user, myInvites } = useApp();
  const invites = myInvites();
  const bonus = SETTINGS.inviteBonus;
  const [lvl, setLvl] = useState('1');
  const [rules, setRules] = useState(false);
  const [copied, setCopied] = useState(false);
  const code = user.mobile.slice(-6);
  const link = `${window.location.href.split('#')[0]}#/register?r_code=${code}`;
  const { rows, footer } = usePaged(lvl === '1' ? invites : []);
  async function copy() {
    try { await navigator.clipboard.writeText(link); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { /* blocked */ }
  }
  return (
    <div className="p-page white">
      <PageBar title="Promotion" right={MenuIcon} onRight={() => setRules(true)} />
      <h2 className="pr-bonus">Bonus: {invites.length * bonus} coins</h2>
      <div className="pr-stats">
        <div><p>Total People</p><b>{invites.length}</b></div>
        <div><p>Contribution</p><b>{invites.length * bonus}</b></div>
      </div>
      <div className="pr-field"><label>My Promotion Code</label><p>{code}</p></div>
      <div className="pr-field"><label>My Promotion Link</label><p className="break">{link}</p></div>
      <div className="center"><button className="w-btn grey wide" onClick={copy}>{copied ? 'Copied!' : 'Copy Link'}</button></div>
      <TealTabs tabs={[{ value: '1', label: `Level 1（${invites.length}）` }, { value: '2', label: 'Level 2（0）' }, { value: '3', label: 'Level 3（0）' }]} value={lvl} onChange={setLvl} />
      <table className="w-table">
        <thead><tr><th>ID</th><th>Phone</th><th>Reward</th><th>Joined</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.id}><td>{r.id}</td><td>{r.phone}</td><td>{bonus}</td><td>{new Date(r.at).toLocaleDateString('en-IN')}</td></tr>)}</tbody>
      </table>
      {rows.length === 0 && <Empty />}
      {footer}
      {rules && (
        <Dialog title="Notice" onClose={() => setRules(false)} actions={[{ label: 'CLOSE', onClick: () => setRules(false) }]}>
          <p>Share your promotion link. When a friend registers with your code, you both receive {bonus} free coins.</p>
          <p>Coins are virtual, have no cash value and cannot be withdrawn.</p>
        </Dialog>
      )}
    </div>
  );
}
