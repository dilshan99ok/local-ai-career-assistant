import { useCallback, useEffect, useRef, useState } from 'react';
import { formatApiError } from './api';
import { changeCategory, useCategories, type Category } from './useCategories';
import { useMenuDismiss } from './useMenuDismiss';
import type { CvNotice } from './CvActions';

function CategoryMenu({ item, onRename, onChange }: { item: Category; onRename: () => void; onChange: (method: 'PATCH' | 'DELETE', status?: string) => void }) {
  const [open, setOpen] = useState(false); const trigger = useRef<HTMLButtonElement>(null); const popup = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []); useMenuDismiss(open, close, trigger, popup);
  const used = item.job_count + item.cv_count > 0;
  const choose = (action: () => void) => { close(); action(); };
  return <div className="cv-actions"><button className="button" ref={trigger} aria-label={`Actions for ${item.name}`} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>More</button>{open && <div className="cv-actions__menu" role="menu" ref={popup}>
    {!item.is_builtin && <button role="menuitem" onClick={() => choose(onRename)}>Rename</button>}
    <button role="menuitem" onClick={() => choose(() => onChange('PATCH', item.status === 'active' ? 'archived' : 'active'))}>{item.status === 'active' ? 'Archive' : 'Restore'}</button>
    {!item.is_builtin && <button role="menuitem" disabled={used} title={used ? 'Archive it instead' : undefined} onClick={() => choose(() => onChange('DELETE'))}>Delete</button>}
  </div>}</div>;
}

export function ManageCategoriesDialog({ onClose, onNotice }: { onClose: () => void; onNotice: (notice: CvNotice) => void }) {
  const { categories, loading, error, refresh } = useCategories(); const [name, setName] = useState(''); const [rename, setRename] = useState<Category | null>(null); const [newName, setNewName] = useState(''); const [failure, setFailure] = useState(''); const [busy, setBusy] = useState(false); const [archived, setArchived] = useState(false);
  const dialog = useRef<HTMLElement>(null);
  useEffect(() => { const opener = document.activeElement as HTMLElement; dialog.current?.focus(); const previous = document.body.style.overflow; document.body.style.overflow = 'hidden'; return () => { document.body.style.overflow = previous; opener?.focus(); }; }, []);
  async function run(method: 'POST' | 'PATCH' | 'DELETE', item?: Category, body?: { name?: string; status?: string }, message = '') {
    if (busy) return; setBusy(true); setFailure('');
    try { await changeCategory(method, item?.id, body); onNotice({ message, ...(message === 'Category archived' && item ? { undo: async () => { await changeCategory('PATCH', item.id, { status: 'active' }); } } : {}) }); if (method === 'POST') setName(''); if (rename) setRename(null); }
    catch (reason) { setFailure(formatApiError(reason)); } finally { setBusy(false); }
  }
  const row = (item: Category) => <div className="category-row" key={item.id}><strong>{item.name}</strong><span className="muted">{item.is_builtin ? 'Built in' : 'Custom'}</span><span className="muted">{item.job_count} jobs, {item.cv_count} CVs</span><CategoryMenu item={item} onRename={() => { setRename(item); setNewName(item.name); setFailure(''); }} onChange={(method, status) => void run(method, item, status ? { status } : undefined, method === 'DELETE' ? 'Category deleted' : status === 'active' ? 'Category restored' : 'Category archived')} /></div>;
  return <div className="add-job-backdrop" onMouseDown={event => { if (event.target === event.currentTarget && !busy) onClose(); }}><section ref={dialog} className="add-job-dialog" role="dialog" aria-modal="true" aria-labelledby="manage-categories-title" tabIndex={-1} onKeyDown={event => {
    if (event.key === 'Escape' && !busy) { if (rename) setRename(null); else onClose(); }
    if (event.key === 'Tab') { const nodes = dialog.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), [tabindex="0"]'); if (!nodes?.length) return; if (event.shiftKey && document.activeElement === nodes[0]) { event.preventDefault(); nodes[nodes.length - 1].focus(); } else if (!event.shiftKey && document.activeElement === nodes[nodes.length - 1]) { event.preventDefault(); nodes[0].focus(); } }
  }}><div className="add-job-dialog__header"><h2 id="manage-categories-title">Manage categories</h2><button className="button" disabled={busy} onClick={onClose}>Close</button></div><div className="add-job-dialog__body">
    <p className="muted">Auto detect only suggests the built in categories. Categories you add are set by hand.</p>
    {loading && <p role="status">Loading categories…</p>}{Boolean(error) && <p role="alert">{formatApiError(error)} <button onClick={() => void refresh()}>Retry</button></p>}
    {categories.filter(item => item.status === 'active').map(row)}
    <button className="button" aria-expanded={archived} onClick={() => setArchived(!archived)}>Archived</button>{archived && categories.filter(item => item.status === 'archived').map(row)}
    {rename && <form onSubmit={event => { event.preventDefault(); void run('PATCH', rename, { name: newName }, 'Category renamed'); }}><p>Rename will update {rename.job_count} jobs and {rename.cv_count} CVs.</p><label>Category name<input className="form-control" value={newName} maxLength={40} onChange={event => setNewName(event.target.value)} /></label><button disabled={busy}>Save name</button><button type="button" disabled={busy} onClick={() => setRename(null)}>Cancel</button></form>}
    <form onSubmit={event => { event.preventDefault(); void run('POST', undefined, { name }, 'Category added'); }}><h3>Add a category</h3><label>New category<input className="form-control" value={name} maxLength={40} onChange={event => setName(event.target.value)} /></label><small className="muted">{name.length}/40</small><button className="button" disabled={busy || !name.trim()}>Add</button></form>
    {failure && <p role="alert" className="inline-error">{failure}</p>}
  </div></section></div>;
}
