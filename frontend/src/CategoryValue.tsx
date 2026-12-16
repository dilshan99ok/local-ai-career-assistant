import { useCategories } from './useCategories';
export function CategoryValue({ value }: { value?: string | null }) {
  const { categories } = useCategories();
  return <>{value || 'Not set'}{categories.some(c => c.name === value && c.status === 'archived') && <> <small className="muted">(archived)</small></>}</>;
}
