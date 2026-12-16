import { Icon } from './DashboardArt';
import type { CvPoolItem } from './types';
import { useCategories } from './useCategories';

export const countLabel = (count: number, noun: string) => `${count} ${noun}${count === 1 ? '' : 's'}`;

export function CvPool({ items, category, onSelect, onAdd }: { items: CvPoolItem[]; category: string; onSelect: (category: string) => void; onAdd: (category: string) => void }) {
  const { categories } = useCategories();
  return <section className="cv-pool-grid" aria-label="CV pool">{categories.filter(c => c.status === 'active' || items.some(i => i.category === c.name && i.active_cv_count > 0)).map(c => { const name = c.name;
    const item = items.find(group => group.category === name);
    if (!item) return null;
    return <div key={name} className={`cv-pool-card ${item.job_count > 0 && !item.primary_cv ? 'cv-pool-card--warning' : ''}`}>
      <button className="cv-pool-select" aria-pressed={category === name} onClick={() => onSelect(name)}>
        <Icon name="Folder"/><span className="eyebrow">{name}</span>{c.status === 'archived' && <small className="muted">Archived</small>}<strong>{item.primary_cv?.label || 'No CV yet'}</strong>
        <span className="muted">{!item.primary_cv && item.job_count > 0 ? `${countLabel(item.job_count, 'job')}, no CV yet` : `${countLabel(item.active_cv_count, 'CV')}, ${countLabel(item.job_count, 'job')}`}</span>
      </button>
      {!item.primary_cv && c.status === 'active' && <button className="button cv-pool-add" onClick={() => onAdd(name)}>Add CV</button>}
    </div>;
  })}</section>;
}
