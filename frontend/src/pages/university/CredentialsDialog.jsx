import { useState } from 'react';
import { Modal, btnPrimary, btnGhost } from '../../components/gov/ui';

/** Shows sign-in details once, right after an account is created. */
export default function CredentialsDialog({ title = 'Account created', rows, note, onClose }) {
  const [copied, setCopied] = useState(false);
  const text = rows.map((r) => `${r.label}: ${r.value}`).join('\n');
  return (
    <Modal title={title} onClose={onClose}>
      <p className="mb-3 text-sm text-slate-600">{note || 'Share these sign-in details securely. The password is shown only once.'}</p>
      <div className="rounded-2xl bg-[#F6F6FB] p-4 font-mono text-xs leading-6">
        {rows.map((r) => <div key={r.label}><span className="text-slate-400">{r.label}</span> <b className="break-all">{r.value}</b></div>)}
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <button type="button" className={btnGhost} onClick={() => { navigator.clipboard?.writeText(text); setCopied(true); }}>{copied ? 'Copied' : 'Copy'}</button>
        <button type="button" className={btnPrimary} onClick={onClose}>Done</button>
      </div>
    </Modal>
  );
}
