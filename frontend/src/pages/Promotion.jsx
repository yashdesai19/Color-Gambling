import { useState } from 'react';
import { useApp } from '../context/AppState.jsx';
import { PageBar, Dialog, Empty, usePaged, MenuIcon } from '../components/Ui.jsx';
import { SETTINGS } from '../lib/game.js';

export default function Promotion() {
  const { myInvites, inviteCode: code, inviteCount } = useApp();
  const invites = myInvites();
  const bonus = SETTINGS.inviteBonus;
  const [rules, setRules] = useState(false);
  const [copied, setCopied] = useState(false);
  const link = `${window.location.href.split('#')[0]}#/register?r_code=${code}`;
  const { rows, footer } = usePaged(invites);
  async function copy() {
    try { await navigator.clipboard.writeText(link); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { /* blocked */ }
  }
  return (
    <div className="p-page white">
      <PageBar title="Promotion" right={MenuIcon} onRight={() => setRules(true)} />
      <h2 className="pr-bonus">Bonus: {inviteCount * bonus} coins</h2>
      <div className="pr-stats">
        <div><p>Total People</p><b>{inviteCount}</b></div>
        <div><p>Coins earned</p><b>{inviteCount * bonus}</b></div>
      </div>
      <div className="pr-field"><label>My Promotion Code</label><p>{code}</p></div>
      <div className="pr-field"><label>My Promotion Link</label><p className="break">{link}</p></div>
      <div className="center"><button className="w-btn grey wide" onClick={copy}>{copied ? 'Copied!' : 'Copy Link'}</button></div>
      {/* One level only: friends who registered with my code. No multi-level commission (project rule). */}
      <h3 className="pr-list-title">My invited friends（{inviteCount}）</h3>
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
