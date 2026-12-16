import type { CvLibraryItem } from './types';
import { useCategories, categoryLabel } from './useCategories';
import { CvActions, type CvNotice } from './CvActions';

export function CvTable({ cvs, onOpen, onSetCategory, busy, onAction, onDialog }: {
  cvs: CvLibraryItem[]; onOpen: (id: number) => void; onSetCategory: (cv: CvLibraryItem) => void;
  busy: boolean; onAction: (action: () => Promise<void>, notice?: CvNotice) => void;
  onDialog: (kind: 'rename' | 'delete', cv: CvLibraryItem) => void;
}) {
  const { categories } = useCategories();
  const rank = (cv: CvLibraryItem) => cv.status === 'archived' ? 10000 : cv.category ? Math.max(0, categories.findIndex(category => category.name === cv.category)) : 9999;
  const sorted = [...cvs].sort((a, b) => rank(a) - rank(b) || Number(Boolean(b.is_primary)) - Number(Boolean(a.is_primary)) || (a.label || a.name).localeCompare(b.label || b.name));
  return <div className="cv-table-wrap"><table className="cv-table"><thead><tr><th>CV</th><th>Category</th><th>Format</th><th>Updated</th><th>Best match for</th><th>Status</th><th>More</th></tr></thead><tbody>{sorted.map(cv => <tr key={cv.id} className={cv.status === 'archived' ? 'cv-row--archived' : undefined} onClick={() => onOpen(cv.id)}>
    <td><a className="row-link" href={`/cv-library/${cv.id}`} onClick={event => event.stopPropagation()}><strong>{cv.label || cv.name}</strong><span>{cv.original_file_name || cv.source_filename || 'DOCX'}</span></a>{Boolean(cv.is_primary) && <small className="primary-chip">Primary</small>}</td>
    <td>{cv.category ? (categories.find(c => c.name === cv.category)?.status === 'archived' ? <>{cv.category} <small className="muted">(archived)</small></> : cv.category) : <><span className="muted">Not set</span> <button className="plain-link" onClick={event => { event.stopPropagation(); onSetCategory(cv); }}>Set category</button></>}</td><td>DOCX</td>
    <td>{cv.updated_at ? new Date(`${cv.updated_at.slice(0, 10)}T00:00:00`).toLocaleDateString('en-AU', { day: 'numeric', month: 'short' }) : '—'}</td>
    <td>{cv.best_match_job_count ? `${cv.best_match_job_count} jobs` : <span className="muted">—</span>}</td><td><span className="status-chip">{cv.status === 'archived' ? 'Archived' : cv.parse_status === 'needs_attention' ? 'Needs attention' : 'Ready'}</span></td>
    <td><CvActions cv={cv} busy={busy} onCategory={onSetCategory} onAction={onAction} onDialog={onDialog} /></td>
  </tr>)}</tbody></table></div>;
}
