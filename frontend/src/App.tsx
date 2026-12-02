import { useEffect, useMemo, useState } from "react";
import { createDraft, discardDraft, downloadDraft, loadDraft, loadStudio, StudioApiError, updateSuggestion } from "./api";
import type { CvSection, Measure, StudioSnapshot, TailoringDraft, TailoringSuggestion } from "./types";
import "./styles.css";

function currentJobId(): number {
  const parsed = Number(new URLSearchParams(window.location.search).get("job") ?? "1");
  return Number.isInteger(parsed) && parsed > 0 ? parsed : 1;
}

function MeasureCard({ measure, tone }: { measure: Measure; tone: "evidence" | "terms" }) {
  const count = measure.available ? `${measure.numerator} of ${measure.denominator}` : "Unavailable";
  const value = measure.available && measure.value !== null ? `${measure.value}%` : "—";
  return <article className={`measure-card measure-card--${tone}`}>
    <p className="eyebrow">{tone === "evidence" ? "Evidence review" : "Term detection"}</p>
    <div className="measure-card__row"><div><h2>{measure.label}</h2><p className="measure-card__count">{count}</p></div><strong aria-label={`${measure.label}: ${value}`}>{value}</strong></div>
    <p className="muted">{measure.note}</p>
  </article>;
}

function LoadingView() {
  return <main className="page-shell" aria-live="polite"><div className="loading-card"><span className="spinner" aria-hidden="true" /><div><strong>Opening tailoring workspace</strong><p>Loading the saved job and source CV…</p></div></div></main>;
}

function ErrorView({ error }: { error: StudioApiError }) {
  return <main className="page-shell"><section className="error-card" role="alert"><p className="eyebrow">{error.code.replaceAll("_", " ")}</p><h1>This workspace could not be opened</h1><p>{error.message}</p><p className="muted">V2 will not choose another CV or invent replacement evidence.</p></section></main>;
}

function KeywordOverview({ snapshot }: { snapshot: StudioSnapshot }) {
  const matched = snapshot.keyword_terms.filter((term) => term.state === "matched");
  const missing = snapshot.keyword_terms.filter((term) => term.state === "missing");
  return <section className="keyword-panel" aria-labelledby="keyword-heading">
    <div className="panel-heading"><div><p className="eyebrow">Plain-language term check</p><h2 id="keyword-heading">Job terms in this CV</h2></div><p>Term presence only—not proof of experience or a hiring prediction.</p></div>
    <div className="keyword-groups">
      <div><h3>Found · {matched.length}</h3><div className="chips">{matched.length ? matched.map((term) => <span className="chip chip--matched" key={term.label}>{term.label}</span>) : <span className="muted">No requested terms detected.</span>}</div></div>
      <div><h3>Missing · {missing.length}</h3><div className="chips">{missing.length ? missing.map((term) => <span className="chip chip--missing" key={term.label}>{term.label}</span>) : <span className="muted">No missing terms detected.</span>}</div></div>
    </div>
  </section>;
}

function SuggestionCard({ suggestion, busy, onUpdate }: { suggestion: TailoringSuggestion; busy: boolean; onUpdate: (state: "pending" | "accepted" | "rejected", edited?: string) => Promise<void> }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(suggestion.current_text);
  const supported = suggestion.support_state === "supported";
  useEffect(() => setText(suggestion.current_text), [suggestion.current_text]);
  return <article className={`suggestion-card suggestion-card--${suggestion.action_state}`}>
    <div className="suggestion-card__top"><div><p className="suggestion-location">{suggestion.section_name}</p><h3>{suggestion.job_target}</h3></div><div className="status-chips"><span className={`status-chip status-chip--${suggestion.support_state}`}>{supported ? "Evidence checked" : suggestion.support_state === "ambiguous" ? "Target ambiguous" : suggestion.review_required ? "Review required" : "Needs your input"}</span><span className={`status-chip status-chip--${suggestion.action_state}`}>{suggestion.action_state}</span></div></div>
    {supported ? <div className="comparison" aria-label="Original and proposed wording">
      <div><span>Original</span><p>{suggestion.original_text}</p></div>
      <div className="comparison__proposed"><span>Proposed</span>{editing ? <textarea aria-label="Edit proposed wording" value={text} onChange={(event) => setText(event.target.value)} rows={4} /> : <p>{suggestion.current_text}</p>}</div>
    </div> : <div className="needs-input"><strong>{suggestion.review_required ? "Review required before this wording can be used." : "No claim has been drafted."}</strong><p>{suggestion.review_note ?? suggestion.clarification ?? "The source passage could not be targeted safely."}</p>{suggestion.review_note && suggestion.clarification && <p><strong>What to confirm:</strong> {suggestion.clarification}</p>}</div>}
    <details className="evidence-details"><summary>Why this suggestion</summary><p>{suggestion.reason}</p><dl><div><dt>Source evidence</dt><dd>{suggestion.evidence_text}</dd></div><div><dt>Location</dt><dd>{suggestion.evidence_location}</dd></div></dl><p className={`export-note export-note--${suggestion.export_state}`}>{suggestion.export_reason}</p></details>
    <div className="card-actions">
      {supported && suggestion.action_state !== "accepted" && !editing && <button className="button button--primary" disabled={busy} onClick={() => onUpdate("accepted", suggestion.current_text)}>Accept</button>}
      {supported && suggestion.action_state !== "rejected" && !editing && <button className="button" disabled={busy} onClick={() => setEditing(true)}>Edit</button>}
      {editing && <><button className="button button--primary" disabled={busy} onClick={async () => { await onUpdate("pending", text); setEditing(false); }}>Save edit</button><button className="button button--quiet" disabled={busy} onClick={() => { setText(suggestion.current_text); setEditing(false); }}>Cancel</button></>}
      {suggestion.action_state !== "rejected" && !editing && <button className="button button--quiet" disabled={busy} onClick={() => onUpdate("rejected")}>Reject</button>}
      {suggestion.action_state !== "pending" && !editing && <button className="button" disabled={busy} onClick={() => onUpdate("pending", suggestion.current_text)}>Reopen</button>}
    </div>
  </article>;
}

function DocumentPreview({ sections, showingSource }: { sections: CvSection[]; showingSource: boolean }) {
  return <article className="preview-paper" aria-label={showingSource ? "Source CV preview" : "Working CV preview"}>
    <header><p>{showingSource ? "Protected source" : "Job-specific working copy"}</p><span>{showingSource ? "Unchanged" : "Preview only"}</span></header>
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
  const accepted = draft?.suggestions.filter((item) => item.action_state === "accepted").length ?? 0;
  const pending = draft?.suggestions.filter((item) => item.action_state === "pending").length ?? 0;
  const previewSections = useMemo(() => showingSource || !draft ? snapshot.sections : draft.preview_sections, [showingSource, draft, snapshot.sections]);

  async function startDraft() {
    setBusy("create"); setActionError(null);
    try { setDraft(await createDraft(snapshot.job.id)); }
    catch (error) { setActionError(error instanceof Error ? error.message : "The draft could not be created."); }
    finally { setBusy(null); }
  }
  async function changeSuggestion(suggestion: TailoringSuggestion, state: "pending" | "accepted" | "rejected", edited?: string) {
    setBusy(suggestion.id); setActionError(null);
    try { setDraft(await updateSuggestion(snapshot.job.id, suggestion.id, state, edited)); setShowingSource(false); }
    catch (error) { setActionError(error instanceof Error ? error.message : "The suggestion could not be updated."); }
    finally { setBusy(null); }
  }
  async function removeDraft() {
    if (!window.confirm("Discard this job-specific draft? The protected source CV will not be changed.")) return;
    setBusy("discard"); setActionError(null);
    try { await discardDraft(snapshot.job.id); setDraft(null); setShowingSource(false); }
    catch (error) { setActionError(error instanceof Error ? error.message : "The draft could not be discarded."); }
    finally { setBusy(null); }
  }
  async function downloadWorkingCopy() {
    setBusy("download"); setActionError(null);
    try { await downloadDraft(snapshot.job.id); }
    catch (error) { setActionError(error instanceof Error ? error.message : "The DOCX could not be downloaded."); }
    finally { setBusy(null); }
  }

  return <><header className="topbar"><div className="brand-mark" aria-hidden="true">A</div><div><strong>AI Job Assistant</strong><span>Job-specific CV tailoring</span></div><span className="mode-pill">Source protected</span></header>
    <main className="page-shell">
      {snapshot.warnings.length > 0 && <aside className="warning-panel" role="status"><strong>Review may be stale</strong><ul>{snapshot.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul></aside>}
      <section className="hero"><div><p className="eyebrow">Saved job · #{snapshot.job.id}</p><h1>{snapshot.job.title}</h1><p className="hero__company">{snapshot.job.company}</p><div className="metadata"><span>{snapshot.job.location ?? "Location not recorded"}</span><span>{snapshot.job.application_status ?? "Status not recorded"}</span><span>Source: {snapshot.recommended_cv.name}</span></div></div><div className="review-state"><span className={`status-dot status-dot--${snapshot.state}`} />{snapshot.state === "ready" ? "Saved review current" : "Review needs attention"}</div></section>
      <section className="measure-grid" aria-label="Saved fit measures"><MeasureCard measure={snapshot.evidence_measure} tone="evidence" /><MeasureCard measure={snapshot.keyword_measure} tone="terms" /></section>
      <KeywordOverview snapshot={snapshot} />
      {!draft ? <section className="start-panel"><div><p className="eyebrow">Protected working copy</p><h2>Start a job-specific draft</h2><p>The source CV remains unchanged. Only exact, verified passages can receive proposals.</p></div><button className="button button--primary" disabled={busy === "create"} onClick={startDraft}>{busy === "create" ? "Preparing…" : "Start tailoring"}</button></section> :
        <section className="workspace" aria-label="CV tailoring workspace"><div className="suggestions-pane"><div className="workspace-heading"><div><p className="eyebrow">Prioritized review</p><h2>Suggested changes</h2><p>{pending} pending · {accepted} accepted</p></div><button className="button button--danger" disabled={busy === "discard"} onClick={removeDraft}>Discard draft</button></div>{actionError && <div className="inline-error" role="alert">{actionError}</div>}<div className="suggestion-list">{draft.suggestions.length ? draft.suggestions.map((suggestion) => <SuggestionCard key={suggestion.id} suggestion={suggestion} busy={busy === suggestion.id} onUpdate={(state, edited) => changeSuggestion(suggestion, state, edited)} />) : <div className="empty-state"><h3>No safe proposal is available</h3><p>The saved review did not provide a verified, uniquely targeted wording change.</p></div>}</div></div><div className="preview-pane"><div className="preview-toolbar"><div><p className="eyebrow">Simplified content preview</p><h2>{showingSource ? "Original source CV" : "Working copy"}</h2><p id="download-status">This preview does not reproduce the source DOCX typography or page layout.</p></div><div className="preview-actions"><button className="button" onClick={() => setShowingSource((value) => !value)}>{showingSource ? "Show working copy" : "Show source"}</button><button className="button button--primary" aria-describedby="download-status" title={draft.download_message} disabled={!draft.download_available || busy === "download"} onClick={downloadWorkingCopy}>{busy === "download" ? "Preparing DOCX…" : "Download tailored DOCX"}</button></div></div><p className={`download-message ${draft.download_available ? "download-message--ready" : ""}`}>{draft.download_message}</p><div className="preview-scroll"><DocumentPreview sections={previewSections} showingSource={showingSource} /></div></div></section>}
      <details className="recommendation-detail"><summary>Why this CV was recommended</summary><p>{snapshot.recommended_cv.explanation}</p></details>
    </main></>;
}

export default function App() {
  const [snapshot, setSnapshot] = useState<StudioSnapshot | null>(null);
  const [draft, setDraft] = useState<TailoringDraft | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<StudioApiError | null>(null);
  useEffect(() => {
    let active = true;
    const jobId = currentJobId();
    Promise.all([loadStudio(jobId), loadDraft(jobId)]).then(([loadedSnapshot, loadedDraft]) => {
      if (active) { setSnapshot(loadedSnapshot); setDraft(loadedDraft); setReady(true); }
    }).catch((reason: unknown) => {
      if (active) setError(reason instanceof StudioApiError ? reason : new StudioApiError("REQUEST_FAILED", "The workspace could not be loaded."));
    });
    return () => { active = false; };
  }, []);
  if (error) return <ErrorView error={error} />;
  if (!ready || !snapshot) return <LoadingView />;
  return <StudioView snapshot={snapshot} initialDraft={draft} />;
}
