import { FormEvent, useEffect, useState } from "react";
import { deleteApplication, formatApiError, updateApplication } from "./api";
import type { Application } from "./types";
import { ReminderControls, ReminderNotice, type ReminderNoticeState } from "./Dashboard";

export const APPLICATION_STATUSES = ["Applied", "In progress", "Interview", "Offer", "Rejected", "Withdrawn"];

export function ApplicationCard({ application, onSaved, onDeleted, onNotice }: { application: Application | null; onSaved: (application: Application) => void; onDeleted: () => void; onNotice: (notice: ReminderNoticeState | null) => void }) {
  const [form, setForm] = useState({ current_status: application?.current_status || "Applied", notes: application?.notes || "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(false);
  useEffect(() => { setForm({ current_status: application?.current_status || "Applied", notes: application?.notes || "" }); }, [application?.id, application?.current_status, application?.notes]);
  if (!application) return <section className="detail-card application-card"><div className="detail-card__heading"><h2>Application</h2></div><p className="muted">Not applied yet</p></section>;
  const currentApplication = application;
  const changed = form.current_status !== currentApplication.current_status || form.notes !== (currentApplication.notes || "");
  function set(key: keyof typeof form, value: string) { setForm((current) => ({ ...current, [key]: value })); }
  async function save(event: FormEvent) { event.preventDefault(); if (!changed || busy) return; setBusy(true); setError(""); try { onSaved(await updateApplication(currentApplication.id, { current_status: form.current_status, notes: form.notes })); } catch (reason) { setError(formatApiError(reason, "The application could not be saved.")); } finally { setBusy(false); } }
  async function remove() { setBusy(true); setError(""); try { await deleteApplication(currentApplication.id); setDeleting(false); onDeleted(); } catch (reason) { setError(formatApiError(reason, "The application could not be deleted.")); setBusy(false); } }
  return <section className="detail-card application-card"><div className="detail-card__heading"><h2>Application</h2><span className="status-chip">{application.current_status}</span></div><form className="application-card__form" onSubmit={save}><label>Status<select value={form.current_status} onChange={(event) => set("current_status", event.target.value)}>{APPLICATION_STATUSES.map((status) => <option key={status}>{status}</option>)}</select></label><label>Notes<textarea rows={4} value={form.notes} onChange={(event) => set("notes", event.target.value)} /></label>{error && <p className="inline-error" role="alert">{error}</p>}<div className="application-card__actions"><button className="button button--primary" disabled={!changed || busy} title={!changed ? "No changes to save" : undefined}>Save application</button>{!changed && <span className="no-change-note">No changes to save</span>}</div></form><div className="application-card__followup"><strong>{application.follow_up_date ? "Follow-up" : application.reminder_state === "stopped" ? "Reminders stopped" : "No reminder"}</strong>{application.follow_up_date && <span className="muted">{application.follow_up_date}</span>}<ReminderControls applicationId={application.id} followUpDate={application.follow_up_date} reminderState={application.reminder_state} onChanged={() => undefined} onRemoved={(previousDate) => onNotice({ applicationId: application.id, jobTitle: application.job_title, previousDate })} /></div><div className="application-card__more"><button className="button button--quiet" onClick={() => setDeleting(true)}>More</button></div>{deleting && <div className="reminder-confirm" role="dialog" aria-label="Delete application"><p>Delete this application? The job stays saved.</p><button className="button button--danger" disabled={busy} onClick={remove}>Delete</button><button className="button" disabled={busy} onClick={() => setDeleting(false)}>Cancel</button></div>}</section>;
}
