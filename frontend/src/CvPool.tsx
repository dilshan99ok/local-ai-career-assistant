export const categoryColor = (index: number) => ['#6255df','#0c9382','#ce7618','#457adc','#a657c4','#74839f'][index % 6] || '#74839f';
import type { CvPoolItem } from './types';
import { useCategories } from './useCategories';

export const countLabel = (count: number, noun: string) => `${count} ${noun}${count === 1 ? '' : 's'}`;

export function CvPool({ items, category, onSelect, onAdd }: { items: CvPoolItem[]; category: string; onSelect: (category: string) => void; onAdd: (category: string) => void }) {
  const { categories } = useCategories();
  return <section className="library-folders" aria-label="CV pool">{categories.filter(c => c.status === 'active' || items.some(i => i.category === c.name && i.active_cv_count > 0)).map(c => { const name = c.name;
    const item = items.find(group => group.category === name);
    if (!item) return null;
    return <div key={name} className={`library-folder ${item.job_count > 0 && !item.active_cv_count ? 'library-folder--warning' : ''}`}>
      <button className="cv-pool-select" aria-pressed={category === name} onClick={() => onSelect(name)}>
        <i style={{background:categoryColor(categories.indexOf(c))}}/><span className="eyebrow">{name}</span>{c.status === 'archived' && <small className="muted">Archived</small>}{item.primary_cv ? <span className="library-hidden">{item.primary_cv.label}</span> : null}
        <span className="muted">{!item.active_cv_count && item.job_count > 0 ? `${countLabel(item.job_count, 'job')}, no CV yet` : `${countLabel(item.active_cv_count, 'CV')}, ${countLabel(item.job_count, 'job')}`}</span>
      </button>
      {!item.active_cv_count && c.status === 'active' && <button aria-label="Add CV" title={`Add CV to ${name}`} className="library-plus" onClick={() => onAdd(name)}>+</button>}
    </div>;
  })}</section>;
}
