import { useEffect, useState } from "react";
import { loadStudio, StudioApiError } from "./api";
import type { Measure, StudioSnapshot } from "./types";
import "./styles.css";

function currentJobId(): number {
  const raw = new URLSearchParams(window.location.search).get("job");
  const parsed = Number(raw ?? "1");
  return Number.isInteger(parsed) && parsed > 0 ? parsed : 1;
}

function MeasureCard({ measure, tone }: { measure: Measure; tone: "evidence" | "terms" }) {
  const count = measure.available
    ? `${measure.numerator} of ${measure.denominator}`
    : "Unavailable";
  const value = measure.available && measure.value !== null ? `${measure.value}%` : "—";
  return (
    <article className={`measure-card measure-card--${tone}`}>
      <div>
        <p className="eyebrow">{tone === "evidence" ? "Evidence review" : "Keyword measure"}</p>
        <h2>{measure.label}</h2>
      </div>
      <div className="measure-card__value" aria-label={`${measure.label}: ${value}`}>
        {value}
      </div>
      <p className="measure-card__count">{count}</p>
      <p className="muted">{measure.note}</p>
    </article>
  );
}

function LoadingView() {
  return (
    <main className="page-shell" aria-live="polite">
      <div className="loading-card">
        <span className="spinner" aria-hidden="true" />
        <div>
          <strong>Loading saved review</strong>
          <p>Reading the isolated v2 development database…</p>
        </div>
      </div>
    </main>
  );
}

function ErrorView({ error }: { error: StudioApiError }) {
  return (
    <main className="page-shell">
      <section className="error-card" role="alert">
        <p className="eyebrow">{error.code.replaceAll("_", " ")}</p>
        <h1>This job is not ready to open</h1>
        <p>{error.message}</p>
        <p className="muted">V2 will not choose another CV automatically.</p>
      </section>
    </main>
  );
}

function StudioView({ snapshot }: { snapshot: StudioSnapshot }) {
  const visibleSections = snapshot.sections.filter((section) => section.items.length > 0);
  return (
    <>
      <header className="topbar">
        <div className="brand-mark" aria-hidden="true">A</div>
        <div>
          <strong>AI Job Assistant</strong>
          <span>CV Studio · read-only foundation</span>
        </div>
        <span className="mode-pill">Source protected</span>
      </header>

      <main className="page-shell">
        {snapshot.warnings.length > 0 && (
          <aside className="warning-panel" role="status">
            <strong>Review may be stale</strong>
            <ul>{snapshot.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
          </aside>
        )}

        <section className="hero">
          <div>
            <p className="eyebrow">Saved job · #{snapshot.job.id}</p>
            <h1>{snapshot.job.title}</h1>
            <p className="hero__company">{snapshot.job.company}</p>
            <div className="metadata">
              <span>{snapshot.job.location ?? "Location not recorded"}</span>
              <span>{snapshot.job.application_status ?? "Application status not recorded"}</span>
            </div>
          </div>
          <div className="review-state">
            <span className={`status-dot status-dot--${snapshot.state}`} />
            {snapshot.state === "ready" ? "Saved review current" : "Saved review needs attention"}
          </div>
        </section>

        <section className="measure-grid" aria-label="Saved fit measures">
          <MeasureCard measure={snapshot.evidence_measure} tone="evidence" />
          <MeasureCard measure={snapshot.keyword_measure} tone="terms" />
        </section>

        <section className="recommendation-panel">
          <div className="recommendation-panel__heading">
            <div>
              <p className="eyebrow">Recommended starting CV</p>
              <h2>{snapshot.recommended_cv.name}</h2>
              <p className="muted">
                {[snapshot.recommended_cv.target_domain, snapshot.recommended_cv.source_filename]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            </div>
            <span className="read-only-pill">Read only</span>
          </div>
          <details>
            <summary>Why this CV was recommended</summary>
            <p>{snapshot.recommended_cv.explanation}</p>
            {snapshot.review_saved_at && (
              <p className="muted">Saved review: {snapshot.review_saved_at}</p>
            )}
          </details>
        </section>

        <section className="document-panel">
          <div className="section-heading">
            <div>
              <p className="eyebrow">Current source content</p>
              <h2>CV sections</h2>
            </div>
            <p>No edits are available in this foundation release.</p>
          </div>
          <div className="section-list">
            {visibleSections.map((section, index) => (
              <details key={`${section.name}-${index}`} open={index < 2}>
                <summary>
                  <span>{section.name}</span>
                  <span>{section.items.length} item{section.items.length === 1 ? "" : "s"}</span>
                </summary>
                <div className="section-content">
                  {section.items.map((item, itemIndex) =>
                    item.type === "Bullet" ? (
                      <div className="cv-bullet" key={itemIndex}>
                        <span aria-hidden="true" />
                        <p>{item.text}</p>
                      </div>
                    ) : item.type === "Entry" ? (
                      <h3 key={itemIndex}>{item.text}</h3>
                    ) : (
                      <p key={itemIndex}>{item.text}</p>
                    ),
                  )}
                </div>
              </details>
            ))}
          </div>
        </section>
      </main>
    </>
  );
}

export default function App() {
  const [snapshot, setSnapshot] = useState<StudioSnapshot | null>(null);
  const [error, setError] = useState<StudioApiError | null>(null);

  useEffect(() => {
    let active = true;
    loadStudio(currentJobId())
      .then((result) => active && setSnapshot(result))
      .catch((reason: unknown) => {
        if (!active) return;
        setError(
          reason instanceof StudioApiError
            ? reason
            : new StudioApiError("REQUEST_FAILED", "The saved review could not be loaded."),
        );
      });
    return () => {
      active = false;
    };
  }, []);

  if (error) return <ErrorView error={error} />;
  if (!snapshot) return <LoadingView />;
  return <StudioView snapshot={snapshot} />;
}
