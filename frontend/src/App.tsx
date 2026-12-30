import { useEffect, useMemo, useRef, useState } from "react";
import { FinalReview } from "./FinalReview";
import { LetterStudio } from "./LetterStudio";
import { isCosmetic, SuggestionDiff } from "./SuggestionDiff";
import { createDraft, discardDraft, downloadDraft, loadApplication, loadDraft, loadStudio, StudioApiError, updateSuggestion } from "./api";
import { AppShell, useUnsavedChanges, JobWorkspace, ApplicationsPage, OverviewPage, CvLibraryPage, CvDetailPage, JobsPage, ResearchPage, ReviewJobPage } from "./Dashboard";
import type { CvSection, Measure, StudioSnapshot, TailoringDraft, TailoringSuggestion } from "./types";
import "./styles.css";
import "./studio.css";
import { AiSettings } from "./AiSettings";
import { StudioMatch } from "./StudioMatch";
import { jsonRequest } from "./api";

function currentJobId(): number {
  const parsed = Number(new URLSearchParams(window.location.search).get("job") ?? "1");
  return Number.isInteger(parsed) && parsed > 0 ? parsed : 1;
}

function MeasureCard({ measure, tone }: { measure: Measure; tone: "evidence" | "terms" }) {
  const available = measure.available && !!measure.denominator && measure.numerator !== null;
  const count = available ? `${measure.numerator} of ${measure.denominator}` : "Unavailable";
  const value = available && measure.value !== null ? `${measure.value}%` : "—";
  return <article className={`measure-card measure-card--${tone}`}>
    <p className="eyebrow">{tone === "evidence" ? "Evidence review" : "Term detection"}</p>
    <div className="measure-card__row"><div><h2>{measure.label}</h2><p className="measure-card__count">{count}</p></div><strong aria-label={`${measure.label}: ${value}`}>{value}</strong></div>
    <p className="muted">{measure.note}</p>
  </article>;
}

function LoadingView() {
  return <main className="page-shell" aria-live="polite"><div className="loading-card"><span className="spinner" aria-hidden="true" /><div><strong>Opening tailoring workspace</strong><p>Loading the saved job and source CV…</p></div></div></main>;
}

function ErrorView({error, jobId, retry}: {error: StudioApiError; jobId: number; retry: () => void}) {
  const [busy, setBusy] = useState(false);
  const [reason, setReason] = useState("");
  const missing = ["RECOMMENDATION_MISSING", "RECOMMENDED_CV_UNAVAILABLE", "TAILORING_UNAVAILABLE"].includes(error.code);
  async function recover() {
    if (!missing) return retry();
    setBusy(true);
    try {
      const result = await jsonRequest<{state:string}>(`/api/jobs/${jobId}/recommendation`, {method:"POST"});
      if (result.state === "ready") retry();
      else setReason("Add an active CV to your library first.");
    } catch { setReason("Could not refresh the recommendation. Please retry."); }
    finally { setBusy(false); }
  }
  return <main className="page-shell"><section className="error-card" role="alert">
    <h1>{missing ? "Choose a starting CV" : "This workspace could not be opened"}</h1>
    <p>{reason || (missing ? "Refresh the recommendation using your current CV pool. Existing exports stay with the job." : error.message)}</p>
    <div className="card-actions"><button className="button button--primary" disabled={busy} onClick={recover}>
      {missing ? "Recommend a CV" : "Retry"}</button>{missing && <a href="/cv-library">Open CV Library</a>}</div>
  </section></main>;
}

function KeywordOverview({ snapshot }: { snapshot: StudioSnapshot }) {
  const matched = snapshot.keyword_terms.filter((term) => term.state === "matched");
  const missing = snapshot.keyword_terms.filter((term) => term.state === "missing");
  if (!snapshot.keyword_measure.available || !snapshot.keyword_measure.denominator || !snapshot.keyword_terms.length) return <section className="keyword-panel"><h2>Job terms in this CV</h2><p>Term comparison unavailable.</p></section>;
  return <section className="keyword-panel" aria-labelledby="keyword-heading">
    <div className="panel-heading"><div><p className="eyebrow">Plain-language term check</p><h2 id="keyword-heading">Job terms in this CV</h2></div><p>Term presence only—not proof of experience or a hiring prediction.</p></div>
    <div className="keyword-groups">
      <div><h3>Found · {matched.length}</h3><div className="chips">{matched.length ? matched.map((term) => <span className="chip chip--matched" key={term.label}>{term.label}</span>) : <span className="muted">No requested terms detected.</span>}</div></div>
      <div><h3>Missing · {missing.length}</h3><div className="chips">{missing.length ? missing.map((term) => <span className="chip chip--missing" key={term.label}>{term.label}</span>) : <span className="muted">No missing terms detected.</span>}</div></div>
    </div>
  </section>;
}

function SuggestionCard({ suggestion, initiallyOpen, busy, onUpdate }: { suggestion: TailoringSuggestion; initiallyOpen: boolean; busy: boolean; onUpdate: (state: "pending" | "accepted" | "rejected", edited?: string) => Promise<void> }) {
  const [expanded, setExpanded] = useState(initiallyOpen);
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(suggestion.current_text);
  useUnsavedChanges(editing && text !== suggestion.current_text);
  const supported = suggestion.support_state === "supported";
  useEffect(() => setText(suggestion.current_text), [suggestion.current_text]);
  return <article className={`suggestion-card suggestion-card--${suggestion.action_state}`}>
    <div className="suggestion-card__top">
      <h3><button type="button" className="suggestion-toggle" aria-expanded={expanded}
        aria-controls={`change-${suggestion.id}`} onClick={() => setExpanded(value => !value)}>
        <svg aria-hidden="true" width="18" height="18" viewBox="0 0 20 20" fill="none">
          <path d="m7 5 5 5-5 5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
        </svg>
        <span>{!suggestion.job_target.includes(suggestion.section_name) &&
          <span className="suggestion-location">{suggestion.section_name}</span>}
          {suggestion.job_target}</span>
      </button></h3>
      <div className="status-chips"><span className={`status-chip status-chip--${suggestion.support_state}`}>{supported ? "Ready to review" : suggestion.support_state === "ambiguous" ? "Target ambiguous" : suggestion.review_required ? "Review required" : "Could be stronger with your input"}</span><span className={`status-chip status-chip--${suggestion.action_state}`}>{suggestion.action_state}</span></div>
    </div>
    <div id={`change-${suggestion.id}`} hidden={!expanded}>
    {supported ? expanded && <SuggestionDiff original={suggestion.original_text} proposed={suggestion.current_text}
      editor={editing && <textarea aria-label="Edit proposed wording" value={text} onChange={(event) => setText(event.target.value)} rows={4} />}
    /> : <div className="needs-input"><strong>{suggestion.review_required ? "Review required before this wording can be used." : "No wording change has been drafted."}</strong>{suggestion.review_required && <p>{suggestion.review_note}</p>}{suggestion.clarification && <p><strong>{suggestion.review_required ? "What to confirm" : "Optional follow-up"}:</strong> {suggestion.clarification}</p>}{!suggestion.review_required && !suggestion.clarification && <p>The source passage could not be targeted safely.</p>}</div>}
    <details className="evidence-details"><summary>Why this suggestion</summary><p>{suggestion.reason}</p><dl><div><dt>Source evidence</dt><dd>{suggestion.evidence_text}</dd></div><div><dt>Location</dt><dd>{suggestion.evidence_location}</dd></div></dl><p className={`export-note export-note--${suggestion.export_state}`}>{suggestion.export_reason}</p></details>
    <div className="card-actions">
      {supported && suggestion.action_state !== "accepted" && !editing && <button className="button button--primary" disabled={busy} onClick={() => onUpdate("accepted", suggestion.current_text)}>Accept</button>}
      {supported && (!suggestion.criterion_id?.startsWith("focus:") || suggestion.criterion_id.startsWith("focus:optimise:")) && suggestion.action_state !== "rejected" && !editing && <button className="button" disabled={busy} onClick={() => setEditing(true)}>Edit</button>}
      {editing && <><button className="button button--primary" disabled={busy} onClick={async () => { await onUpdate("pending", text); setEditing(false); }}>Save edit</button><button className="button button--quiet" disabled={busy} onClick={() => { setText(suggestion.current_text); setEditing(false); }}>Cancel</button></>}
      {suggestion.action_state !== "rejected" && !editing && <button className="button button--quiet" disabled={busy} onClick={() => onUpdate("rejected")}>Reject</button>}
      {suggestion.action_state !== "pending" && !editing && <button className="button" disabled={busy} onClick={() => onUpdate("pending", suggestion.current_text)}>Reopen</button>}
    </div>
    </div>
  </article>;
}

function DocumentPreview({ sections, showingSource }: { sections: CvSection[]; showingSource: boolean }) {
  return <article className="preview-paper" aria-label={showingSource ? "Source CV preview" : "Working CV preview"}>
    {sections.filter((section) => section.items.length).map((section) => <section className="preview-section" key={section.name}><h2>{section.name}</h2>{section.items.map((item, index) => {
      const content = item.type === "Bullet" ? <><span aria-hidden="true">•</span><p>{item.text}</p></> : item.type === "Entry" ? <h3>{item.text}</h3> : <p>{item.text}</p>;
      return <div className={`preview-item preview-item--${item.edit_state ?? "source"}`} key={`${section.name}-${index}`}>{content}</div>;
    })}</section>)}
  </article>;
}

function StudioView({ snapshot, initialDraft }: { snapshot: StudioSnapshot; initialDraft: TailoringDraft | null }) {
  const [draft, setDraft] = useState(initialDraft);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [showingSource, setShowingSource] = useState(false);
  const exportController = useRef<AbortController | null>(null);
  const [saved, setSaved] = useState(false);
  const [compare, setCompare] = useState(false);
  const suggestions = draft?.suggestions.filter(item => {
    if (item.action_state !== "pending" || item.support_state !== "supported") return true;
    return !isCosmetic(item.original_text, item.current_text);
  }) ?? [];
  const accepted = draft?.suggestions.filter((item) => item.action_state === "accepted").length ?? 0;
  const pending = suggestions.filter((item) => item.action_state === "pending").length;
  const firstPending = suggestions.findIndex(item => item.action_state === "pending");
  const previewSections = useMemo(() => showingSource || !draft ? snapshot.sections : draft.preview_sections, [showingSource, draft, snapshot.sections]);
  useEffect(() => () => exportController.current?.abort(), []);

  async function refine() {
    setBusy("refine"); setActionError(null);
    try {
      setDraft(await jsonRequest<TailoringDraft>(`/api/jobs/${snapshot.job.id}/draft/optimise`, {method:"POST"}));
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Could not optimise the CV.");
    } finally { setBusy(null); }
  }

  async function answer(term: string, context: string) {
    setBusy("answer"); setActionError(null);
    try {
      setDraft(await jsonRequest<TailoringDraft>(`/api/jobs/${snapshot.job.id}/draft/experience`, {
        method: "PUT", body: JSON.stringify({term, context})
      }));
    } catch (error) { setActionError(error instanceof Error ? error.message : "Could not save answer."); }
    finally { setBusy(null); }
  }

  async function startDraft() {
    setSaved(false); setBusy("create"); setActionError(null);
    try { setDraft(await createDraft(snapshot.job.id)); }
    catch (error) { setActionError(error instanceof Error ? error.message : "The draft could not be created."); }
    finally { setBusy(null); }
  }
  async function changeSuggestion(suggestion: TailoringSuggestion, state: "pending" | "accepted" | "rejected", edited?: string) {
    setSaved(false); setBusy(suggestion.id); setActionError(null);
    try { setDraft(await updateSuggestion(snapshot.job.id, suggestion.id, state, edited)); setShowingSource(false); }
    catch (error) { setActionError(error instanceof Error ? error.message : "The suggestion could not be updated."); }
    finally { setBusy(null); }
  }
  async function removeDraft() {
    if (!window.confirm("Discard this job-specific draft? The protected source CV will not be changed.")) return;
    setBusy("discard"); setActionError(null);
    try { await discardDraft(snapshot.job.id); setDraft(null); setSaved(false); setCompare(false); setShowingSource(false); }
    catch (error) { setActionError(error instanceof Error ? error.message : "The draft could not be discarded."); }
    finally { setBusy(null); }
  }
  async function checkLayout() {
    setBusy("layout"); setActionError(null);
    try {
      setDraft(await jsonRequest<TailoringDraft>("/api/jobs/"+snapshot.job.id+"/draft/layout",
        {method:"POST",headers:{"X-Studio-Settings":"1"}}));
    } catch(error) {
      setActionError(error instanceof Error ? error.message : "Word could not check the layout.");
    } finally { setBusy(null); }
  }
  async function downloadWorkingCopy() {
    const controller = new AbortController();
    exportController.current?.abort();
    exportController.current = controller;
    setBusy("download"); setActionError(null);
    try { await downloadDraft(snapshot.job.id, controller.signal); setSaved(true); }
    catch (error) {
      if (!(error instanceof DOMException && error.name === "AbortError")) {
        setActionError(error instanceof Error ? error.message : "The DOCX could not be downloaded.");
      }
    }
    finally {
      if (exportController.current === controller) {
        exportController.current = null;
        setBusy(null);
      }
    }
  }

  return <>
    <main className="page-shell studio-shell dashboard-page">
      {snapshot.state === "stale" && snapshot.warnings.length > 0 && <aside className="warning-panel" role="status"><strong>{snapshot.state === "stale" ? "Review may be stale" : "Review the recommendation"}</strong><ul>{snapshot.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul></aside>}
      <section className="workspace-heading"><h2>Tailor CV</h2><span>Source CV · {snapshot.recommended_cv.name} · <a href={`/jobs/${snapshot.job.id}/review`}>Compare CVs</a></span></section>
      {draft?.optimisation ? <StudioMatch data={draft.optimisation} busy={!!busy} answer={answer} refine={refine} refining={busy === "refine"} /> : <><section className="measure-grid" aria-label="Saved fit measures"><MeasureCard measure={snapshot.evidence_measure} tone="evidence" /><MeasureCard measure={snapshot.keyword_measure} tone="terms" /></section>
      <KeywordOverview snapshot={snapshot} /></>}
      {!draft ? <section className="start-panel"><div>{actionError && <div role="alert" className="inline-error">{actionError}</div>}<p className="eyebrow">Protected working copy</p><h2>Start a job-specific draft</h2><p>The source CV remains unchanged. Only exact, verified passages can receive proposals.</p></div><button className="button button--primary" disabled={busy === "create"} onClick={startDraft}>{busy === "create" ? "Preparing…" : "Start tailoring"}</button></section> :
        <section className="workspace" aria-label="CV tailoring workspace">
          <div className="suggestions-pane">
            <div className="workspace-heading">
              <div><h2>Suggested changes</h2><p>{pending} pending · {accepted} accepted</p></div>
              <button className="button button--danger" disabled={!!busy} onClick={removeDraft}>Discard draft</button>
            </div>
            {actionError && <div className="inline-error" role="alert">{actionError}</div>}
            <div className="suggestion-list">{suggestions?.length ? suggestions.map((suggestion, index) => <SuggestionCard initiallyOpen={index === firstPending} key={suggestion.id} suggestion={suggestion} busy={!!busy} onUpdate={(state, edited) => changeSuggestion(suggestion, state, edited)} />) : <div className="empty-state"><h3>No targeted edit yet</h3><p>Check the missing terms or keep your current wording.</p></div>}</div>
          </div>
          <div className="preview-pane">
            <div className="preview-toolbar">
              <div>
                <h2>{showingSource ? "Original source CV" : "Working copy"}</h2>
                <details className="preview-help"><summary>About this preview</summary>Word formatting and page breaks may differ. Your original CV stays unchanged.</details>
              </div>
              <div className="preview-actions">
                <button className="button" onClick={() => {setCompare(false); setShowingSource(value => !value);}}>{showingSource ? "Show working copy" : "Show source"}</button>
                <button className="button" aria-pressed={compare} onClick={() => {setShowingSource(false);setCompare(!compare);}}>Compare</button>
                <button className={`button button--primary button--download${busy === "download" ? " button--busy" : ""}`} aria-busy={busy === "download"} aria-describedby="download-status" title={draft.download_message} disabled={!draft.download_available || !!busy} onClick={downloadWorkingCopy}>{busy === "download" ? "Preparing DOCX…" : "Download tailored DOCX"}</button>
              </div>
            </div>
            <p id="download-status" className={`download-message ${draft.download_available ? "download-message--ready" : ""}`}>{draft.download_message}</p>
            {draft.layout_check&&<button type="button" className="button" disabled={!!busy} onClick={checkLayout}>{busy==="layout"?"Checking in Word…":"Check Word layout"}</button>}
            {saved && <p role="status">Saved with this job. <a href={`/jobs/${snapshot.job.id}`}>View versions</a></p>}
        {compare && <div className="studio-diff">{accepted ? draft.suggestions.filter(s => s.action_state === "accepted").map(s => <div key={s.id}><strong>{s.section_name}</strong><del>{s.original_text}</del><ins>{s.current_text}</ins></div>) : "Accept a change to compare it with the original."}</div>}
        <div className="preview-scroll"><DocumentPreview sections={previewSections} showingSource={showingSource} /></div></div></section>}
      <details className="recommendation-detail"><summary>Why this CV was recommended</summary><p>{snapshot.recommended_cv.explanation}</p></details>
    </main></>;
}

function StudioLoader({ routeJobId }: { routeJobId?: number }) {
  const [snapshot, setSnapshot] = useState<StudioSnapshot | null>(null);
  const [draft, setDraft] = useState<TailoringDraft | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<StudioApiError | null>(null);
  useEffect(() => {
    let active = true;
    const jobId = routeJobId ?? currentJobId();
    Promise.all([loadStudio(jobId), loadDraft(jobId)]).then(([loadedSnapshot, loadedDraft]) => {
      if (active) { setSnapshot(loadedSnapshot); setDraft(loadedDraft); setReady(true); }
    }).catch((reason: unknown) => {
      if (active) setError(reason instanceof StudioApiError ? reason : new StudioApiError("REQUEST_FAILED", "The workspace could not be loaded."));
    });
    return () => { active = false; };
  }, [routeJobId, attempt]);
  if (error) return <ErrorView error={error} jobId={routeJobId ?? currentJobId()} retry={() => { setError(null); setAttempt(a => a+1); }} />;
  if (!ready || !snapshot) return <LoadingView />;
  return <StudioView snapshot={snapshot} initialDraft={draft} />;
}

function currentRoute(): string {
  return window.location.pathname.replace(/\/$/, "") || "/";
}

function LegacyApplicationRedirect({ applicationId }: { applicationId: number }) {
  useEffect(() => { loadApplication(applicationId).then((application) => { window.history.replaceState({}, "", `/jobs/${application.job_id}${window.location.search}`); window.dispatchEvent(new PopStateEvent("popstate")); }).catch(() => undefined); }, [applicationId]);
  return <main className="page-shell" aria-live="polite"><div className="loading-card"><strong>Opening job</strong></div></main>;
}

function LegacyJobApplicationRedirect({ jobId }: { jobId: number }) {
  useEffect(() => { window.history.replaceState({}, "", `/jobs/${jobId}${window.location.search}`); window.dispatchEvent(new PopStateEvent("popstate")); }, [jobId]);
  return <main className="page-shell" aria-live="polite"><div className="loading-card"><strong>Opening job</strong></div></main>;
}

export default function App() {
  const [route, setRoute] = useState(currentRoute);
  useEffect(() => {
    let previous = window.location.href;
    const updateRoute = (event:PopStateEvent) => {
      if (event.isTrusted && !window.dispatchEvent(new Event("workspace-leave",{cancelable:true}))) {
        window.history.pushState({}, "", previous);
        return;
      }
      previous = window.location.href;
      setRoute(currentRoute());
    };
    window.addEventListener("popstate", updateRoute);
    return () => window.removeEventListener("popstate", updateRoute);
  }, []);

  const reviewMatch = route.match(/^\/jobs\/new\/(\d+)\/review$/);
  const tailorMatch = route.match(/^\/jobs\/(\d+)\/tailor$/);
  const cvMatch = route.match(/^\/jobs\/(\d+)\/cv$/);
  const detailMatch = route.match(/^\/jobs\/(\d+)$/);
  const cvDetailMatch = route.match(/^\/cv-library\/(\d+)$/);
  const researchMatch = route.match(/^\/jobs\/(\d+)\/research$/);
  const applicationMatch = route.match(/^\/applications\/(\d+)$/);
  const legacyStudio = route === "/" && new URLSearchParams(window.location.search).has("job");
  const scopedApplication = route.match(/^\/jobs\/(\d+)\/application$/);
  const letterMatch = route.match(/^\/jobs\/(\d+)\/letter$/);
  const finalMatch = route.match(/^\/jobs\/(\d+)\/review$/);
  const workspace = detailMatch || tailorMatch || cvMatch || researchMatch || letterMatch || finalMatch;
  if (scopedApplication) return <AppShell><LegacyJobApplicationRedirect jobId={Number(scopedApplication[1])} /></AppShell>;
  if (workspace || legacyStudio) {
    const id = workspace ? Number(workspace[1]) : currentJobId();
    const tab = finalMatch ? "review" : detailMatch || cvMatch ? "" : researchMatch ? "research" : letterMatch ? "letter" : "tailor";
    return <AppShell><JobWorkspace key={id} jobId={id} tab={tab}>
      {tab === "review" ? <FinalReview jobId={id}/> : tab === "research" ? <ResearchPage jobId={id} /> : tab === "letter" ? <LetterStudio jobId={id}/> : tab === "tailor" ? <StudioLoader routeJobId={id} /> : null}
    </JobWorkspace></AppShell>;
  }
  if (applicationMatch) return <AppShell><LegacyApplicationRedirect applicationId={Number(applicationMatch[1])} /></AppShell>;
  let page: React.ReactNode;
  if (route === "/" || route === "/overview") page = <OverviewPage />;
  else if (route === "/jobs") page = <JobsPage />;
  else if (route === "/applications") page = <ApplicationsPage />;
  else if (route === "/ai-settings") page = <AiSettings />;
  else if (route === "/cv-library") page = <CvLibraryPage />;
  else if (cvDetailMatch) page = <CvDetailPage key={route} cvId={Number(cvDetailMatch[1])} />;
  else if (route === "/jobs/new") page = <JobsPage />;
  else if (reviewMatch) page = <ReviewJobPage intakeId={Number(reviewMatch[1])} />;
  else page = <main className="page-shell"><section className="error-card"><h1>Page not found</h1><p>This v2 page is not available.</p></section></main>;
  return <AppShell>{page}</AppShell>;
}
