import { FormEvent, useEffect, useRef, useState } from "react";
import { applyDetectedDetails, detectJobDetails, loadJobDetailsOptions } from "./api";
import { JobDetailsForm } from "./JobDetailsForm";
import { RecruiterCard } from "./RecruiterCard";
import { requestAddJob } from "./AddJobDialog";
import { AddJobDialog } from "./AddJobDialog";
import { AddJobFlow } from "./AddJobFlow";
import {
  analyseJob,
  analyseJobIntake,
  confirmJobIntake,
  createJobIntake,
  loadJob,
  loadJobAnalysis,
  loadJobIntake,
  loadDescriptionCorrection,
  acceptDescriptionCorrection,
  loadJobs,
  loadCvLibrary,
  loadResearch,
  loadStudio,
  loadApplications,
  loadDashboardSummary,
  loadApplication,
  markFollowedUp,
  removeFollowUp,
  setReminder,
  removeReminder,
  updateApplication,
  deleteApplication,
  StudioApiError,
  updateJobIntake,
  updateJob,
  updateJobAnalysis,
} from "./api";
import type { Application, Criterion, CvLibraryItem, DashboardAttention, DashboardSummary, DescriptionCorrection, JobAnalysis, JobDetail, JobIntake, JobListItem, ResearchWorkspace, StudioSnapshot, WorkRightsFinding } from "./types";

export function navigate(path: string) {
  if (!window.dispatchEvent(new Event("workspace-leave", { cancelable: true }))) return;
  window.history.pushState({}, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export function useUnsavedChanges(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    const unload = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    const leave = (event: Event) => { if (!window.confirm("Discard your unsaved edits?")) event.preventDefault(); };
    window.addEventListener("beforeunload", unload);
    window.addEventListener("workspace-leave", leave);
    return () => { window.removeEventListener("beforeunload", unload); window.removeEventListener("workspace-leave", leave); };
  }, [dirty]);
}

export function AppShell({ children }: { children: React.ReactNode }) {
  return <>
    <header className="topbar app-nav">
      <button className="brand-button" onClick={() => navigate("/overview")} aria-label="Open overview">
        <span className="brand-mark" aria-hidden="true">A</span>
        <span><strong>AI Job Assistant</strong><small>Jobs and CV tailoring</small></span>
      </button>
      <nav aria-label="Primary navigation">{[["Overview", "/overview"], ["Jobs", "/jobs"], ["Applications", "/applications"], ["CV Library", "/cv-library"]].map(([label, path]) => {
        const current = window.location.pathname === "/" ? (window.location.search.includes("job=") ? "/jobs" : "/overview") : window.location.pathname;
        return <a key={path} className="nav-link" href={path} aria-current={current === path || current.startsWith(path + "/") ? "page" : undefined}>{label}</a>;
      })}</nav>
    </header>
    {children}
    <AddJobDialog initiallyOpen={window.location.pathname === "/jobs/new"}><AddJobFlow onSaved={() => undefined} onClose={() => undefined} onBusyChange={() => undefined} onDirtyChange={() => undefined} /></AddJobDialog>
  </>;
}

export function JobHeader({ jobId, tab, job }: { jobId: number; tab: string; job?: JobListItem }) {
  const [saved, setSaved] = useState<JobDetail | null>(null);
  useEffect(() => {
    if (job) return;
    let active = true;
    const refresh = () => loadJob(jobId).then(value => { if (active) setSaved(value); }).catch(() => {});
    refresh();
    window.addEventListener("job-updated", refresh);
    return () => { active = false; window.removeEventListener("job-updated", refresh); };
  }, [jobId, job]);
  const details = job ?? saved;
  const base = `/jobs/${jobId}`;
  return <header className="job-header"><a className="back-link" href="/jobs">← Back to jobs</a>
    <h1>{details?.title || `Saved job #${jobId}`}</h1>
    {details && <><p>{details.company}</p><div className="metadata">{[details.location, details.state_territory, details.work_mode, details.application_status || "Not started"].filter(Boolean).map((item, i) => <span key={i}>{item}</span>)}</div></>}
    <nav className="context-nav" aria-label="Job navigation">{[["", "Overview"], ["tailor", "Tailor CV"]].map(([suffix,label]) => <a key={label} href={base + (suffix ? "/" + suffix : "")} aria-current={tab === suffix ? "page" : undefined}>{label}</a>)}</nav>
  </header>;
}

export function JobApplication({ jobId }: { jobId: number }) {
  const [application, setApplication] = useState<Application | null | undefined>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    loadApplications().then(items => { if (active) setApplication(items.find(item => item.job_id === jobId) ?? null); })
      .catch(reason => { if (active) setError(reason.message || "Applications could not be loaded."); });
    return () => { active = false; };
  }, [jobId]);
  if (error) return <PageError error={error} />;
  if (application === undefined) return <PageStatus label="Loading application" />;
  return application ? <ApplicationDetailPage applicationId={application.id} embedded /> : <main className="page-shell"><p>No application is saved for this job.</p></main>;
}

function PageStatus({ label }: { label: string }) {
  return <main className="page-shell" aria-live="polite"><div className="loading-card"><span className="spinner" aria-hidden="true" /><strong>{label}</strong></div></main>;
}

function PageError({ error, retry }: { error: string; retry?: () => void }) {
  return <section className="error-card" role="alert"><p className="eyebrow">Could not load</p><h1>Something went wrong</h1><p>{error}</p>{retry && <button className="button" onClick={retry}>Try again</button>}</section>;
}

export function JobsPage() {
  const [jobRefresh, setJobRefresh] = useState(0);
  const pageSize = 25;
  const readQuery = () => new URLSearchParams(window.location.search);
  const initial = readQuery();
  const allowedSorts = ["date", "title", "follow_up"];
  const initialSort = allowedSorts.includes(initial.get("sort") || "") ? initial.get("sort")! : "date";
  const naturalOrder = (value: string) => value === "date" ? "desc" : "asc";
  const initialOrder = initial.get("order") === "asc" || initial.get("order") === "desc" ? initial.get("order") as "asc" | "desc" : naturalOrder(initialSort);
  const initialPage = Number(initial.get("page"));
  const [jobs, setJobs] = useState<JobListItem[] | null>(null);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState(initial.get("search") || "");
  const [state, setState] = useState(initial.get("state") || "");
  const [workMode, setWorkMode] = useState(initial.get("work_mode") || "");
  const [field, setField] = useState(initial.get("field") || "");
  const [status, setStatus] = useState(initial.get("status") || "");
  const [sort, setSort] = useState(initialSort);
  const [order, setOrder] = useState<"asc" | "desc">(initialOrder);
  const [page, setPage] = useState(Number.isInteger(initialPage) && initialPage > 0 ? initialPage : 1);
  const [error, setError] = useState<string | null>(null);
  const requestRef = useRef<AbortController | null>(null);
  const writeQuery = (next: Record<string, string>, reset = false) => {
    const query = new URLSearchParams(window.location.search);
    Object.entries(next).forEach(([key, value]) => value ? query.set(key, value) : query.delete(key));
    if (reset) query.delete("page");
    const target = query.toString() ? `/jobs?${query.toString()}` : "/jobs";
    window.history.pushState({}, "", target);
    window.dispatchEvent(new PopStateEvent("popstate"));
  };
  useEffect(() => {
    const sync = () => {
      const query = readQuery();
      setSearch(query.get("search") || ""); setState(query.get("state") || ""); setWorkMode(query.get("work_mode") || "");
      const nextSort = allowedSorts.includes(query.get("sort") || "") ? query.get("sort")! : "date";
      const nextPage = Number(query.get("page"));
      setField(query.get("field") || ""); setStatus(query.get("status") || ""); setSort(nextSort); setOrder(query.get("order") === "asc" || query.get("order") === "desc" ? query.get("order") as "asc" | "desc" : naturalOrder(nextSort)); setPage(Number.isInteger(nextPage) && nextPage > 0 ? nextPage : 1);
    };
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, []);
  useEffect(() => {
    const timer = window.setTimeout(() => {
      const querySearch = readQuery().get("search") || "";
      if (querySearch !== search) writeQuery({ search }, true);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [search]);
  useEffect(() => {
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller; setJobs(null); setError(null);
    loadJobs({ search, state, work_mode: workMode, field, status, sort, order, page, page_size: pageSize }, controller.signal)
      .then((result) => { if (!controller.signal.aborted) { setJobs(result.items); setTotal(result.total); } })
      .catch((reason: unknown) => { if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Jobs could not be loaded."); });
    return () => { controller.abort(); };
  }, [search, state, workMode, field, status, sort, order, page, jobRefresh]);
  useEffect(() => { const refresh = () => setJobRefresh((value) => value + 1); window.addEventListener("job-saved", refresh); return () => window.removeEventListener("job-saved", refresh); }, []);
  const active = !!(search || state || workMode || field || status || sort !== "date");
  const clear = () => { window.history.pushState({}, "", "/jobs"); window.dispatchEvent(new PopStateEvent("popstate")); };
  const changeFilter = (key: string, value: string) => writeQuery({ [key]: value }, true);
  const changeSort = (key: string) => {
    const next = sort === key ? (order === "asc" ? "desc" : "asc") : naturalOrder(key);
    writeQuery({ sort: key, order: next }, true);
  };
  if (error) return <main className="page-shell"><PageError error={error} retry={() => window.location.reload()} /></main>;
  if (!jobs) return <PageStatus label="Loading jobs" />;
  return <main className="page-shell dashboard-page">
    <section className="page-heading"><div><h1>Jobs</h1></div><button className="button button--primary" onClick={requestAddJob}>Add job</button></section>
    <div className="list-controls"><input aria-label="Search jobs" placeholder="Search title, company or location" value={search} onChange={(event) => setSearch(event.target.value)} /><select aria-label="Filter state" value={state} onChange={(event) => changeFilter("state", event.target.value)}><option value="">All states</option>{["ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA", "Unknown"].map((item) => <option key={item}>{item}</option>)}</select><select className="jobs-filter--arrangement" aria-label="Filter work arrangement" value={workMode} onChange={(event) => changeFilter("work_mode", event.target.value)}><option value="">All arrangements</option>{["On-site", "Hybrid", "Remote", "Unclear", "Unknown"].map((item) => <option key={item}>{item}</option>)}</select><select aria-label="Filter field" value={field} onChange={(event) => changeFilter("field", event.target.value)}><option value="">All fields</option>{["Networking", "Cloud", "Cybersecurity", "IT Support", "Other"].map((item) => <option key={item}>{item}</option>)}</select><select aria-label="Filter application status" value={status} onChange={(event) => changeFilter("status", event.target.value)}><option value="">All statuses</option>{["Saved", "Applied", "In progress", "Interview", "Offer", "Rejected", "Withdrawn", "Archived", "Not started"].map((item) => <option key={item}>{item}</option>)}</select><select aria-label="Sort jobs" value={sort} onChange={(event) => changeSort(event.target.value)}><option value="date">Newest</option><option value="title">Title</option><option value="follow_up">Follow-up</option></select>{active && <button className="button button--quiet" onClick={clear}>Clear filters</button>}</div>
    <p className="muted result-count">{total} matching job{total === 1 ? "" : "s"}</p>
    {jobs.length === 0 ? active ? <section className="empty-state jobs-empty"><h2>No jobs match these filters</h2><button className="button button--quiet" onClick={clear}>Clear filters</button></section> : <section className="empty-state jobs-empty"><h2>No jobs yet</h2><p>Add a job URL or paste a description to get started.</p><button className="button button--primary" onClick={requestAddJob}>Add your first job</button></section> : <JobsTable jobs={jobs} sort={sort} direction={order} onSort={changeSort} />}
    {total > pageSize && <nav className="jobs-pager" aria-label="Jobs pages"><button className="button" disabled={page <= 1} onClick={() => writeQuery({ page: String(page - 1) })}>Previous</button><span>Showing {Math.min((page - 1) * pageSize + 1, total)} to {Math.min(page * pageSize, total)} of {total}</span><button className="button" disabled={page * pageSize >= total} onClick={() => writeQuery({ page: String(page + 1) })}>Next</button></nav>}
  </main>;
}

function JobsTable({ jobs, sort, direction, onSort }: { jobs: JobListItem[]; sort: string; direction: string; onSort: (key: string) => void }) {
  const header = (label: string, key?: string) => key ? <button className="table-sort-button" onClick={() => onSort(key)} aria-sort={sort === key ? (direction === "asc" ? "ascending" : "descending") : "none"}>{label}{sort === key && <span aria-hidden="true">{direction === "asc" ? " ↑" : " ↓"}</span>}</button> : label;
  return <div className="jobs-table-wrap"><table className="jobs-table"><thead><tr><th>{header("Job", "title")}</th><th>Field</th><th>Location</th><th>Arrangement</th><th>Status</th><th>{header("Added", "date")}</th><th>{header("Next follow-up", "follow_up")}</th></tr></thead><tbody>{jobs.map((job) => { const location = formatJobLocation(job); return <tr key={job.id} tabIndex={0} onClick={() => navigate(`/jobs/${job.id}`)} onKeyDown={(event) => { if (event.key === "Enter") navigate(`/jobs/${job.id}`); }}><td><strong>{job.title}</strong><span>{job.company}</span></td><td>{job.field || <span className="muted">—</span>}</td><td>{location.label}{job.state_conflict && <span className="state-conflict-chip" tabIndex={0} title={`Location says ${location.detected || "a different state"}, saved state is ${job.state_territory || "unknown"}`}>Check state</span>}</td><td>{job.work_mode || <span className="muted">Unknown</span>}</td><td><span className={`status-chip status-chip--${(job.application_status || "Saved").toLowerCase().replace(/\s+/g, "-")}`}>{job.application_status || "Saved"}</span></td><td>{job.date_added ? formatDate(job.date_added) : <span className="muted">—</span>}</td><td>{job.follow_up_date ? dueLabel(job.follow_up_date) : <span className="muted">None</span>}</td></tr>; })}</tbody></table></div>;
}

export function formatJobLocation(job: JobListItem) {
  const raw = (job.location || "").trim();
  const state = (job.state_territory || "").trim().toUpperCase();
  const cleaned = raw.replace(/,?\s*(Australia|Oceania)\b/gi, "").replace(/\s*,\s*/g, ", ").trim();
  const city = cleaned.split(",").map((part) => part.trim()).filter(Boolean)[0] || raw || "Unknown";
  const detected = /\b(ACT|NSW|NT|QLD|SA|TAS|VIC|WA|Australian Capital Territory|New South Wales|Northern Territory|Queensland|South Australia|Tasmania|Victoria|Western Australia)\b/i.exec(raw)?.[1] || "";
  return { city, label: state ? `${city} ${state}` : city, detected };
}

export function formatDate(value: string | null) {
  if (!value) return "—";
  const parsed = new Date(`${value}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return value;
  const currentYear = new Date().getFullYear();
  return parsed.toLocaleDateString("en-AU", { day: "numeric", month: "short", ...(parsed.getFullYear() !== currentYear ? { year: "numeric" } : {}) });
}

export function dueLabel(value: string | null) {
  if (!value) return "None";
  const today = todayInConfiguredTimezone();
  const start = new Date(`${today}T00:00:00`);
  const due = new Date(`${value}T00:00:00`);
  const days = Math.round((start.getTime() - due.getTime()) / 86400000);
  const weekday = new Intl.DateTimeFormat("en-AU", { weekday: "short", timeZone: configuredTimeZone }).format(due);
  if (value < today) return `Overdue by ${Math.max(1, days)} days (${weekday} ${formatDate(value)})`;
  if (value === today) return "Due today";
  const until = Math.round((due.getTime() - start.getTime()) / 86400000);
  return `In ${Math.max(1, until)} days (${weekday} ${formatDate(value)})`;
}

function addBusinessDaysUi(start: string, days: number) {
  const result = new Date(`${start}T00:00:00`);
  let remaining = days;
  while (remaining > 0) { result.setDate(result.getDate() + 1); if (result.getDay() !== 0 && result.getDay() !== 6) remaining -= 1; }
  return result.toISOString().slice(0, 10);
}

const configuredTimeZone = import.meta.env.VITE_APP_TIMEZONE || "Australia/Melbourne";

function todayInConfiguredTimezone() {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: configuredTimeZone, year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
  return `${parts.find((part) => part.type === "year")?.value}-${parts.find((part) => part.type === "month")?.value}-${parts.find((part) => part.type === "day")?.value}`;
}

function isActiveStatus(status: string) {
  return !["Rejected", "Withdrawn", "Archived"].includes(status);
}

export type ReminderNoticeState = { applicationId: number; jobTitle: string; previousDate: string; error?: string };

export function ReminderNotice({ notice, onClose, onRestored, showUndo = true }: { notice: ReminderNoticeState; onClose: () => void; onRestored: () => void; showUndo?: boolean }) {
  const [busy, setBusy] = useState(false); const [error, setError] = useState(notice.error || "");
  useEffect(() => { const timer = window.setTimeout(onClose, 8000); return () => window.clearTimeout(timer); }, [notice, onClose]);
  async function undo() { if (busy) return; setBusy(true); try { await updateApplication(notice.applicationId, { follow_up_date: notice.previousDate }); onRestored(); } catch (reason) { setError(reason instanceof Error ? reason.message : "Undo could not be completed."); } finally { setBusy(false); } }
  return <div className="reminder-notice" role="status"><span>{error || (notice.jobTitle === "Details updated" ? notice.jobTitle : `Reminder removed for ${notice.jobTitle}`)}</span>{showUndo && !error && <button className="button button--quiet" disabled={busy} onClick={undo}>Undo</button>}<button className="reminder-notice__close" aria-label="Close reminder notice" onClick={onClose}>×</button></div>;
}

export function ReminderControls({ applicationId, followUpDate, reminderState, onChanged, onConflict, onRemoved }: { applicationId: number; followUpDate: string | null; reminderState: Application["reminder_state"]; onChanged: () => void; onConflict?: () => void; onRemoved?: (previousDate: string) => void }) {
  const [busy, setBusy] = useState(false); const [menu, setMenu] = useState(false); const [editing, setEditing] = useState(false); const [confirming, setConfirming] = useState(false); const [dateValue, setDateValue] = useState(followUpDate || ""); const [message, setMessage] = useState("");
  useEffect(() => { if (!menu) return; const close = (event: KeyboardEvent) => { if (event.key === "Escape") setMenu(false); }; window.addEventListener("keydown", close); return () => window.removeEventListener("keydown", close); }, [menu]);
  async function run(action: () => Promise<unknown>, success?: () => void) { if (busy) return; setBusy(true); setMessage(""); try { await action(); success?.(); onChanged(); } catch (reason) { if (reason instanceof StudioApiError && reason.code === "REMINDER_CONFLICT") { setMessage("This reminder changed, refreshing"); onConflict?.(); } else setMessage(reason instanceof Error ? reason.message : "Reminder could not be updated."); } finally { setBusy(false); } }
  if (!followUpDate) return reminderState === "stopped" ? null : <button className="button button--quiet" disabled={busy} onClick={() => run(() => setReminder(applicationId))}>Set reminder</button>;
  const dateObject = dateValue ? new Date(`${dateValue}T00:00:00`) : null; const weekend = dateObject && (dateObject.getDay() === 0 || dateObject.getDay() === 6); const passed = dateValue && dateValue < todayInConfiguredTimezone();
  return <div className="reminder-controls"><button className="button" disabled={busy} onClick={() => run(() => markFollowedUp(applicationId, followUpDate))}>Mark followed up</button><div className="reminder-menu-wrap"><button className="button button--quiet" aria-haspopup="menu" aria-expanded={menu} disabled={busy} onClick={() => setMenu((value) => !value)}>More</button>{menu && <div className="reminder-menu" role="menu"><button role="menuitem" onClick={() => { setDateValue(followUpDate); setEditing(true); setMenu(false); }}>Change date</button><button role="menuitem" onClick={() => { setConfirming(true); setMenu(false); }}>Remove reminder</button></div>}</div>{confirming && <div className="reminder-confirm" role="dialog"><p>Stop reminders for this job?</p><button className="button button--primary" disabled={busy} onClick={() => run(() => removeReminder(applicationId), () => { setConfirming(false); onRemoved?.(followUpDate); })}>Confirm</button><button className="button" onClick={() => setConfirming(false)}>Cancel</button></div>}{editing && <div className="reminder-popover" role="dialog"><label>Follow-up date<input type="date" value={dateValue} onChange={(event) => setDateValue(event.target.value)} /></label>{dateObject && <p>{dateObject.toLocaleDateString("en-AU", { weekday: "long" })}{weekend && <span className="reminder-weekend">This is a {dateObject.getDay() === 6 ? "Saturday" : "Sunday"}</span>}{passed && <span className="muted">This date has passed</span>}</p>}<button className="button button--quiet" disabled={busy} onClick={() => setDateValue(addBusinessDaysUi(todayInConfiguredTimezone(), 5))}>Use 5 business days from today</button><button className="button button--primary" disabled={busy || !dateValue} onClick={() => run(() => updateApplication(applicationId, { follow_up_date: dateValue }), () => setEditing(false))}>Save</button><button className="button" onClick={() => setEditing(false)}>Cancel</button></div>}{message && <span role="status" className="reminder-message">{message}</span>}</div>;
}

function ApplicationRow({ application, onChanged, onRemoved }: { application: Application; onChanged: () => void; onRemoved: (notice: ReminderNoticeState) => void }) {
  const [busy, setBusy] = useState(false);
  async function removeApplication() { if (!window.confirm(`Delete ${application.job_title} at ${application.company}? This removes only its tracking, contact and follow-up history.`)) return; setBusy(true); try { await deleteApplication(application.id); onChanged(); } finally { setBusy(false); } }
  return <article className="application-row"><div><button className="row-link" onClick={() => navigate(`/jobs/${application.job_id}`)}><strong>{application.job_title}</strong><span>{application.company}</span></button><small>{application.contact_name || "Not recorded"}{application.contact_role ? ` · ${application.contact_role}` : ""}</small></div><span className="status-chip">{application.current_status}</span><div className="application-contact">{application.contact_email ? <a href={`mailto:${application.contact_email}`}>{application.contact_email}</a> : <span>Not recorded</span>}{application.contact_phone ? <a href={`tel:${application.contact_phone}`}>{application.contact_phone}</a> : <span>Not recorded</span>}</div><div className="application-followup"><strong>{application.follow_up_date ? dueLabel(application.follow_up_date) : application.reminder_state === "stopped" ? "Reminders stopped" : "No reminder"}</strong><button className="button" onClick={() => navigate(`/applications/${application.id}`)}>Edit application</button><ReminderControls applicationId={application.id} followUpDate={application.follow_up_date} reminderState={application.reminder_state} onChanged={onChanged} onRemoved={(previousDate) => onRemoved({ applicationId: application.id, jobTitle: application.job_title, previousDate })} /><button className="button button--danger" disabled={busy} onClick={removeApplication}>Delete application</button></div></article>;
}

export function barWidth(count: number, largest: number) {
  return largest > 0 ? `${Math.max(0, Math.min(100, count / largest * 100))}%` : "0%";
}

export function BarRow({ label, count, largest }: { label: string; count: number; largest: number }) {
  return <div className="bar-row" role="img" aria-label={`${label}, ${count}`}><span className="bar-row__label" title={label}>{label}</span><span className="bar-row__track"><i style={{ width: barWidth(count, largest) }} /></span><strong>{count}</strong></div>;
}

function OverviewSkeleton() {
  return <main className="page-shell dashboard-page overview-page"><section className="page-heading"><div><h1>Overview</h1><p className="muted">Your next job-search actions.</p></div><span className="skeleton skeleton--button" /></section><section className="overview-metrics" aria-label="Loading summary">{[1, 2, 3, 4].map((item) => <div className="overview-metric-skeleton" key={item}><span className="skeleton skeleton--number" /><span className="skeleton skeleton--line" /></div>)}</section><section className="overview-section overview-section--attention"><div className="section-heading"><h2>Needs attention</h2></div><div className="overview-loading-rows">{[1, 2, 3].map((item) => <span className="skeleton skeleton--row" key={item} />)}</div></section><div className="overview-chart-grid">{[1, 2].map((item) => <section className="overview-section" key={item}><span className="skeleton skeleton--line" /><div className="overview-loading-bars">{[1, 2, 3, 4, 5].map((bar) => <span className="skeleton skeleton--bar" key={bar} />)}</div></section>)}</div></main>;
}

export function OverviewPage() {
  const [applications, setApplications] = useState<Application[] | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reminderNotice, setReminderNotice] = useState<ReminderNoticeState | null>(null);
  const reload = () => {
    setError(null);
    Promise.all([loadApplications({ sort: "date" }), loadDashboardSummary()])
      .then(([applicationResult, dashboardSummary]) => { setApplications(applicationResult); setSummary(dashboardSummary); })
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Overview data could not be loaded."));
  };
  useEffect(() => { reload(); const refresh = () => reload(); window.addEventListener("job-saved", refresh); return () => window.removeEventListener("job-saved", refresh); }, []);
  if (error) return <main className="page-shell"><PageError error={error} retry={reload} /></main>;
  if (!applications || !summary) return <OverviewSkeleton />;
  const followUpRow = (item: DashboardAttention) => <article className="attention-row" key={item.application_id}><div><a href={`/jobs/${item.job_id}`}><strong>{item.job_title}</strong></a><span>{item.company}</span></div><div className="attention-contact">{item.contact_name ? <strong>{item.contact_name}</strong> : <a href={`/applications/${item.application_id}`}>Add contact</a>}<span>{item.contact_email || "No recruiter saved"}</span>{item.contact_phone && <span>{item.contact_phone}</span>}</div><span className={`status-chip status-chip--${item.status.toLowerCase().replace(/\s+/g, "-")}`}>{item.status}</span><span className={`attention-date${item.due_state !== "upcoming" ? " attention-date--due" : ""}`}>{dueLabel(item.follow_up_date)}</span><div className="compact-actions"><a className="button button--primary" href={`/applications/${item.application_id}`}>Open</a><ReminderControls applicationId={item.application_id} followUpDate={item.follow_up_date} reminderState="active" onChanged={reload} onConflict={reload} onRemoved={(previousDate) => { setReminderNotice({ applicationId: item.application_id, jobTitle: item.job_title, previousDate }); reload(); }} /></div></article>;
  return <main className="page-shell dashboard-page overview-page">
    <section className="page-heading"><div><h1>Overview</h1><p className="muted">Your next job-search actions.</p></div><button className="button button--primary" onClick={requestAddJob}>Add job</button></section>
    <section className="overview-metrics" aria-label="Job search summary"><a href="/jobs"><strong>{summary.counts.saved_jobs}</strong><span>Saved jobs</span></a><a href="/applications"><strong>{summary.counts.active_applications}</strong><span>Active applications</span></a><a href="/applications?status=Interview"><strong>{summary.counts.interviews}</strong><span>Interviews</span></a><a className={summary.counts.followups_due > 0 ? "metric--due" : ""} href="/applications?sort=follow_up"><strong>{summary.counts.followups_due}</strong><span>Follow-ups due</span></a></section>
    <section className="overview-section overview-section--attention"><div className="section-heading"><h2>Needs attention</h2><a href="/applications?sort=follow_up">View all</a></div>{summary.needs_attention.length ? <div className="attention-list">{summary.needs_attention.map(followUpRow)}</div> : <div className="empty-state"><h3>Nothing needs attention.</h3><p>Add a follow up date to an application to see it here.</p></div>}{summary.needs_attention_total > 5 && <p className="muted">Showing 5 of {summary.needs_attention_total}</p>}</section>
    <div className="overview-chart-grid"><section className="overview-section"><div className="section-heading"><div><h2>Application pipeline</h2></div><a href="/applications">View all</a></div><div className="bar-list">{["Saved", "Applied", "Interview", "Offer", "Rejected"].map((status) => <BarRow key={status} label={status} count={summary.pipeline[status] || 0} largest={Math.max(...Object.values(summary.pipeline), 0)} />)}</div></section><section className="overview-section"><div className="section-heading"><div><h2>Applications by field</h2></div><span className="muted">All time</span></div>{Object.keys(summary.by_field).filter((field) => field !== "Not set").length === 0 ? <div className="empty-state"><h3>{summary.counts.saved_jobs ? "Set a field on your jobs to see this trend." : "Add a job to get started."}</h3><a href="/jobs">Open Jobs</a></div> : <div className="bar-list">{Object.entries(summary.by_field).sort(([a, av], [b, bv]) => a === "Not set" ? 1 : b === "Not set" ? -1 : bv - av || a.localeCompare(b)).map(([field, count]) => <BarRow key={field} label={field} count={count} largest={Math.max(...Object.values(summary.by_field), 0)} />)}</div>}</section></div>
    {reminderNotice && <ReminderNotice notice={reminderNotice} onClose={() => setReminderNotice(null)} onRestored={() => { setReminderNotice(null); reload(); }} />}
  </main>;
}

export function ApplicationsPage({ overview = false }: { overview?: boolean }) {
  const [applications, setApplications] = useState<Application[] | null>(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [sort, setSort] = useState("date");
  const [error, setError] = useState<string | null>(null);
  const [reminderNotice, setReminderNotice] = useState<ReminderNoticeState | null>(null);
  const requestRef = useRef<AbortController | null>(null);
  const reload = () => {
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;
    setError(null);
    setApplications(null);
    loadApplications({ search, status, sort }, controller.signal)
      .then((result) => { if (!controller.signal.aborted) setApplications(result); })
      .catch((reason) => {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Applications could not be loaded.");
      });
  };
  useEffect(() => {
    reload();
    return () => requestRef.current?.abort();
  }, [search, status, sort]);
  useEffect(() => { const refresh = () => reload(); window.addEventListener("job-saved", refresh); return () => window.removeEventListener("job-saved", refresh); }, [search, status, sort]);
  if (error) return <main className="page-shell"><PageError error={error} retry={() => { setError(null); reload(); }} /></main>;
  if (!applications) return <PageStatus label="Loading applications" />;
  const visible = overview ? applications.filter((item) => item.follow_up_date).slice(0, 5) : applications;
  return <main className="page-shell dashboard-page"><section className="page-heading"><div><h1>{overview ? "Overview" : "Applications"}</h1><p className="muted">{overview ? "Your saved applications and next follow-ups." : `${applications.length} applications`}</p></div><button className="button button--primary" onClick={() => navigate("/jobs/new")}>Add job</button></section>{!overview && <div className="list-controls"><input aria-label="Search applications" placeholder="Search title or company" value={search} onChange={(event) => setSearch(event.target.value)} /><select aria-label="Filter status" value={status} onChange={(event) => setStatus(event.target.value)}><option value="">All statuses</option>{[...new Set(applications.map((item) => item.current_status))].map((item) => <option key={item}>{item}</option>)}</select><select aria-label="Sort applications" value={sort} onChange={(event) => setSort(event.target.value)}><option value="date">Newest</option><option value="title">Title</option><option value="company">Company</option><option value="follow_up">Follow-up due</option></select>{(search || status) && <button className="button button--quiet" onClick={() => { setSearch(""); setStatus(""); }}>Clear filters</button>}</div>}{visible.length ? <section className="application-list" aria-label="Applications">{visible.map((application) => <ApplicationRow key={application.id} application={application} onChanged={reload} onRemoved={(notice) => { setReminderNotice(notice); reload(); }} />)}</section> : <section className="empty-state"><h2>{overview ? "No follow-ups scheduled" : "No applications found"}</h2><p>{overview ? "Add a reminder from an application when you need to follow up." : "Try changing the search or filters."}</p></section>}{overview && <button className="button" onClick={() => navigate("/applications")}>View applications</button>}{reminderNotice && <ReminderNotice notice={reminderNotice} onClose={() => setReminderNotice(null)} onRestored={() => { setReminderNotice(null); reload(); }} />}</main>;
}

export function ApplicationDetailPage({ applicationId, embedded = false }: { applicationId: number; embedded?: boolean }) {
  const [application, setApplication] = useState<Application | null>(null);
  const [form, setForm] = useState({ current_status: "", contact_name: "", contact_role: "", contact_email: "", contact_phone: "", notes: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = () => loadApplication(applicationId).then((item) => { setApplication(item); setForm({ current_status: item.current_status, contact_name: item.contact_name || "", contact_role: item.contact_role || "", contact_email: item.contact_email || "", contact_phone: item.contact_phone || "", notes: item.notes || "" }); }).catch((reason) => setError(reason instanceof Error ? reason.message : "The application could not be loaded."));
  useEffect(() => { load(); }, [applicationId]);
  useUnsavedChanges(!!application && Object.entries(form).some(([key,value]) => value !== (application[key as keyof Application] ?? "")));
  if (error && !application) return <main className="page-shell"><PageError error={error} retry={() => { setError(null); load(); }} /></main>;
  if (!application) return <PageStatus label="Loading application" />;
  async function save(event: FormEvent) { event.preventDefault(); setBusy(true); setError(null); try { const updated = await updateApplication(applicationId, form); setApplication(updated); window.dispatchEvent(new Event("job-updated")); } catch (reason) { setError(reason instanceof Error ? reason.message : "The application could not be saved."); } finally { setBusy(false); } }
  const set = (key: keyof typeof form, value: string) => setForm((current) => ({ ...current, [key]: value }));
  return <main className="page-shell form-page">{!embedded && <><JobHeader jobId={application.job_id} tab="application" /><a href="/applications">Back to applications</a></>}<section className="form-card form-card--wide"><form onSubmit={save} className="job-form review-grid"><label>Status<select value={form.current_status} onChange={(event) => set("current_status", event.target.value)}>{["Applied", "In progress", "Interview", "Offer", "Rejected", "Withdrawn"].map((value) => <option key={value}>{value}</option>)}</select></label><label>Contact name<input value={form.contact_name} onChange={(event) => set("contact_name", event.target.value)} /></label><label>Contact role<input value={form.contact_role} onChange={(event) => set("contact_role", event.target.value)} /></label><label>Email<input type="email" value={form.contact_email} onChange={(event) => set("contact_email", event.target.value)} /></label><label>Phone<input value={form.contact_phone} onChange={(event) => set("contact_phone", event.target.value)} /></label><label className="full-width">Notes<textarea rows={5} value={form.notes} onChange={(event) => set("notes", event.target.value)} /></label>{error && <div className="inline-error full-width" role="alert">{error}</div>}<div className="form-actions full-width"><button className="button button--primary" disabled={busy}>{busy ? "Saving…" : "Save application"}</button><button type="button" className="button" onClick={() => navigate(`/jobs/${application.job_id}`)}>Open job</button></div></form></section><section className="detail-card"><h2>Follow-up</h2><p>{application.follow_up_date ? dueLabel(application.follow_up_date) : application.reminder_state === "stopped" ? "Reminders stopped" : "No reminder"}</p><ReminderControls applicationId={application.id} followUpDate={application.follow_up_date} reminderState={application.reminder_state} onChanged={load} /></section></main>;
}

export function CvLibraryPage() {
  const [cvs, setCvs] = useState<CvLibraryItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = () => { setError(null); setCvs(null); loadCvLibrary().then(setCvs).catch((reason) => setError(reason instanceof Error ? reason.message : "CVs could not be loaded.")); };
  useEffect(() => { reload(); }, []);
  if (error) return <main className="page-shell"><PageError error={error} retry={reload} /></main>;
  if (!cvs) return <PageStatus label="Loading CV library" />;
  return <main className="page-shell dashboard-page"><section className="page-heading"><div><h1>CV Library</h1><p className="muted">Protected source CVs available for saved-job reviews.</p></div></section>{cvs.length ? <section className="cv-list" aria-label="CV library">{cvs.map((cv) => <article className="cv-row" key={cv.id}><div><strong>{cv.name}</strong><span>{cv.target_domain || "General"}{cv.source_filename ? ` · ${cv.source_filename}` : ""}</span></div><span className="status-chip">{cv.has_source_document ? "DOCX available" : "Text only"}</span></article>)}</section> : <section className="empty-state"><h2>No source CVs available</h2><p>Import a CV in V1 before selecting it for a job.</p></section>}</main>;
}

export function CvReviewPage({ jobId }: { jobId: number }) {
  const [snapshot, setSnapshot] = useState<StudioSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    loadStudio(jobId)
      .then((value) => { if (active) setSnapshot(value); })
      .catch((reason) => { if (active) setError(reason instanceof Error ? reason.message : "The CV review could not be loaded."); });
    return () => { active = false; };
  }, [jobId]);
  if (error) return <main className="page-shell"><PageError error={error} /></main>;
  if (!snapshot) return <PageStatus label="Loading CV review" />;
  return <main className="page-shell dashboard-page">
    
    <section className="page-heading"><div><p className="eyebrow">Saved recommendation</p><h2>{snapshot.recommended_cv.name}</h2></div><button className="button button--primary" onClick={() => navigate(`/jobs/${jobId}/tailor`)}>Open Tailor CV</button></section>
    {snapshot.state === "stale" && <aside className="warning-panel">The job or CV has changed since this review. Check the saved evidence before tailoring.</aside>}<section className="measure-grid" aria-label="CV review measures">
      <article className="measure-card measure-card--evidence"><p className="eyebrow">Evidence review</p><h2>{snapshot.evidence_measure.label}</h2><strong>{!snapshot.evidence_measure.available || !snapshot.evidence_measure.denominator || snapshot.evidence_measure.value === null ? "Unavailable" : `${snapshot.evidence_measure.value}%`}</strong><p>{snapshot.evidence_measure.available && snapshot.evidence_measure.denominator ? `${snapshot.evidence_measure.numerator} of ${snapshot.evidence_measure.denominator} · ` : ""}{snapshot.evidence_measure.note}</p></article>
      <article className="measure-card measure-card--terms"><p className="eyebrow">Term detection</p><h2>{snapshot.keyword_measure.label}</h2><strong>{!snapshot.keyword_measure.available || !snapshot.keyword_measure.denominator || snapshot.keyword_measure.value === null ? "Unavailable" : `${snapshot.keyword_measure.value}%`}</strong><p>{snapshot.keyword_measure.available && snapshot.keyword_measure.denominator ? `${snapshot.keyword_measure.numerator} of ${snapshot.keyword_measure.denominator} · ` : ""}{snapshot.keyword_measure.note}</p></article>
    </section>
    <details className="recommendation-detail" open><summary>Why this CV was recommended</summary><p>{snapshot.recommended_cv.explanation}</p></details>
    <section className="detail-card"><div className="detail-card__heading"><div><h2>CV sections</h2><p className="muted">Read-only source content. The original CV remains protected.</p></div></div>{snapshot.sections.map((section) => <article className="cv-section" key={section.name}><h3>{section.name}</h3>{section.items.map((item, index) => <p key={`${section.name}-${index}`}>{item.type === "Bullet" ? `• ${item.text}` : item.text}</p>)}</article>)}</section>
  </main>;
}

export function ResearchPage({ jobId }: { jobId: number }) {
  const [research, setResearch] = useState<ResearchWorkspace | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { loadResearch(jobId).then(setResearch).catch((reason) => setError(reason instanceof Error ? reason.message : "Research could not be loaded.")); }, [jobId]);
  if (error) return <main className="page-shell"><PageError error={error} /></main>;
  if (!research) return <PageStatus label="Loading research" />;
  return <main className="page-shell dashboard-page"><section className="page-heading"><div><h2>Employer research</h2></div></section><section className="detail-card"><div className="detail-card__heading"><h2>Official website</h2>{research.official_url && <a className="button" href={research.official_url} target="_blank" rel="noreferrer">Open source</a>}</div><p>{research.official_url || "No confirmed official website is saved for this job."}</p></section>{research.findings.length ? <section className="research-list" aria-label="Research findings">{research.findings.map((finding) => <article className="detail-card research-card" key={finding.id}><div className="research-card__heading"><span className="status-chip">{finding.category}</span><span className="status-chip">{finding.status}</span></div><h2>{finding.approved_use || finding.proposed_use}</h2><details><summary>View source evidence</summary><p>{finding.source_passage}</p>{finding.source_url && <a href={finding.source_url} target="_blank" rel="noreferrer">{finding.page_title || finding.source_url}</a>}</details></article>)}</section> : <section className="empty-state"><h2>No saved research yet</h2><p>Research findings will appear here after an official source has been confirmed and reviewed.</p></section>}</main>;
}

export function AddJobPage() {
  const [method, setMethod] = useState<"url" | "text">("url");
  const [url, setUrl] = useState("");
  const [description, setDescription] = useState("");
  const [intake, setIntake] = useState<JobIntake | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(null);
    try {
      const created = await createJobIntake(method === "url" ? { input_method: "url", source_url: url.trim() } : { input_method: "text", source_text: description.trim() });
      const analysed = await analyseJobIntake(created.id);
      setIntake(analysed);
      if (analysed.analysis_state === "ready") navigate(`/jobs/new/${analysed.id}/review`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The job could not be analysed.");
    } finally { setBusy(false); }
  }

  async function usePasteFallback(event: FormEvent) {
    event.preventDefault();
    if (!intake) return;
    setBusy(true); setError(null);
    try {
      const updated = await updateJobIntake(intake.id, { input_method: "text", source_text: description.trim() });
      const analysed = await analyseJobIntake(updated.id);
      setIntake(analysed);
      if (analysed.analysis_state === "ready") navigate(`/jobs/new/${analysed.id}/review`);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "The pasted description could not be analysed."); }
    finally { setBusy(false); }
  }

  const fallback = intake?.analysis_state === "failed";
  return <main className="page-shell form-page">
    <button className="back-link" onClick={() => navigate("/jobs")}>← Back to jobs</button>
    <section className="form-card"><div className="form-card__heading"><p className="eyebrow">Add job</p><h1>{fallback ? "Paste the job description" : "Add a job"}</h1><p>{fallback ? "The URL was kept. Paste the description to continue with the same job intake." : "Import a posting or paste the description."}</p></div>
      {!fallback && <div className="method-tabs" role="tablist" aria-label="Job input method"><button role="tab" aria-selected={method === "url"} className={method === "url" ? "active" : ""} onClick={() => setMethod("url")}>Job URL</button><button role="tab" aria-selected={method === "text"} className={method === "text" ? "active" : ""} onClick={() => setMethod("text")}>Paste description</button></div>}
      {fallback && <div className="fallback-notice" role="status"><strong>Could not import this page</strong><p>{intake.failure_message}</p><span>{intake.source_url}</span></div>}
      <form onSubmit={fallback ? usePasteFallback : submit} className="job-form">
        {!fallback && method === "url" ? <label>Job URL<input type="url" required value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://company.example/jobs/role" autoComplete="url" /><small>You will review the extracted details before saving.</small></label> : <label>Job description<textarea required minLength={40} rows={14} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Paste the full job description" /><small>Include the title, company and location when available.</small></label>}
        {error && <div className="inline-error" role="alert">{error}</div>}
        <div className="form-actions"><button className="button button--primary" disabled={busy}>{busy ? "Analysing…" : fallback ? "Analyse pasted description" : "Continue"}</button>{fallback && <button type="button" className="button button--quiet" onClick={() => { setIntake(null); setMethod("url"); }}>Try another URL</button>}</div>
      </form>
    </section>
  </main>;
}

export function ReviewJobPage({ intakeId }: { intakeId: number }) {
  const [intake, setIntake] = useState<JobIntake | null>(null);
  const [form, setForm] = useState({ title: "", company: "", location: "", state_territory: "", work_mode: "Unknown", field: "", raw_description: "", contact_name: "", contact_role: "", contact_email: "", contact_phone: "" });
  const [descriptionReviewed, setDescriptionReviewed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { loadJobIntake(intakeId).then((loaded) => { setIntake(loaded); setDescriptionReviewed(loaded.description_reviewed); setForm({ title: loaded.title, company: loaded.company, location: loaded.location, state_territory: canonicalState(loaded.state_territory ?? ""), work_mode: ["On-site", "Hybrid", "Remote", "Unknown"].includes(loaded.work_mode) ? loaded.work_mode : "Unknown", field: loaded.field || "", raw_description: loaded.raw_description, contact_name: loaded.contact_name || "", contact_role: loaded.contact_role || "", contact_email: loaded.contact_email || "", contact_phone: loaded.contact_phone || "" }); }).catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "The job intake could not be loaded.")); }, [intakeId]);
  if (error && !intake) return <main className="page-shell"><PageError error={error} /></main>;
  if (!intake) return <PageStatus label="Loading extracted details" />;
  async function save(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(null);
    try {
      await updateJobIntake(intakeId, { ...form, description_reviewed: descriptionReviewed });
      const result = await confirmJobIntake(intakeId);
      navigate(`/jobs/${result.job_id}`);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "The job could not be saved."); }
    finally { setBusy(false); }
  }
  const set = (key: keyof typeof form, value: string) => setForm((current) => ({ ...current, [key]: value }));
  const intakeEligibility = (intake.eligibility ?? []).filter((item) => item.category !== "no_requirement_stated");
  return <main className="page-shell form-page"><button className="back-link" onClick={() => navigate("/jobs/new")}>← Back to Add job</button><section className="form-card form-card--wide"><div className="form-card__heading"><p className="eyebrow">Review details</p><h1>Check before saving</h1><p>Edit anything the import missed.</p></div>{intake.description_quality === "needs_review" && <div className="review-notice" role="status"><strong>Posting boundary needs review</strong><p>Check that the description contains this role only. Navigation and recommended listings may still be present.</p><label className="review-check"><input type="checkbox" checked={descriptionReviewed} onChange={(event) => setDescriptionReviewed(event.target.checked)} /> I reviewed the job description</label></div>}<section className="eligibility-review" aria-labelledby="eligibility-review-title"><h2 id="eligibility-review-title">Work-rights check</h2>{intakeEligibility.length ? intakeEligibility.map((finding, index) => <div className="eligibility-row" key={`${finding.category}-${index}`}><strong>{rightsLabel(finding.category)}</strong><span>{finding.status === "required" ? "Required" : finding.status === "preferred" ? "Preferred" : "Unclear — review posting"}</span>{finding.source_quote && <details><summary>View source</summary><p>{finding.source_quote}</p></details>}</div>) : <p className="muted">No citizenship, permanent-residency or sponsorship requirement was found in the supplied description.</p>}</section><form onSubmit={save} className="job-form review-grid"><label>Job title<input required value={form.title} onChange={(event) => set("title", event.target.value)} /></label><label>Company<input required value={form.company} onChange={(event) => set("company", event.target.value)} /></label><label>Location<input value={form.location} onChange={(event) => set("location", event.target.value)} /></label><StateSelect value={form.state_territory} onChange={v => set("state_territory", v)} /><label>Work mode<select value={form.work_mode} onChange={(event) => set("work_mode", event.target.value)}><option value="Unknown">Unknown</option><option>On-site</option><option>Hybrid</option><option>Remote</option></select></label><label>Field<select value={form.field} onChange={(event) => set("field", event.target.value)}><option value="">Not set</option>{["Networking", "Cloud", "Cybersecurity", "IT Support", "Other"].map((value) => <option key={value}>{value}</option>)}</select></label><fieldset className="full-width optional-contact"><legend>Recruiter or follow-up contact <span>(optional)</span></legend><div className="review-grid"><label>Name<input value={form.contact_name} onChange={(event) => set("contact_name", event.target.value)} /></label><label>Role<input value={form.contact_role} onChange={(event) => set("contact_role", event.target.value)} /></label><label>Email<input type="email" value={form.contact_email} onChange={(event) => set("contact_email", event.target.value)} /></label><label>Phone<input value={form.contact_phone} onChange={(event) => set("contact_phone", event.target.value)} /></label></div></fieldset><label className="full-width">Job description<textarea required minLength={40} rows={16} value={form.raw_description} onChange={(event) => set("raw_description", event.target.value)} /></label>{intake.source_url && <div className="source-line full-width"><strong>Source URL</strong><a href={intake.source_url} target="_blank" rel="noreferrer">{intake.source_url}</a></div>}{error && <div className="inline-error full-width" role="alert">{error}</div>}<div className="form-actions full-width"><button className="button button--primary" disabled={busy || (intake.description_quality === "needs_review" && !descriptionReviewed)}>{busy ? "Saving…" : "Confirm and save job"}</button></div></form></section></main>;
}

const states = Object.entries({ ACT: "Australian Capital Territory", NSW: "New South Wales", NT: "Northern Territory", QLD: "Queensland", SA: "South Australia", TAS: "Tasmania", VIC: "Victoria", WA: "Western Australia" });
function canonicalState(value: string) {
  const key = value.trim().toLowerCase();
  return states.find(([code, name]) => [code.toLowerCase(), name.toLowerCase()].includes(key))?.[0] ?? (key === "unknown" ? "" : value);
}
function StateSelect({value, onChange}: {value: string; onChange: (value: string) => void}) {
  return <label>State or territory<select value={value} onChange={e => onChange(e.target.value)}>
    <option value="">Not specified</option>
    {value && !states.some(([code]) => code === value) && <option value={value}>{value} (saved)</option>}
    {states.map(([code, name]) => <option key={code} value={code}>{code} — {name}</option>)}
  </select></label>;
}

function strengthLabel(value: Criterion["strength"]) {
  return value === "required" ? "Required" : value === "preferred" ? "Preferred" : value === "expected" ? "Stated expectation" : "Unclear";
}

function rightsLabel(value: WorkRightsFinding["category"]) {
  return { citizenship: "Citizenship", permanent_residency: "Permanent residency", citizenship_or_permanent_residency: "Citizenship or PR", general_work_rights: "General work rights", sponsorship: "Sponsorship", security_clearance: "Security clearance", no_requirement_stated: "No requirement stated" }[value];
}

export function JobDetailPage({ jobId }: { jobId: number }) {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [jobApplication, setJobApplication] = useState<Application | null>(null);
  const [analysis, setAnalysis] = useState<JobAnalysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [analysing, setAnalysing] = useState(false);
  const [editingAnalysis, setEditingAnalysis] = useState(false);
  const [analysisDirty, setAnalysisDirty] = useState(false);
  const [descriptionCorrection, setDescriptionCorrection] = useState<DescriptionCorrection | null>(null);
  const [form, setForm] = useState({ title: "", company: "", location: "", work_mode: "", state_territory: "", field: "", contact_name: "", contact_role: "", contact_email: "", contact_phone: "" });
  const [detailOptions, setDetailOptions] = useState({ states: states.map(([code]) => code), work_arrangements: ["On-site", "Hybrid", "Remote"], fields: ["Networking", "Cloud", "Cybersecurity", "IT Support", "Other"] });
  const [detection, setDetection] = useState<any>(null);
  const [detecting, setDetecting] = useState(false);
  const [detailsNotice, setDetailsNotice] = useState<ReminderNoticeState | null>(null);
  useEffect(() => {
    let active = true;
    Promise.all([loadJob(jobId), loadJobAnalysis(jobId), loadApplications(), loadJobDetailsOptions().catch(() => ({ states: states.map(([code]) => code), work_arrangements: ["On-site", "Hybrid", "Remote"], fields: ["Networking", "Cloud", "Cybersecurity", "IT Support", "Other"] }))])
      .then(([loadedJob, loadedAnalysis, applications, options]) => {
        if (!active) return;
        setJob(loadedJob);
        const application = applications.find((item) => item.job_id === jobId) ?? null;
        setForm({ title: loadedJob.title, company: loadedJob.company, location: loadedJob.location ?? "", work_mode: loadedJob.work_mode ?? "", state_territory: canonicalState(loadedJob.state_territory ?? ""), field: loadedJob.field ?? "", contact_name: application?.contact_name ?? loadedJob.contact_name ?? "", contact_role: application?.contact_role ?? loadedJob.contact_role ?? "", contact_email: application?.contact_email ?? loadedJob.contact_email ?? "", contact_phone: application?.contact_phone ?? loadedJob.contact_phone ?? "" });
        setAnalysis(loadedAnalysis);
        setJobApplication(application);
        setDetailOptions(options);
        // This is optional legacy-review metadata. It must never block the saved-job page.
        loadDescriptionCorrection(jobId).then((correction) => { if (active) setDescriptionCorrection(correction); }).catch(() => undefined);
      })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "The job could not be loaded."); });
    return () => { active = false; };
  }, [jobId]);
  useUnsavedChanges((editingAnalysis && analysisDirty) || (!!job && editing && Object.entries(form).some(([key,value]) => value !== (key === "state_territory" ? canonicalState(job.state_territory ?? "") : job[key as keyof JobDetail] ?? ""))));
  if (error) return <main className="page-shell"><JobHeader jobId={jobId} job={job ?? undefined} tab="" /><PageError error={error} /></main>;
  if (!job || !analysis) return <PageStatus label="Loading job details" />;
  const currentAnalysis = analysis;
  async function saveDetails(event: FormEvent) { event.preventDefault(); setError(null); try { const updated = await updateJob(jobId, form); if (jobApplication) setJobApplication(await updateApplication(jobApplication.id, { contact_name: form.contact_name, contact_role: form.contact_role, contact_email: form.contact_email, contact_phone: form.contact_phone })); setJob(updated); setEditing(false); } catch (reason) { setError(reason instanceof Error ? reason.message : "The job details could not be saved."); } }
  async function runDetection() { setDetecting(true); setError(null); try { setDetection(await detectJobDetails(jobId)); } catch (reason) { setError(reason instanceof Error ? reason.message : "Details could not be detected."); } finally { setDetecting(false); } }
  async function applyDetection(fields: string[], overwrite: boolean) { try { const updated = await applyDetectedDetails(jobId, fields, overwrite); setJob(updated); setDetection(null); setDetailsNotice({ applicationId: 0, jobTitle: "Details updated", previousDate: "" }); } catch (reason) { setError(reason instanceof Error ? reason.message : "Detected details could not be applied."); } }
  async function runAnalysis() { setAnalysing(true); setError(null); try { setAnalysis(await analyseJob(jobId)); } catch (reason) { setError(reason instanceof Error ? reason.message : "The job could not be analysed."); } finally { setAnalysing(false); } }
  async function saveAnalysis() { setError(null); try { setAnalysis(await updateJobAnalysis(jobId, { criteria: currentAnalysis.criteria, locations: currentAnalysis.locations, work_arrangement: currentAnalysis.work_arrangement, work_rights: currentAnalysis.work_rights })); setEditingAnalysis(false); setAnalysisDirty(false); } catch (reason) { setError(reason instanceof Error ? reason.message : "The analysis correction could not be saved."); } }
  const setField = (key: keyof typeof form, value: string) => setForm((current) => ({ ...current, [key]: value }));
  const setCriterionStrength = (id: string, strength: Criterion["strength"]) => setAnalysis({ ...currentAnalysis, criteria: currentAnalysis.criteria.map((item) => item.id === id ? { ...item, strength } : item) });
  const setRightStatus = (index: number, status: WorkRightsFinding["status"]) => setAnalysis({ ...currentAnalysis, work_rights: currentAnalysis.work_rights.map((item, itemIndex) => itemIndex === index ? { ...item, status } : item) });
  async function acceptCorrection() { try { setDescriptionCorrection(await acceptDescriptionCorrection(jobId)); setError(null); } catch (reason) { setError(reason instanceof Error ? reason.message : "The description correction could not be accepted."); } }
  return <main className="page-shell job-detail"><JobHeader jobId={jobId} tab="" job={job} />
    {error && <div className="inline-error" role="alert">{error}</div>}
    <section className="detail-card"><div className="detail-card__heading"><div><h2>Job details</h2></div><div className="detail-actions"><button className="button" onClick={() => setEditing((value) => !value)}>{editing ? "Cancel" : "Edit details"}</button>{job.source_url && <a className="button" href={job.source_url} target="_blank" rel="noreferrer">Open source</a>}</div></div>{job.state_conflict && <div className="review-notice" role="status"><strong>Location and state need review.</strong><p>The saved state does not match the state named in the location. No value was changed.</p></div>}{editing ? <JobDetailsForm values={form} options={detailOptions} sources={{ state_territory: job.state_source, work_mode: job.arrangement_source, field: job.field_source }} arrangementNote={job.arrangement_note} onChange={(key, value) => setField(key, value)} onSubmit={saveDetails} onCancel={() => setEditing(false)} onDetect={runDetection} detecting={detecting} proposal={detection} onApplyDetection={applyDetection} onCancelDetection={() => setDetection(null)} /> : <dl className="detail-grid"><div><dt>Source</dt><dd>{job.source_url ? "Imported from URL" : "Pasted description"}</dd></div><div><dt>Field</dt><dd>{job.field || "Not recorded"}</dd></div>{(jobApplication || job.contact_name || job.contact_email || job.contact_phone) && <div><dt>Recruiter / follow-up contact</dt><dd>{(jobApplication?.contact_name || job.contact_name || "Not recorded")}{(jobApplication?.contact_role || job.contact_role) ? ` · ${jobApplication?.contact_role || job.contact_role}` : ""}<br />{jobApplication?.contact_email || job.contact_email || ""}{(jobApplication?.contact_phone || job.contact_phone) ? ` · ${jobApplication?.contact_phone || job.contact_phone}` : ""}</dd></div>}</dl>}</section>
    {jobApplication && <RecruiterCard application={jobApplication} onSaved={setJobApplication} />}
    {detailsNotice && <ReminderNotice notice={detailsNotice} onClose={() => setDetailsNotice(null)} onRestored={() => setDetailsNotice(null)} showUndo={false} />}
    <section className="detail-card analysis-card"><div className="detail-card__heading"><div><p className="eyebrow">Role-independent analysis</p><h2>Requirements</h2></div><div className="detail-actions"><button type="button" className="button" disabled={analysing} onClick={runAnalysis}>{analysing ? "Reanalysing…" : analysis.state === "ready" ? "Reanalyse" : "Analyse job"}</button>{analysis.state === "ready" && <button type="button" className="button" onClick={() => setEditingAnalysis((value) => !value)}>{editingAnalysis ? "Cancel" : "Correct analysis"}</button>}</div></div>{analysis.state === "not_assessed" ? <div className="empty-state"><h3>Job analysis has not run</h3><p>Review the saved posting, then analyse its requirements.</p></div> : <><p className="muted">Source: saved job description · {analysis.user_confirmed ? "Includes your corrections" : "Extracted for review"}</p>{analysis.criteria.length ? <div className="analysis-list">{analysis.criteria.map((criterion) => <article className="analysis-row" key={criterion.id}><div><strong>{criterion.summary_state === "ready" && criterion.summary ? criterion.summary : criterion.text}</strong>{!!criterion.details?.length && <ul>{criterion.details.map(detail => <li key={detail}>{detail}</li>)}</ul>}<details><summary>View source</summary>{criterion.source_match === "matched" ? <>{criterion.basis && <p>{criterion.basis}</p>}{(criterion.passages?.length ? criterion.passages : [criterion.source_quote]).map(quote => <blockquote key={quote}>{quote}</blockquote>)}</> : <p className="muted">The saved source passage could not be matched to the current job description. Reanalyse to review it safely.</p>}</details></div>{editingAnalysis ? <select value={criterion.strength} onChange={(event) => { setAnalysisDirty(true); setCriterionStrength(criterion.id, event.target.value as Criterion["strength"]); }}><option value="required">Required</option><option value="preferred">Preferred</option><option value="expected">Stated expectation</option><option value="unclear">Unclear</option></select> : <span className={`status-chip status-chip--${criterion.strength}`}>{strengthLabel(criterion.strength)}</span>}</article>)}</div> : <p className="muted">No clear requirements were found in the saved description.</p>}{analysis.summary_refresh_required && <div className="review-notice" role="status"><strong>Older requirement display needs refresh</strong><p>Reanalyse to create concise summaries. Your saved job description and corrections are preserved.</p></div>}{analysis.work_rights.some((finding) => finding.category === "sponsorship" && finding.status !== "not_stated") && <p className="compact-eligibility"><strong>Sponsorship:</strong> {analysis.work_rights.find((finding) => finding.category === "sponsorship")?.status === "required" ? "Required" : "Mentioned — review posting"}</p>}{error && <div className="inline-error" role="alert">{error}</div>}{editingAnalysis && <div className="form-actions"><button type="button" className="button button--primary" onClick={saveAnalysis}>Save analysis corrections</button></div>}</>}</section>
    {descriptionCorrection && !descriptionCorrection.accepted && <section className="detail-card correction-card"><div className="detail-card__heading"><div><h2>Review a cleaned description</h2><p className="muted">The saved original is unchanged. Accept only if the proposed version contains this role and no unrelated listings.</p></div><button className="button button--primary" onClick={acceptCorrection}>Accept correction</button></div><details><summary>Compare proposed version</summary><div className="correction-comparison"><div><strong>Saved original</strong><p>{descriptionCorrection.original_text}</p></div><div><strong>Proposed cleaned version</strong><p>{descriptionCorrection.candidate_text}</p></div></div></details></section>}
    <section className="detail-card"><div className="detail-card__heading"><h2>Job description</h2></div><details className="job-description-disclosure"><summary>View saved description</summary><p className="job-description">{job.raw_description || "No description was saved."}</p></details></section></main>;
}








