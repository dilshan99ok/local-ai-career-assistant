import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CvLibraryPage } from './CvLibraryPage';

const initial = [
  { id: 1, name: 'Alpha', label: 'Alpha', category: 'Cloud', is_primary: true, status: 'active' },
  { id: 2, name: 'Beta', label: 'Beta', category: 'Cloud', is_primary: false, status: 'active' },
  { id: 3, name: 'Gamma', label: 'Gamma', category: 'Networking', status: 'archived' },
];
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); window.history.replaceState({}, '', '/cv-library'); });
async function setup(failure = 0) {
  window.history.replaceState({}, '', '/cv-library?archived=1');
  let rows = initial.map(row => ({ ...row }));
  const fetcher = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    const path = String(url);
    if (path.includes('/pool')) return new Response('[]');
    if (init?.method === 'PATCH' || init?.method === 'DELETE') {
      if (failure) return new Response(JSON.stringify({ detail: 'Request rejected' }), { status: failure });
      const id = Number(path.split('/').pop());
      if (init.method === 'DELETE') { rows = rows.filter(row => row.id !== id); return new Response(null, { status: 204 }); }
      const change = JSON.parse(String(init.body));
      rows = rows.map(row => ({ ...row, ...(change.is_primary ? { is_primary: row.id === id } : {}), ...(row.id === id ? change : {}) }));
      return new Response('{}');
    }
    return new Response(JSON.stringify(rows));
  });
  vi.stubGlobal('fetch', fetcher); render(<CvLibraryPage />);
  await screen.findByRole('button', { name: 'More actions for Beta' });
  const more = (name = 'Beta') => fireEvent.click(screen.getByRole('button', { name: `More actions for ${name}` }));
  const item = (name: string) => fireEvent.click(screen.getByRole('menuitem', { name }));
  return { fetcher, more, item };
}
describe('CV actions', () => {
  it('downloads the original without navigating', async () => {
    const { more, item, fetcher } = await setup();
    const create = vi.fn(() => 'blob:synthetic');
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: create });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    more(); item('Download original');
    await waitFor(() => expect(click).toHaveBeenCalledOnce());
    expect(fetcher.mock.calls.some(([url]) => String(url) === '/api/cvs/2/download')).toBe(true);
    expect(window.location.pathname).toBe('/cv-library');
  });
  it('opens and announces the menu', async () => { const { more } = await setup(); more(); expect(screen.getByRole('menu')).toBeVisible(); expect(screen.getByRole('button', { name: 'More actions for Beta' })).toHaveAttribute('aria-expanded', 'true'); });
  it('dismisses on outside pointer', async () => { const { more } = await setup(); more(); fireEvent.pointerDown(document.body); expect(screen.queryByRole('menu')).toBeNull(); });
  it('Escape returns focus to More', async () => { const { more } = await setup(); more(); fireEvent.keyDown(document, { key: 'Escape' }); expect(screen.getByRole('button', { name: 'More actions for Beta' })).toHaveFocus(); });
  it('opens only one menu', async () => { const { more } = await setup(); more(); more('Alpha'); await waitFor(() => expect(screen.getAllByRole('menu')).toHaveLength(1)); });
  it('disables primary for an existing primary', async () => { const { more } = await setup(); more('Alpha'); expect(screen.getByRole('menuitem', { name: 'Set as primary' })).toBeDisabled(); });
  it('disables primary for archived rows', async () => { const { more } = await setup(); more('Gamma'); expect(screen.getByRole('menuitem', { name: 'Set as primary' })).toBeDisabled(); });
  it('renames and reports success', async () => { const { more, item } = await setup(); more(); item('Rename'); fireEvent.change(screen.getByLabelText('Label'), { target: { value: 'Delta' } }); fireEvent.click(screen.getByText('Save')); await screen.findByText('CV updated'); expect(screen.getByText('Delta')).toBeVisible(); });
  it('shows a used label error in the dialog', async () => { const { more, item } = await setup(409); more(); item('Rename'); fireEvent.click(screen.getByText('Save')); expect(await screen.findByRole('alert')).toHaveTextContent('Request rejected'); expect(screen.getByRole('dialog')).toBeVisible(); });
  it('moves primary to the selected row', async () => { const { more, item } = await setup(); more(); item('Set as primary'); await screen.findByText('Primary CV changed'); expect(within(screen.getByRole('row', { name: /Beta/ })).getByText('Primary')).toBeVisible(); });
  it('archives and restores with Undo', async () => { const { more, item } = await setup(); more(); item('Archive'); await screen.findByText('CV archived'); fireEvent.click(screen.getByText('Undo')); await waitFor(() => expect(screen.queryByText('CV archived')).toBeNull()); });
  it('warns when archiving the primary', async () => { const { more, item } = await setup(); more('Alpha'); item('Archive'); await screen.findByText('Cloud has no primary CV now.'); });
  it('restores an archived CV', async () => { const { more, item } = await setup(); more('Gamma'); item('Restore'); await screen.findByText('CV restored'); });
  it('cancels deletion without sending a request', async () => { const { more, item, fetcher } = await setup(); more(); item('Delete'); fireEvent.click(screen.getByText('Cancel')); expect(fetcher.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false); });
  it('deletes once on double click', async () => { const { more, item, fetcher } = await setup(); more(); item('Delete'); const button = within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete' }); fireEvent.click(button); fireEvent.click(button); await screen.findByText('CV deleted'); expect(fetcher.mock.calls.filter(([, init]) => init?.method === 'DELETE')).toHaveLength(1); });
  it('offers archive on a deletion conflict', async () => { const { more, item } = await setup(409); more(); item('Delete'); fireEvent.click(within(screen.getByRole('dialog')).getByText('Delete')); expect(await screen.findByText('Archive instead')).toBeVisible(); });
  it('keeps the page usable after an action error', async () => { const { more, item } = await setup(500); more(); item('Set as primary'); expect(await screen.findByRole('alert')).toHaveTextContent('Request rejected'); expect(screen.getByRole('heading', { name: 'CV Library' })).toBeVisible(); });
  it('opens category change from the menu', async () => { const { more, item } = await setup(); more(); item('Change category'); expect(screen.getByRole('dialog', { name: 'Change category' })).toBeVisible(); });
});
