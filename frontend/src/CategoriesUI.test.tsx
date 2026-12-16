import { cleanup, fireEvent, render, screen, within, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { CvLibraryPage } from './CvLibraryPage';
import { JobsPage } from './Dashboard';
import { JobDetailsForm } from './JobDetailsForm';
import { resetCategoriesForTests } from './useCategories';


const mock = vi.hoisted(() => ({ request: vi.fn() }));
vi.mock('./categoryRequest', () => ({ categoryRequest: mock.request }));
const builtins = ['IT Support', 'Infrastructure and Systems', 'Networking', 'Cloud', 'Cybersecurity', 'Other'];
let categories: any[];
function setup() {
  categories = [...builtins, 'Custom Name', 'Old Name'].map((name, id) => ({ id: id + 1, name, is_builtin: id < 6, status: id === 7 ? 'archived' : 'active', sort_order: id, job_count: id === 7 ? 1 : 0, cv_count: id === 7 ? 1 : 0 }));
  mock.request.mockImplementation(async (url: string, init?: RequestInit) => {
    const method = init?.method;
    if (!method) return categories.map(c => ({ ...c }));
    const body = init?.body ? JSON.parse(String(init.body)) : {};
    if (method === 'POST') {
      if (['Duplicate', 'None', 'x'.repeat(40)].includes(body.name)) throw new Error('Invalid category');
      const item = { id: categories.length + 1, name: body.name, status: 'active', is_builtin: false, job_count: 0, cv_count: 0 }; categories.push(item); return item;
    }
    const id = Number(url.split('/').pop()); const item = categories.find(c => c.id === id);
    if (method === 'DELETE') { categories = categories.filter(c => c.id !== id); return; }
    Object.assign(item, body); return item;
  });
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (String(url).includes('/pool')) return new Response(JSON.stringify(categories.map(c => ({ category: c.name, primary_cv: null, active_cv_count: c.cv_count, job_count: c.job_count }))));
    return new Response(JSON.stringify([]));
  }));
}
afterEach(() => { cleanup(); resetCategoriesForTests(); vi.unstubAllGlobals(); mock.request.mockReset(); window.history.replaceState({}, '', '/'); });
async function page(query = '') { setup(); window.history.replaceState({}, '', '/cv-library' + query); render(<CvLibraryPage />); await screen.findByRole('button', { name: /Custom Name/ }); }
async function manage() { await page(); fireEvent.click(screen.getByText('Manage categories')); return screen.getByRole('dialog'); }
function menu(dialog: HTMLElement, name: string, action: string) { fireEvent.click(within(dialog).getByLabelText(`Actions for ${name}`)); fireEvent.click(within(dialog).getByRole('menuitem', { name: action })); }
function form() { return render(<JobDetailsForm values={{ title: 'Role', company: 'Company', location: '', state_territory: '', work_mode: 'Unknown', field: 'Old Name' }} options={{ states: [], work_arrangements: [], fields: [] }} onChange={vi.fn()} onSubmit={vi.fn()} />); }

it('shows custom categories after built-ins in the pool', async () => { await page(); const pool = screen.getByRole('region', { name: 'CV pool' }); fireEvent.click(within(pool).getByRole('button', { name: /Custom Name/ })); expect(screen.getByText('Showing Custom Name')).toBeVisible(); expect(within(pool).getByRole('button', { name: /Custom Name/ }).getAttribute('aria-pressed')).toBe('true'); });
it('preselects a custom pool category in Add CV', async () => { await page(); const card = screen.getByRole('button', { name: /Custom Name/ }).parentElement!; fireEvent.click(within(card).getByRole('button', {name:'Add CV'})); expect(within(screen.getByRole('dialog')).getByLabelText('Category')).toHaveValue('Custom Name'); });
it('creates and selects a category from Add CV', async () => { await page(); fireEvent.click(screen.getAllByRole('button', { name: 'Add CV' })[0]); const dialog = screen.getByRole('dialog'); fireEvent.change(within(dialog).getByLabelText('Category'), { target: { value: '__new' } }); fireEvent.change(within(dialog).getByLabelText('New category'), { target: { value: 'New Area' } }); fireEvent.click(within(dialog).getByText('Add')); await waitFor(() => expect(within(dialog).getByLabelText('Category')).toHaveValue('New Area')); });
it('creates and selects a field in Edit details', async () => { setup(); const onChange = vi.fn(); render(<JobDetailsForm values={{ title: 'Role', company: 'Company', location: '', state_territory: '', work_mode: 'Unknown', field: '' }} options={{ states: [], work_arrangements: [], fields: [] }} onChange={onChange} onSubmit={vi.fn()} />); await screen.findByRole('option', { name: 'Custom Name' }); fireEvent.change(screen.getByLabelText('Field'), { target: { value: '__new' } }); fireEvent.change(screen.getByLabelText('New category'), { target: { value: 'New Area' } }); fireEvent.click(screen.getByText('Add')); await waitFor(() => expect(onChange).toHaveBeenCalledWith('field', 'New Area')); });
it('adds a category in management', async () => { const d = await manage(); fireEvent.change(within(d).getByLabelText('New category'), { target: { value: 'New Area' } }); fireEvent.click(within(d).getByText('Add')); await within(d).findByText('New Area'); expect(screen.getByRole('status')).toHaveTextContent('Category added'); });
it.each(['Duplicate', 'None', 'x'.repeat(40)])('shows a server rejection for %s in management', async name => { const d = await manage(); fireEvent.change(within(d).getByLabelText('New category'), { target: { value: name } }); fireEvent.click(within(d).getByText('Add')); expect(await within(d).findByRole('alert')).toHaveTextContent('Invalid category'); });
it('shows affected counts before renaming a custom category', async () => { const d = await manage(); menu(d, 'Custom Name', 'Rename'); expect(within(d).getByText(/Rename will update 0 jobs and 0 CVs/)).toBeVisible(); fireEvent.change(within(d).getByLabelText('Category name'), { target: { value: 'Renamed' } }); fireEvent.click(within(d).getByText('Save name')); await within(d).findByText('Renamed'); });
it('archives and undoes a category after refetch', async () => { const d = await manage(); menu(d, 'Custom Name', 'Archive'); await screen.findByText('Category archived'); fireEvent.click(screen.getByText('Undo')); await waitFor(() => expect(within(d).getByLabelText('Actions for Custom Name')).toBeVisible()); });
it('restores an archived category', async () => { const d = await manage(); fireEvent.click(within(d).getByText('Archived')); menu(d, 'Old Name', 'Restore'); await screen.findByText('Category restored'); expect(within(d).getByLabelText('Actions for Old Name')).toBeVisible(); });
it('disables deletion for used categories', async () => { const d = await manage(); fireEvent.click(within(d).getByText('Archived')); fireEvent.click(within(d).getByLabelText('Actions for Old Name')); expect(within(d).getByRole('menuitem', { name: 'Delete' })).toBeDisabled(); });
it('deletes an unused custom category', async () => { const d = await manage(); menu(d, 'Custom Name', 'Delete'); await screen.findByText('Category deleted'); expect(within(d).queryByLabelText('Actions for Custom Name')).toBeNull(); });
it('keeps the existing archived value selectable', async () => { setup(); form(); const option = await screen.findByRole('option', { name: 'Old Name (archived)' }); expect(option).toBeVisible(); expect(screen.getByLabelText('Field')).toHaveValue('Old Name'); });
it('filters from a custom URL and clears the filter', async () => { await page('?category=Custom%20Name'); expect(screen.getByText('Showing Custom Name')).toBeVisible(); fireEvent.click(screen.getByLabelText('Clear category filter')); expect(location.search).toBe(''); });
it('ignores an unknown URL category', async () => { await page('?category=Missing'); expect(screen.queryByText(/Showing Missing/)).toBeNull(); });
it('refetches categories after an addition', async () => { const d = await manage(); fireEvent.change(within(d).getByLabelText('New category'), { target: { value: 'New Area' } }); fireEvent.click(within(d).getByText('Add')); await within(d).findByText('New Area'); expect(mock.request.mock.calls.filter(([, init]) => !init?.method).length).toBeGreaterThan(1); });
it('manages focus and closes the dialog with Escape', async () => { await page(); screen.getByText('Manage categories').focus(); fireEvent.click(screen.getByText('Manage categories')); const d = screen.getByRole('dialog'); expect(d).toHaveFocus(); fireEvent.keyDown(d, { key: 'Escape' }); expect(screen.queryByRole('dialog')).toBeNull(); expect(screen.getByText('Manage categories')).toHaveFocus(); });
it('shows a category load error and retries', async () => { setup(); mock.request.mockRejectedValueOnce(new Error('Unavailable')); render(<CvLibraryPage />); await screen.findByRole('alert'); fireEvent.click(screen.getByText('Retry')); await screen.findByRole('button', { name: /Custom Name/ }); });
it('filters Jobs by a custom category', async () => { setup(); vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ items: [], total: 0 })))); window.history.replaceState({}, '', '/jobs'); render(<JobsPage />); const select = await screen.findByLabelText('Filter field'); await within(select).findByRole('option', { name: 'Custom Name' }); fireEvent.change(select, { target: { value: 'Custom Name' } }); expect(select).toHaveValue('Custom Name'); });
it('creates a category inline in Change category', async () => { setup(); const row = { id: 1, name: 'Example', label: 'Example', category: null, status: 'active' }; vi.stubGlobal('fetch', vi.fn(async (url: string) => new Response(JSON.stringify(String(url).includes('/pool') ? categories.map(c => ({ category: c.name, primary_cv: null, active_cv_count: 0, job_count: 0 })) : [row])))); render(<CvLibraryPage />); fireEvent.click(await screen.findByText('Set category')); const d = screen.getByRole('dialog'); fireEvent.change(within(d).getByLabelText('Category'), { target: { value: '__new' } }); fireEvent.change(within(d).getByLabelText('New category'), { target: { value: 'New Area' } }); fireEvent.click(within(d).getByText('Add')); await waitFor(() => expect(within(d).getByLabelText('Category')).toHaveValue('New Area')); });
it('cancels inline category creation with Escape', async () => { setup(); form(); await screen.findByRole('option', { name: 'Custom Name' }); fireEvent.change(screen.getByLabelText('Field'), { target: { value: '__new' } }); fireEvent.keyDown(screen.getByLabelText('New category'), { key: 'Escape' }); expect(screen.queryByLabelText('New category')).toBeNull(); expect(screen.getByLabelText('Field')).toHaveValue('Old Name'); });
