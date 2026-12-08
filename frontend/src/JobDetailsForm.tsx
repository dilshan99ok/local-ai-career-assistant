import { FormEvent, useState } from "react";
import type { DetectedJobDetail, JobDetailsOptions } from "./types";

export type JobDetailsFormValues = { title: string; company: string; location: string; state_territory: string; work_mode: string; field: string };
export type DetectionProposal = { state_territory: DetectedJobDetail; work_mode: DetectedJobDetail; field: DetectedJobDetail; location: DetectedJobDetail };

type Props = {
  values: JobDetailsFormValues;
  options: JobDetailsOptions;
  sources?: { state_territory?: string | null; work_mode?: string | null; field?: string | null };
  arrangementNote?: string | null;
  onChange: (key: keyof JobDetailsFormValues, value: string) => void;
  onSubmit: (event: FormEvent) => void;
  onCancel?: () => void;
  onDetect?: () => void;
  detecting?: boolean;
  saving?: boolean;
  proposal?: DetectionProposal | null;
  onApplyDetection?: (fields: string[], overwrite: boolean) => void;
  onCancelDetection?: () => void;
  applying?: boolean;
  detectionError?: string | null;
  onRetryApply?: () => void;
  noChanges?: boolean;
  noChangesNote?: string | null;
};

const labels: Record<string, string> = { location: "Location", state_territory: "State or territory", work_mode: "Work arrangement", field: "Field" };

export function JobDetailsForm({ values, options, sources, arrangementNote, onChange, onSubmit, onCancel, onDetect, detecting, saving, proposal, onApplyDetection, onCancelDetection, applying, detectionError, onRetryApply, noChanges, noChangesNote }: Props) {
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const rows = proposal ? (["location", "state_territory", "work_mode", "field"] as const).filter((key) => proposal[key]).map((key) => ({ key, item: proposal[key] })) : [];
  function toggle(key: string, value: boolean) { setChecked((current) => ({ ...current, [key]: value })); }
  return <>
    <form onSubmit={onSubmit} className="job-form review-grid">
      <label>Job title<input required value={values.title} onChange={(e) => onChange("title", e.target.value)} /></label>
      <label>Company<input required value={values.company} onChange={(e) => onChange("company", e.target.value)} /></label>
      <label>Location<input value={values.location} onChange={(e) => onChange("location", e.target.value)} /></label>
      <label>{labels.state_territory}<select value={values.state_territory} onChange={(e) => onChange("state_territory", e.target.value)}><option value="">Not set</option>{options.states.map((value) => <option key={value} value={value}>{value}</option>)}</select>{sources?.state_territory === "auto" && values.state_territory && <small className="auto-label">Auto</small>}</label>
      <label>{labels.work_mode}<select value={values.work_mode || "Unknown"} onChange={(e) => onChange("work_mode", e.target.value)}><option value="Unknown">Unknown</option>{options.work_arrangements.filter((value) => value !== "Unknown").map((value) => <option key={value} value={value}>{value}</option>)}</select>{sources?.work_mode === "auto" && values.work_mode && values.work_mode !== "Unknown" && <small className="auto-label">Auto</small>}{arrangementNote && <small className="muted">Previously saved as: {arrangementNote}</small>}</label>
      <label>{labels.field}<select value={values.field} onChange={(e) => onChange("field", e.target.value)}><option value="">Not set</option>{options.fields.map((value) => <option key={value} value={value}>{value}</option>)}</select>{sources?.field === "auto" && <small className="auto-label">Auto</small>}</label>
      <div className="form-actions full-width"><button type="submit" className="button button--primary" disabled={saving || noChanges} title={noChanges ? "No changes to save" : undefined}>{saving ? "Saving…" : "Save details"}</button>{onCancel && <button type="button" className="button" onClick={onCancel}>Cancel</button>}{onDetect && <button type="button" className="button button--quiet" onClick={onDetect} disabled={detecting}>{detecting ? "Checking…" : "Detect details"}</button>}{noChangesNote && <small className="no-change-note">{noChangesNote}</small>}</div>
    </form>
    {proposal && <section className="detection-preview" aria-label="Detected details preview"><h3>Detected details</h3><p className="muted">Review proposed changes before applying them.</p>{rows.map(({ key, item }) => { const selected = checked[key] ?? (item.will_change && !item.would_overwrite_user_value && item.confidence !== "low"); const current = key === "work_mode" ? (item.current || "Unknown") : (item.current || "Not set"); const proposed = key === "state_territory" && item.state_storage === "unavailable" ? "Storage unavailable" : (item.proposed || "No suggestion"); return <div className="detection-row" key={key}><label><input type="checkbox" checked={selected} disabled={!item.will_change} onChange={(e) => toggle(key, e.target.checked)} />{labels[key]}</label><span>{current}</span><span>→ {proposed}{item.evidence && <small className="detection-evidence">Evidence: {item.evidence}</small>}</span><span>{item.will_change ? `${item.reason} · ${item.confidence}` : <><span className="muted">No suggestion</span><small className="detection-reason">{item.reason}</small></>}{item.confidence === "low" && item.will_change && <em className="muted"> · Low confidence</em>}{item.would_overwrite_user_value && <em className="muted"> · You set this</em>}</span></div>; })}{detectionError && <div className="inline-error" role="alert">{detectionError}<button type="button" className="button button--quiet" onClick={onRetryApply}>Retry</button></div>}<div className="form-actions"><button type="button" className="button button--primary" disabled={applying || !rows.some(({ key, item }) => (checked[key] ?? (item.will_change && !item.would_overwrite_user_value && item.confidence !== "low")) && item.will_change)} onClick={() => onApplyDetection?.(rows.filter(({ key, item }) => (checked[key] ?? (item.will_change && !item.would_overwrite_user_value && item.confidence !== "low")) && item.will_change).map(({ key }) => key), rows.some(({ key, item }) => item.would_overwrite_user_value && (checked[key] ?? false)))}>{applying ? "Applying…" : "Apply selected"}</button><button type="button" className="button" onClick={onCancelDetection}>Cancel</button></div></section>}
  </>;
}
