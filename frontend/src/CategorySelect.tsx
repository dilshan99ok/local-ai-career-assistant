import { useState } from 'react';
import { formatApiError } from './api';
import { categoryLabel, categoryOptions, changeCategory, useCategories } from './useCategories';

export function CategorySelect({ label, value, onChange, placeholder = 'Not set', required = false }: { label: string; value: string; onChange: (value: string) => void; placeholder?: string; required?: boolean }) {
  const { categories, loading, error, refresh } = useCategories();
  const [adding, setAdding] = useState(false); const [name, setName] = useState(''); const [failure, setFailure] = useState(''); const [busy, setBusy] = useState(false);
  async function add() {
    if (busy || !name.trim()) return;
    setBusy(true); setFailure('');
    try { const created = await changeCategory('POST', undefined, { name }); if (created) onChange(created.name); setAdding(false); setName(''); }
    catch (reason) { setFailure(formatApiError(reason)); } finally { setBusy(false); }
  }
  return <div className="category-control"><label>{label}<select className="form-control" value={adding ? '__new' : value} required={required} onChange={event => { if (event.target.value === '__new') setAdding(true); else onChange(event.target.value); }}>
    <option value="">{placeholder}</option>{categoryOptions(categories, value).map(item => <option key={item.id} value={item.name}>{categoryLabel(item)}</option>)}<option value="__new">New category…</option>
  </select></label>{loading && <small role="status">Loading categories…</small>}{error ? <div role="alert">{formatApiError(error)} <button type="button" onClick={() => void refresh()}>Retry</button></div> : null}
    {adding && <div className="category-inline" onKeyDown={event => { if (event.key === 'Escape') { event.stopPropagation(); setAdding(false); setFailure(''); } }}><label>New category<input className="form-control" maxLength={40} value={name} onChange={event => setName(event.target.value)} /></label><button type="button" disabled={busy || !name.trim()} onClick={() => void add()}>Add</button><button type="button" disabled={busy} onClick={() => { setAdding(false); setFailure(''); }}>Cancel</button>{failure && <p role="alert">{failure}</p>}</div>}
  </div>;
}
