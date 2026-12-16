import { cleanup, fireEvent, render, screen, within, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { CvLibraryPage } from './CvLibraryPage';
import { resetCategoriesForTests } from './useCategories';
const JOB_FIELDS = ['IT Support', 'Infrastructure and Systems', 'Networking', 'Cloud', 'Cybersecurity', 'Other'];

const initial = [
  { id: 1, name: 'Base A', label: 'Base A', category: 'Cloud', is_primary: true, status: 'active', best_match_job_count: 0 },
  { id: 2, name: 'Base B', label: 'Base B', is_primary: 0, category: null, status: 'active' },
  { id: 3, name: 'Base C', label: 'Base C', category: 'Networking', status: 'archived' },
  { id: 4, name: 'Base D', label: 'Base D', category: 'Cloud', is_primary: false, status: 'active' },
];
afterEach(() => { localStorage.removeItem("cv-view"); resetCategoriesForTests(); cleanup(); vi.unstubAllGlobals(); window.history.replaceState({}, '', '/cv-library'); });
async function open(query = '', archived = true) {
  window.history.replaceState({}, '', '/cv-library' + query);
  let rows = initial.filter(row => archived || row.status !== 'archived').map(row => ({ ...row }));
  const pool = () => [...JOB_FIELDS, 'Not set'].map(category => ({ category, primary_cv: rows.find(r => r.category === category && 'is_primary' in r && r.is_primary && r.status === 'active') || null, active_cv_count: rows.filter(r => r.category === category && r.status === 'active').length, job_count: category === 'IT Support' ? 2 : category === 'Cloud' ? 1 : 0 }));
  vi.stubGlobal('fetch', vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    if (String(url).startsWith('/api/categories')) return new Response(JSON.stringify(JOB_FIELDS.map((name, id) => ({ id, name, is_builtin: true, status: 'active', sort_order: id, job_count: 0, cv_count: 0 }))));
    if (init?.method === 'PATCH') {
      const id = Number(String(url).split('/').pop()); const change = JSON.parse(String(init.body));
      rows = rows.map(row => ({ ...row, ...(change.is_primary && row.category === rows.find(r => r.id === id)?.category ? { is_primary: row.id === id } : {}), ...(row.id === id ? { ...change, ...(change.category ? { is_primary: true } : {}) } : {}) })); return new Response('{}');
    }
    return new Response(JSON.stringify(String(url).includes('/pool') ? pool() : rows));
  }));
  render(<CvLibraryPage />); await screen.findByRole('table');
  return within(screen.getByRole('region', { name: 'CV pool' }));
}
it('shows no zero under the filename when the match count is zero', async () => { await open(); fireEvent.click(screen.getByRole('button', { name: /Cloud.*Base A/ })); const row = screen.getByRole('row', { name: /Base A/ }); expect(within(row).queryByText('0')).toBeNull(); });
it('shows six pool cards and the uncategorised note', async () => { const pool = await open(); fireEvent.click(screen.getByText('Choose a category')); expect(pool.queryByText('Not set')).toBeNull(); expect(pool.getAllByRole('button', { pressed: false }).filter(b => b.classList.contains('cv-pool-select'))).toHaveLength(6); expect(screen.getByText(/1 CV has no category/)).toBeVisible(); });
it('orders the cards by the shared field list', async () => { const pool = await open(); fireEvent.click(pool.getByRole('button', { name: /IT Support/ })); expect(pool.getAllByRole('button').filter(b => b.classList.contains('cv-pool-select')).map(b => b.querySelector('.eyebrow')?.textContent)).toEqual(['IT Support','Infrastructure and Systems','Networking','Cloud','Cybersecurity','Other']); });
it('uses singular and plural counts in the pool', async () => { const pool = await open(); fireEvent.click(pool.getByRole('button', { name: /Cloud/ })); expect(pool.getByText('2 CVs, 1 job')).toBeVisible(); expect(pool.getByText('2 jobs, no CV yet')).toBeVisible(); expect(pool.getAllByText('0 CVs, 0 jobs').length).toBeGreaterThan(0); });
it('shows singular counts for a primary and one job', async () => {
  const pool = await open();
  fireEvent.click(screen.getByRole('button', { name: 'More actions for Base D' }));
  fireEvent.click(screen.getByRole('menuitem', { name: 'Archive' }));
  await waitFor(() => expect(pool.getByText('1 CV, 1 job')).toBeVisible());
});
it('filters by card and clears the chip', async () => { const pool = await open(); fireEvent.click(pool.getByRole('button', { name: /Cloud/ })); expect(pool.getByRole('button', { name: /Cloud/ })).toHaveAttribute('aria-pressed', 'true'); expect(screen.queryByRole('row', { name: /Base B/ })).toBeNull(); expect(location.search).toContain('category=Cloud'); fireEvent.click(screen.getByLabelText('Clear category filter')); expect(screen.getByRole('row', { name: /Base B/ })).toBeVisible(); });
it('filters uncategorised rows from the note', async () => { await open(); fireEvent.click(screen.getByText('Choose a category')); expect(location.search).toContain('category=none'); expect(screen.getByRole('row', { name: /Base B/ })).toBeVisible(); expect(screen.queryByRole('row', { name: /Base A/ })).toBeNull(); });
it('restores the URL filter on reload', async () => { await open('?category=Cloud'); expect(screen.getByText('Showing Cloud')).toBeVisible(); expect(screen.queryByRole('row', { name: /Base B/ })).toBeNull(); });
it('ignores an invalid URL filter', async () => { await open('?category=invalid'); fireEvent.click(screen.getByText('Choose a category')); fireEvent.click(screen.getByLabelText('Clear category filter')); expect(screen.getByRole('row', { name: /Base A/ })).toBeVisible(); expect(screen.getByRole('row', { name: /Base B/ })).toBeVisible(); });
it('shows archived rows only after toggling', async () => { await open(); expect(screen.queryByRole('row', { name: /Base C/ })).toBeNull(); fireEvent.click(screen.getByLabelText('Show archived')); expect(screen.getByRole('row', { name: /Base C/ })).toBeVisible(); expect(location.search).toContain('archived=1'); });
it('hides the archived toggle when none exist', async () => { const pool = await open('', false); fireEvent.click(pool.getByRole('button', { name: /Cloud/ })); expect(screen.queryByLabelText('Show archived')).toBeNull(); });
it('opens Add CV with the card category selected', async () => { const pool = await open(); const card = pool.getByRole('button', { name: /IT Support/ }).parentElement!; fireEvent.click(within(card).getByRole('button', { name: 'Add CV' })); expect(within(screen.getByRole('dialog')).getByLabelText('Category')).toHaveValue('IT Support'); });
it('sets a category and refreshes the row, card and note', async () => { const pool = await open(); fireEvent.click(screen.getByRole('button', { name: 'Set category' })); fireEvent.change(within(screen.getByRole('dialog')).getByLabelText('Category'), { target: { value: 'IT Support' } }); fireEvent.click(within(screen.getByRole('dialog')).getByText('Save')); await waitFor(() => expect(screen.queryByText(/1 CV has no category/)).toBeNull()); expect(screen.getByRole('row', { name: /Base B/ })).toHaveTextContent('IT Support'); expect(pool.getByRole('button', { name: /IT Support.*Base B/ })).toBeVisible(); });
it('shows the new primary on the card after setting primary', async () => {
  const pool = await open();
  fireEvent.click(screen.getByRole('button', { name: 'More actions for Base D' }));
  fireEvent.click(screen.getByRole('menuitem', { name: 'Set as primary' }));
  await waitFor(() => expect(pool.getByRole('button', { name: /Cloud.*Base D/ })).toBeVisible());
  expect(pool.queryByRole('button', { name: /Cloud.*Base A/ })).toBeNull();
});
it('removes the empty-category warning after assigning a primary', async () => {
  const pool = await open();
  expect(pool.getByText('2 jobs, no CV yet')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Set category' }));
  fireEvent.change(within(screen.getByRole('dialog')).getByLabelText('Category'), { target: { value: 'IT Support' } });
  fireEvent.click(within(screen.getByRole('dialog')).getByText('Save'));
  await waitFor(() => expect(pool.getByRole('button', { name: /IT Support.*Base B/ })).toBeVisible());
  expect(pool.queryByText('2 jobs, no CV yet')).toBeNull();
});
it('restores the filter on browser history navigation', async () => {
  await open();
  fireEvent.click(screen.getByRole('button', { name: /Cloud.*Base A/ }));
  window.history.replaceState({}, '', '/cv-library?category=none');
  fireEvent.popState(window);
  expect(screen.getByRole('row', { name: /Base B/ })).toBeVisible();
  expect(screen.queryByRole('row', { name: /Base A/ })).toBeNull();
});
it('updates the URL when archived visibility changes', async () => {
  await open();
  fireEvent.click(screen.getByLabelText('Show archived'));
  expect(location.search).toContain('archived=1');
  fireEvent.click(screen.getByLabelText('Show archived'));
  expect(location.search).not.toContain('archived');
});

it('keeps a numeric false primary flag out of the visible CV cell', async () => {
  await open();
  fireEvent.click(screen.getByText('Choose a category'));
  const cell = within(screen.getByRole('row', { name: /Base B/ })).getAllByRole('cell')[0];
  expect(cell).not.toHaveTextContent(/0$/);
  expect(cell).not.toHaveTextContent('Primary');
});

it('keeps the category filter when switching views and remembers List', async () => {
  const pool = await open();
  fireEvent.click(pool.getByRole('button', { name: /Cloud/ }));
  fireEvent.click(screen.getByRole('button', { name: 'List' }));
  expect(screen.getByText('Showing Cloud')).toBeVisible();
  expect(screen.queryByRole('row', { name: /Base B/ })).toBeNull();
  cleanup();
  await open();
  expect(screen.getByRole('button', { name: 'List', pressed: true })).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Grid' }));
  expect(screen.getByRole('button', { name: 'Grid', pressed: true })).toBeVisible();
});

it('searches within the library and clears a search without losing the filter', async () => {
  await open('?category=Cloud');
  const search = screen.getByRole('searchbox');
  fireEvent.change(search, { target: { value: 'base d' } });
  expect(screen.getByRole('row', { name: /Base D/ })).toBeVisible();
  expect(screen.queryByRole('row', { name: /Base A/ })).toBeNull();
  fireEvent.change(search, { target: { value: 'missing' } });
  fireEvent.click(screen.getByText('Clear search'));
  expect(screen.getByRole('row', { name: /Base A/ })).toBeVisible();
  expect(screen.queryByRole('row', { name: /Base B/ })).toBeNull();
});

it('sorts by name across categories and restores all CVs from the sidebar', async () => {
  await open('?category=Cloud');
  fireEvent.click(screen.getByRole('button', { name: /All CVs/ }));
  fireEvent.change(screen.getByLabelText('Sort CVs'), { target: { value: 'name' } });
  expect(screen.getAllByRole('row')[2]).toHaveTextContent('Base B');
});

it('prefills the missing category from the coverage warning', async () => {
  await open();
  fireEvent.click(within(screen.getByText('2 jobs without a category CV').parentElement!.parentElement!).getByRole('button'));
  expect(within(screen.getByRole('dialog')).getByLabelText('Category')).toHaveValue('IT Support');
});
