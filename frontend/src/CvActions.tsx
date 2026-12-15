import { useCallback, useRef, useState } from 'react';
import { deleteCv, downloadCv, formatApiError, loadCvPool, updateCv } from './api';
import { useMenuDismiss } from './useMenuDismiss';
import type { CvLibraryItem } from './types';

export type CvNotice = { message: string; undo?: () => Promise<void> };

export function CvActions({ cv, busy, onCategory, onAction, onDialog }: {
  cv: CvLibraryItem; busy: boolean; onCategory: (cv: CvLibraryItem) => void;
  onAction: (action: () => Promise<void>, notice?: CvNotice) => void;
  onDialog: (kind: 'rename' | 'delete', cv: CvLibraryItem) => void;
}) {
  const [open, setOpen] = useState(false); const [up, setUp] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null); const popup = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useMenuDismiss(open, close, trigger, popup);
  const choose = (action: () => void) => { close(); action(); };
  const archive = () => {
    const wasPrimary = cv.is_primary;
    onAction(async () => { await updateCv(cv.id, { status: 'archived' }); }, {
      message: wasPrimary ? `${cv.category || 'Category'} has no primary CV now.` : 'CV archived',
      undo: async () => {
        const free = wasPrimary && !(await loadCvPool()).find(group => group.category === cv.category)?.primary_cv;
        await updateCv(cv.id, { status: 'active', ...(free ? { is_primary: true } : {}) });
      },
    });
  };
  return <div className="cv-actions" onClick={event => event.stopPropagation()}>
    <button ref={trigger} className="button button--quiet" disabled={busy} aria-label={`More actions for ${cv.label || cv.name}`} aria-haspopup="menu" aria-expanded={open} onClick={() => { if (trigger.current) setUp(window.innerHeight - trigger.current.getBoundingClientRect().bottom < 280); setOpen(!open); }}>More</button>
    {open && <div ref={popup} role="menu" className={`cv-actions__menu${up ? ' cv-actions__menu--up' : ''}`}>
      <button role="menuitem" onClick={() => choose(() => onDialog('rename', cv))}>Rename</button>
      <button role="menuitem" onClick={() => choose(() => onCategory(cv))}>Change category</button>
      <button role="menuitem" disabled={cv.is_primary || cv.status === 'archived'} onClick={() => choose(() => onAction(async () => { await updateCv(cv.id, { is_primary: true }); }, { message: 'Primary CV changed' }))}>Set as primary</button>
      <button role="menuitem" onClick={() => choose(() => onAction(() => downloadCv(cv.id)))}>Download original</button>
      <button role="menuitem" onClick={() => choose(cv.status === 'archived' ? () => onAction(async () => { await updateCv(cv.id, { status: 'active' }); }, { message: 'CV restored' }) : archive)}>{cv.status === 'archived' ? 'Restore' : 'Archive'}</button>
      <button role="menuitem" className="cv-actions__danger" onClick={() => choose(() => onDialog('delete', cv))}>Delete</button>
    </div>}
  </div>;
}

export function CvActionDialog({ kind, cv, onClose, onSaved, onArchive }: { kind: 'rename' | 'delete'; cv: CvLibraryItem; onClose: () => void; onSaved: (message: string) => void; onArchive: () => void }) {
  const [label, setLabel] = useState(cv.label || cv.name); const [error, setError] = useState(''); const [conflict, setConflict] = useState(false); const [busy, setBusy] = useState(false); const lock = useRef(false);
  async function submit() {
    if (lock.current) return; lock.current = true; setBusy(true); setError('');
    try { if (kind === 'rename') await updateCv(cv.id, { label }); else await deleteCv(cv.id); onSaved(kind === 'rename' ? 'CV updated' : 'CV deleted'); }
    catch (reason) { setError(formatApiError(reason)); setConflict((reason as { status?: number })?.status === 409); }
    finally { lock.current = false; setBusy(false); }
  }
  return <div className="overlay-backdrop"><section className="overlay-card" role="dialog" aria-modal="true" aria-labelledby="cv-action-title"><h2 id="cv-action-title">{kind === 'rename' ? 'Rename CV' : 'Delete this CV?'}</h2><form onSubmit={event => { event.preventDefault(); void submit(); }}>
    {kind === 'rename' ? <label>Label<input autoFocus value={label} required onChange={event => setLabel(event.target.value)} /></label> : <p>This cannot be undone.</p>}
    {error && <p role="alert" className="inline-error">{error}</p>}
    <div className="card-actions"><button className={`button ${kind === 'delete' ? 'button--danger' : 'button--primary'}`} disabled={busy}>{kind === 'delete' ? 'Delete' : 'Save'}</button><button type="button" className="button" disabled={busy} onClick={onClose}>Cancel</button>{conflict && <button type="button" className="button" disabled={busy} onClick={onArchive}>Archive instead</button>}</div>
  </form></section></div>;
}
