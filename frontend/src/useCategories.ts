import { useEffect, useSyncExternalStore } from 'react';
import { categoryRequest } from './categoryRequest';

export type Category = { id: number; name: string; is_builtin: boolean | number; status: 'active' | 'archived'; sort_order: number; job_count: number; cv_count: number };
type Snapshot = { categories: Category[]; loading: boolean; error: unknown };
let snapshot: Snapshot = { categories: [], loading: true, error: null };
let pending: Promise<void> | null = null;
const listeners = new Set<() => void>();
const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
const publish = (next: Snapshot) => { snapshot = next; listeners.forEach(listener => listener()); };
export function refreshCategories() {
  if (pending) return pending;
  publish({ ...snapshot, loading: true, error: null });
  pending = categoryRequest<Category[]>('/api/categories?include_archived=true').then(categories => {
    if (!Array.isArray(categories)) throw new Error('Categories could not be loaded.');
    publish({ categories, loading: false, error: null });
  }).catch(error => publish({ ...snapshot, loading: false, error })).finally(() => { pending = null; });
  return pending;
}
export function useCategories() {
  const value = useSyncExternalStore(subscribe, () => snapshot);
  useEffect(() => { if (snapshot.loading && !pending) void refreshCategories(); }, []);
  return { ...value, refresh: refreshCategories };
}
export async function changeCategory(method: 'POST' | 'PATCH' | 'DELETE', id?: number, body?: { name?: string; status?: string }) {
  const result = await categoryRequest<Category | undefined>(`/api/categories${id === undefined ? '' : `/${id}`}`, { method, ...(body ? { body: JSON.stringify(body) } : {}) });
  if (pending) await pending;
  await refreshCategories();
  return result;
}
export function categoryOptions(categories: Category[], current = '') {
  return categories.filter(category => category.status === 'active' || category.name === current);
}
export function categoryLabel(category: Category) { return category.name + (category.status === 'archived' ? ' (archived)' : ''); }

export function resetCategoriesForTests() { snapshot = { categories: [], loading: true, error: null }; pending = null; }
