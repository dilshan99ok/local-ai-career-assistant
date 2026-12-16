import { useEffect, useRef, useState } from "react";
import { CvUploadDialog } from "./CvUploadDialog";
import { loadCvLibrary, loadCvPool, updateCv } from "./api";
import { formatApiError } from "./api";
import { navigate } from "./Dashboard";
import type { CvLibraryItem, CvPoolItem } from "./types";
import { readCvLibraryUrl, writeCvLibraryUrl } from "./cvLibraryUrl";
import { useCategories } from './useCategories';
import { CategorySelect } from './CategorySelect';
import { ManageCategoriesDialog } from './ManageCategoriesDialog';
import "./libraryViews.css";
import { Icon } from "./DashboardArt";
import { CvPool, countLabel } from "./CvPool";
import { CvTable } from "./CvTable";
import { CvActionDialog, type CvNotice } from "./CvActions";

export function CvLibraryPage() {
  const { categories, loading: categoryLoading, error: categoryError, refresh: refreshCategories } = useCategories();
  const names = categories.map(c => c.name);
  const [state, setState] = useState(() => readCvLibraryUrl(window.location.search, names)); const [cvs, setCvs] = useState<CvLibraryItem[] | null>(null); const [pool, setPool] = useState<CvPoolItem[] | null>(null); const [error, setError] = useState(""); const [dialogCategory, setDialogCategory] = useState<string | null>(null); const [categoryCv, setCategoryCv] = useState<CvLibraryItem | null>(null); const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("category");
  const [view, setView] = useState(() => {
    try { return localStorage.getItem("cv-view") === "List" ? "List" : "Grid"; }
    catch { return "Grid"; }
  });
  const [managing, setManaging] = useState(false);
  const categoryNames = useRef(names); categoryNames.current = names;
  useEffect(() => { if (names.length) setState(readCvLibraryUrl(window.location.search, names)); }, [names.join('\0')]);
  const reload = () => { setError(""); Promise.all([loadCvLibrary({ include_archived: true }), loadCvPool()]).then(([items, groups]) => { setCvs(items); setPool(groups); }).catch((reason) => setError(formatApiError(reason, "CVs could not be loaded."))); };
  const [actionDialog, setActionDialog] = useState<{ kind: "rename" | "delete"; cv: CvLibraryItem } | null>(null);
  const [actionNotice, setActionNotice] = useState<CvNotice | null>(null);
  const [actionError, setActionError] = useState(""); const [busy, setBusy] = useState(false); const lock = useRef(false);
  const act = async (action: () => Promise<void>, message?: CvNotice) => {
    if (lock.current) return;
    lock.current = true; setBusy(true); setActionError("");
    try { await action(); if (message) setActionNotice(message); reload(); }
    catch (reason) { setActionError(formatApiError(reason)); }
    finally { lock.current = false; setBusy(false); }
  };
  useEffect(() => { if (!actionNotice) return; const timer = window.setTimeout(() => setActionNotice(null), 8000); return () => window.clearTimeout(timer); }, [actionNotice]);
  useEffect(() => { reload(); }, []);
  useEffect(() => { const sync = () => setState(readCvLibraryUrl(window.location.search, categoryNames.current)); window.addEventListener("popstate", sync); return () => window.removeEventListener("popstate", sync); }, []);
  const setUrlState = (next: typeof state) => { setState(next); window.history.pushState({}, "", writeCvLibraryUrl(next, names)); };
  if (error || categoryError) return <main className="page-shell"><section className="error-card" role="alert"><h1>Something went wrong</h1><p>{error || formatApiError(categoryError)}</p><button className="button" onClick={() => { reload(); void refreshCategories(); }}>Retry</button></section></main>;
  if (!cvs || !pool || (categoryLoading && !categories.length)) return <main className="page-shell dashboard-page"><section className="page-heading"><h1>CV Library</h1></section><div className="cv-pool-grid">{[1, 2, 3].map((item) => <div className="skeleton-card" key={item} />)}</div><div className="cv-table-wrap"><div className="skeleton-row" /></div></main>;
  const archivedExists = cvs.some((cv) => cv.status === "archived"); const uncategorised = cvs.filter((cv) => !cv.category && cv.status !== "archived").length; const filtered = cvs.filter((cv) => (state.archived || cv.status !== "archived") && (state.category === "none" ? !cv.category : !state.category || cv.category === state.category));
  const term = search.trim().toLowerCase();
  const visible = filtered.filter(cv => [cv.label, cv.name, cv.original_file_name, cv.source_filename, cv.category]
    .some(value => value?.toLowerCase().includes(term)));
  const gaps = pool.filter(group => group.job_count > 0 && !group.active_cv_count &&
    categories.some(c => c.status === 'active' && c.name === group.category) &&
    (!state.category || group.category === state.category));
  const select = (category: string) => { setSearch(""); setUrlState({ ...state, category }); };
    return <main className="page-shell dashboard-page"><section className="page-heading"><div><h1>CV Library</h1><p className="muted">Your base CVs. The app picks the best match for each job.</p></div><div className="card-actions"><button className="button" onClick={() => setManaging(true)}>Manage categories</button><button className="button button--primary" onClick={() => setDialogCategory("")}><Icon name="Plus"/>Add CV</button></div></section>
    <div className="library-layout">
      <aside className="library-side">
        <button className="library-all" aria-pressed={!state.category} onClick={() => select("")}>
          <Icon name="Folder"/>All CVs <span>{cvs.filter(cv => state.archived || cv.status !== 'archived').length}</span>
        </button>
        <CvPool items={[...pool, ...categories.filter(c => c.status === 'archived' && !pool.some(p => p.category === c.name)).map(c => ({ category: c.name, job_count: c.job_count, active_cv_count: c.cv_count, primary_cv: cvs.find(v => v.category === c.name && v.is_primary && v.status !== 'archived') ? { id: cvs.find(v => v.category === c.name && v.is_primary && v.status !== 'archived')!.id, label: cvs.find(v => v.category === c.name && v.is_primary && v.status !== 'archived')!.label || '' } : null }))]} category={state.category} onSelect={select} onAdd={(category) => setDialogCategory(category)} />
        {archivedExists && <label className="cv-toolbar"><input type="checkbox" checked={state.archived} onChange={(event) => setUrlState({ ...state, archived: event.target.checked })} /> Show archived</label>}
      </aside>
      <div className="library-results">
        {uncategorised > 0 && <aside className="cv-uncategorised">{uncategorised === 1 ? '1 CV has no category.' : `${uncategorised} CVs have no category.`} <button className="plain-link" onClick={() => select("none")}>Choose a category</button></aside>}
        {gaps.length > 0 && <div className="library-gap">
          <span aria-hidden="true">!</span>
          <div><strong>{countLabel(gaps[0].job_count, "job")} without a category CV</strong>
            <div>{gaps[0].category}{gaps.length > 1 && ` · +${gaps.length - 1} more categories`}</div>
          </div>
          <button className="button" onClick={() => setDialogCategory(gaps[0].category)}>Add CV</button>
        </div>}
        <div className="library-tools">
          {state.category && <div className="filter-chip">Showing {state.category === "none" ? "uncategorised CVs" : state.category}<button aria-label="Clear category filter" onClick={() => select("")}>×</button></div>}
          <input type="search" aria-label="Search CVs" placeholder="Search CVs" className="form-control" value={search} onChange={e => setSearch(e.target.value)}/>
          <select aria-label="Sort CVs" className="form-control" value={sort} onChange={e => setSort(e.target.value)}>
            <option value="category">Category first</option><option value="recent">Last updated</option><option value="name">Name A–Z</option>
          </select>
          <div className="view-switch">
            {["Grid", "List"].map(mode => <button key={mode} aria-pressed={view === mode} onClick={() => {
              setView(mode);
              try { localStorage.setItem("cv-view", mode); } catch { /* Storage may be disabled. */ }
            }}><svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="currentColor">
              <path d={mode === "Grid" ? "M1 1h6v6H1zM9 1h6v6H9zM1 9h6v6H1zM9 9h6v6H9z" : "M1 2h14v2H1zM1 7h14v2H1zM1 12h14v2H1z"}/>
            </svg>{mode}</button>)}
          </div>
        </div>
        {term && !visible.length ? <section className="empty-state"><h2>No matching CVs</h2><button className="button" onClick={() => setSearch("")}>Clear search</button></section> :
        visible.length ? <CvTable view={view} sort={sort} busy={busy} onAction={act} onDialog={(kind, cv) => setActionDialog({ kind, cv })} cvs={visible} onOpen={(id) => navigate(`/cv-library/${id}`)} onSetCategory={setCategoryCv} /> : <section className="empty-state"><h2>{state.category ? "No CVs in this category" : "No CVs to show"}</h2>{state.category && <button className="button" onClick={() => setUrlState({ ...state, category: "" })}>Clear filter</button>}</section>}
      </div>
    </div>
    {managing && <ManageCategoriesDialog onClose={() => setManaging(false)} onNotice={n => { setActionNotice(n); reload(); }} />}{notice && <div role="status" className="notice">{notice}</div>}
    {actionError && <div role="alert" className="inline-error">{actionError}<button onClick={() => setActionError("")}>Dismiss</button></div>}
    {actionNotice && <div role="status" className="job-saved-notice">{actionNotice.message}{actionNotice.undo && <button disabled={busy} onClick={() => void act(async () => { await actionNotice.undo?.(); setActionNotice(null); })}>Undo</button>}<button aria-label="Close notice" onClick={() => setActionNotice(null)}>×</button></div>}
    {actionDialog && <CvActionDialog key={actionDialog.kind + actionDialog.cv.id} {...actionDialog} onClose={() => setActionDialog(null)} onSaved={(message) => { setActionDialog(null); setActionNotice({ message }); reload(); }} onArchive={() => { const cv = actionDialog.cv; setActionDialog(null); void act(async () => { await updateCv(cv.id, { status: "archived" }); }, { message: "CV archived", undo: async () => { await updateCv(cv.id, { status: "active" }); } }); }} />}{dialogCategory !== null && <CvUploadDialog category={dialogCategory} onClose={() => setDialogCategory(null)} onSaved={() => { setDialogCategory(null); setNotice("CV added"); reload(); }} />}{categoryCv && <CategoryDialog cv={categoryCv} onClose={() => setCategoryCv(null)} onSaved={() => { setCategoryCv(null); setNotice("CV updated"); reload(); }} />}</main>;
}

function CategoryDialog({ cv, onClose, onSaved }: { cv: CvLibraryItem; onClose: () => void; onSaved: () => void }) { const [category, setCategory] = useState(""); const [error, setError] = useState(""); const [busy, setBusy] = useState(false); return <div className="overlay-backdrop"><section className="overlay-card" role="dialog" aria-labelledby="category-title"><h2 id="category-title">Change category</h2><form onSubmit={async (event) => { event.preventDefault(); setBusy(true); try { await updateCv(cv.id, { category }); onSaved(); } catch (reason) { setError(formatApiError(reason)); } finally { setBusy(false); } }}><CategorySelect label="Category" required value={category} onChange={setCategory} placeholder="Choose a category" />{category && <p className="muted">This will become the primary CV for {category} if the server selects it.</p>}{error && <div className="inline-error" role="alert">{error}</div>}<div className="card-actions"><button className="button button--primary" disabled={busy}>Save</button><button type="button" className="button" disabled={busy} onClick={onClose}>Cancel</button></div></form></section></div>; }


