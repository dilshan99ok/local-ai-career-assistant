import { createContext, FormEvent, useEffect, useRef, useState } from "react";
import { applyDetectedDetails, detectJobDetails, loadJobDetailsOptions } from "./api";
import { JobDetailsForm } from "./JobDetailsForm";
import { RecruiterCard } from "./RecruiterCard";
import { requestAddJob } from "./AddJobDialog";
import { AddJobDialog } from "./AddJobDialog";
import { AddJobFlow } from "./AddJobFlow";
import { CategoryValue } from './CategoryValue';
import { useCategories, categoryLabel } from './useCategories';
import { useMenuDismiss } from "./useMenuDismiss";
import { ApplicationCard } from "./ApplicationCard";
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
  loadCvLibrary, loadCvPool, loadCvDetail, loadCvPreview, createCv, replaceCv, updateCv, deleteCv,
  loadStudio,
  loadApplications,
  loadDashboardSummary,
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
  formatApiError,
} from "./api";
import type { Application, Criterion, CvLibraryItem, CvPoolItem, CvDetail, DashboardAttention, DashboardSummary, DescriptionCorrection, JobAnalysis, JobDetail, JobIntake, JobListItem, StudioSnapshot, WorkRightsFinding } from "./types";
import { VersionBanner } from "./VersionBanner";
import { CvLibraryPage } from "./CvLibraryPage";
export { CvLibraryPage };

export function navigate(path: string) {
  if (!window.dispatchEvent(new Event("workspace-leave", { cancelable: true }))) return;
  window.history.pushState({}, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export function useUnsavedChanges(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    const unload = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    const leave = (event: Event) => {
      event.stopImmediatePropagation();
      if (!window.confirm("Discard your unsaved edits?")) event.preventDefault();
    };
    window.addEventListener("beforeunload", unload);
    window.addEventListener("workspace-leave", leave);
    return () => { window.removeEventListener("beforeunload", unload); window.removeEventListener("workspace-leave", leave); };
  }, [dirty]);
}

import { Icon, FlightMark, CompanyMark } from "./DashboardArt";

export function AppShell({ children }: { children: React.ReactNode }) {
  return <>
    <header className="topbar app-nav">
      <button className="brand-button" onClick={() => navigate("/overview")} aria-label="Open overview">
        <span className="brand-mark" aria-hidden="true"><FlightMark /></span>
        <span><strong>AI Job Assistant</strong></span>
      </button>
      <nav aria-label="Primary navigation">{[["Overview", "/overview"], ["Jobs", "/jobs"], ["Applications", "/applications"], ["CV Library", "/cv-library"], ["AI settings", "/ai-settings"]].map(([label, path]) => {
        const current = window.location.pathname === "/" ? (window.location.search.includes("job=") ? "/jobs" : "/overview") : window.location.pathname;
        return <a key={path} className="nav-link" href={path} aria-current={current === path || current.startsWith(path + "/") ? "page" : undefined}><Icon name={label}/>{label}</a>;
      })}</nav>
    </header>
    <VersionBanner />{children}
    <AddJobDialog initiallyOpen={window.location.pathname === "/jobs/new"}><AddJobFlow onSaved={() => undefined} onClose={() => undefined} onBusyChange={() => undefined} onDirtyChange={() => undefined} /></AddJobDialog>
  </>;
}

type JobTab = "review" | "" | "research" | "tailor" | "letter";
export const AdvertiserContext = createContext<{
  edit:number; update:(value:JobListItem["advertiser"])=>void;
}>({edit:0,update:()=>{}});

export function JobWorkspace({jobId,tab,children}:{jobId:number;tab:JobTab;children:React.ReactNode}) {
  const [job,setJob] = useState<JobListItem>();
  const [edit,setEdit] = useState(0);
  const [advertiser,update] = useState<JobListItem["advertiser"]>();
  useEffect(()=>{if(tab!=="research") setEdit(0);},[tab]);
  useEffect(()=>{if(advertiser) setJob(prev=>prev && {...prev,advertiser});},[advertiser,job?.id]);
  function editAdvertiser(){
    if(tab!=="research") navigate("/jobs/"+jobId+"/research");
    if(window.location.pathname==="/jobs/"+jobId+"/research") setEdit(n=>n+1);
  }
  useEffect(() => {
    if (!tab || job) return;
    let active = true;
    loadJob(jobId).then(value => { if (active) setJob(value); }).catch(() => {});
    return () => { active = false; };
  }, [jobId,job,tab]);
  return <div className="job-workspace">
    <div className="job-detail job-banner-wrap"><JobHeader jobId={jobId} job={job} tab={tab} editAdvertiser={editAdvertiser}/></div>
    <AdvertiserContext.Provider value={{edit,update}}>
      {tab ? children : <JobDetailPage jobId={jobId} onJob={setJob}/>}
    </AdvertiserContext.Provider>
  </div>;
}

export function JobHeader({ jobId, tab, job, editAdvertiser }: { jobId: number; tab: JobTab; job?: JobListItem; editAdvertiser?:()=>void }) {
  const base = `/jobs/${jobId}`;
  const ad=job?.advertiser;
  return <header className="job-header role-banner">
    <a className="return-jobs" href="/jobs"><Icon name="Back"/>Back to jobs</a>
    {job ? <div className="role-identity">
      <CompanyMark company={job.company}/>
      <div><h1>{job.title}</h1>
        <div className="role-meta">
          <strong>{job.company}</strong>
          {ad && <button className="advertiser-chip" title={"Edit advertiser · "+ad.reason} onClick={editAdvertiser}>
            {ad.confirmed?"":ad.review?"Review · ":"Likely "}
            {ad.kind==="direct"?"Direct employer":ad.kind==="agency"?"Recruiter for "+ad.client:"Recruiter · Client undisclosed"}
            <Icon name="Edit"/>
          </button>}
          {job.location && <span><Icon name="Pin"/>{formatJobLocation(job).label}</span>}
          {job.work_mode && job.work_mode !== "Unknown" && <span><Icon name="Jobs"/>{job.work_mode}</span>}
          {job.state_conflict && <span className="state-conflict-chip">Check state</span>}
          {job.application_status && <span className="status-chip" data-status={job.application_status}>{job.application_status}</span>}
        </div>
      </div>
    </div> : <div className="role-identity"><h1>Saved job #{jobId}</h1></div>}
    <nav aria-label="Job navigation" onClick={event=>{
      if (event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const link = (event.target as Element).closest("a");
      if (!link) return;
      event.preventDefault();
      if (!link.hasAttribute("aria-current")) navigate(link.pathname);
    }}>
      <a href={base} aria-current={tab===""?"page":undefined}><Icon name="Overview"/>Overview</a>
      <a href={base + "/research"} aria-current={tab==="research"?"page":undefined}><Icon name="External"/>Company research</a>
      <a href={base + "/tailor"} aria-current={tab==="tailor"?"page":undefined}><Icon name="Document"/>Tailor CV</a>
      <a href={base + "/letter"} aria-current={tab==="letter"?"page":undefined}><Icon name="Mail"/>Cover letter</a>
      <a href={base + "/review"} aria-current={tab==="review"?"page":undefined}><Icon name="Check"/>Final review</a>
    </nav>
  </header>;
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
  const [eligibility, setEligibility] = useState(initial.get("eligibility") || "");
  const [workMode, setWorkMode] = useState(initial.get("work_mode") || "");
  const { categories: jobCategories, error: categoryError, refresh: refreshCategories } = useCategories();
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
      setSearch(query.get("search") || ""); setState(query.get("state") || ""); setEligibility(query.get("eligibility") || ""); setWorkMode(query.get("work_mode") || "");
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
    loadJobs({ search, state, eligibility, work_mode: workMode, field, status, sort, order, page, page_size: pageSize }, controller.signal)
      .then((result) => { if (!controller.signal.aborted) { setJobs(result.items); setTotal(result.total); } })
      .catch((reason: unknown) => { if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Jobs could not be loaded."); });
    return () => { controller.abort(); };
  }, [search, state, eligibility, workMode, field, status, sort, order, page, jobRefresh]);
  useEffect(() => { const refresh = () => setJobRefresh((value) => value + 1); window.addEventListener("job-saved", refresh); return () => window.removeEventListener("job-saved", refresh); }, []);
  const active = !!(search || state || eligibility || workMode || field || status || sort !== "date");
  const clear = () => { window.history.pushState({}, "", "/jobs"); window.dispatchEvent(new PopStateEvent("popstate")); };
  const changeFilter = (key: string, value: string) => writeQuery({ [key]: value }, true);
  const changeSort = (key: string) => {
    const next = sort === key ? (order === "asc" ? "desc" : "asc") : naturalOrder(key);
    writeQuery({ sort: key, order: next }, true);
  };
  if (error) return <main className="page-shell"><PageError error={error} retry={() => window.location.reload()} /></main>;
  if (!jobs) return <PageStatus label="Loading jobs" />;
  return <main className="page-shell dashboard-page">
    <section className="page-heading"><div><h1>Jobs</h1></div><button className="button button--primary" onClick={requestAddJob}><Icon name="Plus"/>Add job</button></section>
    <div className="list-controls jobs-controls"><input aria-label="Search jobs" placeholder="Search title, company or location" value={search} onChange={(event) => setSearch(event.target.value)} /><select aria-label="Filter state" value={state} onChange={(event) => changeFilter("state", event.target.value)}><option value="">All states</option>{["ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA", "Unknown"].map((item) => <option key={item}>{item}</option>)}</select><select className="jobs-filter--arrangement" aria-label="Filter work arrangement" value={workMode} onChange={(event) => changeFilter("work_mode", event.target.value)}><option value="">All arrangements</option>{["On-site", "Hybrid", "Remote", "Unclear", "Unknown"].map((item) => <option key={item}>{item}</option>)}</select><select aria-label="Filter field" value={field} onChange={(event) => changeFilter("field", event.target.value)}><option value="">All fields</option>{jobCategories.filter(c => c.status === "active" || c.job_count > 0).map(c => <option key={c.id} value={c.name}>{categoryLabel(c)}</option>)}</select><select aria-label="Filter application status" value={status} onChange={(event) => changeFilter("status", event.target.value)}><option value="">All statuses</option>{["Saved", "Applied", "In progress", "Interview", "Offer", "Rejected", "Withdrawn", "Archived", "Not started"].map((item) => <option key={item}>{item}</option>)}</select><select aria-label="Filter work-rights mentions" value={eligibility} onChange={e=>changeFilter("eligibility",e.target.value)}>
      <option value="">Work rights</option>
      {(["citizenship","permanent_residency","citizenship_or_permanent_residency","general_work_rights","sponsorship","security_clearance","no_requirement_stated"] as const).map(k=><option key={k} value={k}>{rightsLabel(k)}</option>)}
    </select><select aria-label="Sort jobs" value={sort} onChange={(event) => changeSort(event.target.value)}><option value="date">Newest</option><option value="title">Title</option><option value="follow_up">Follow-up</option></select></div>{Boolean(categoryError) && <p role="alert">Categories could not be loaded. <button onClick={() => void refreshCategories()}>Retry</button></p>}
    <div className="jobs-results">
      <p className="muted result-count">{total} matching job{total === 1 ? "" : "s"}{eligibility && " · Filtered by wording in the ad. Check the full conditions."}</p>
      {active && <button className="button button--quiet" onClick={clear}>Clear filters</button>}
    </div>
    {jobs.length === 0 ? active ? <section className="empty-state jobs-empty"><h2>No jobs match these filters</h2></section> : <section className="empty-state jobs-empty"><h2>No jobs yet</h2><p>Add a job URL or paste a description to get started.</p><button className="button button--primary" onClick={requestAddJob}>Add your first job</button></section> : <JobsTable jobs={jobs} sort={sort} direction={order} onSort={changeSort} />}
    {total > pageSize && <nav className="jobs-pager" aria-label="Jobs pages"><button className="button" disabled={page <= 1} onClick={() => writeQuery({ page: String(page - 1) })}>Previous</button><span>Showing {Math.min((page - 1) * pageSize + 1, total)} to {Math.min(page * pageSize, total)} of {total}</span><button className="button" disabled={page * pageSize >= total} onClick={() => writeQuery({ page: String(page + 1) })}>Next</button></nav>}
  </main>;
}

function JobsTable({ jobs, sort, direction, onSort }: { jobs: JobListItem[]; sort: string; direction: string; onSort: (key: string) => void }) {
  const header = (label: string, key?: string) => key ? <button className="table-sort-button" onClick={() => onSort(key)} aria-sort={sort === key ? (direction === "asc" ? "ascending" : "descending") : "none"}>{label}{sort === key && <span aria-hidden="true">{direction === "asc" ? " ↑" : " ↓"}</span>}</button> : label;
  return <div className="jobs-table-wrap" role="region" aria-label="Job results" tabIndex={0}><table className="jobs-table"><thead><tr><th>{header("Job", "title")}</th><th>Field</th><th>Location</th><th>Arrangement</th><th>Status</th><th>{header("Added", "date")}</th><th>{header("Next follow-up", "follow_up")}</th></tr></thead><tbody>{jobs.map((job) => { const location = formatJobLocation(job); return <tr key={job.id} tabIndex={0} onClick={() => navigate(`/jobs/${job.id}`)} onKeyDown={(event) => { if (event.key === "Enter") navigate(`/jobs/${job.id}`); }}><td><div className="job-identity"><CompanyMark company={job.company}/><strong>{job.title}</strong><span>{job.company}</span></div></td><td>{job.field || <span className="muted">—</span>}</td><td>{location.label}{job.state_conflict && <span className="state-conflict-chip" tabIndex={0} title={`Location says ${location.detected || "a different state"}, saved state is ${job.state_territory || "unknown"}`}>Check state</span>}</td><td>{job.work_mode || <span className="muted">Unknown</span>}</td><td><span className={`status-chip status-chip--${(job.application_status || "Saved").toLowerCase().replace(/\s+/g, "-")}`}>{job.application_status || "Saved"}</span></td><td>{job.date_added ? formatDate(job.date_added) : <span className="muted">—</span>}</td><td>{job.follow_up_date ? dueLabel(job.follow_up_date) : <span className="muted">None</span>}</td></tr>; })}</tbody></table></div>;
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
  if (value < today) return `Overdue by ${Math.max(1, days)} day${days === 1 ? "" : "s"} (${weekday} ${formatDate(value)})`;
  if (value === today) return "Due today";
  const until = Math.round((due.getTime() - start.getTime()) / 86400000);
  return `In ${Math.max(1, until)} day${until === 1 ? "" : "s"} (${weekday} ${formatDate(value)})`;
}

function addBusinessDaysUi(start: string, days: number) {
  const result = new Date(`${start}T00:00:00`);
  let remaining = days;
  while (remaining > 0) { result.setDate(result.getDate() + 1); if (result.getDay() !== 0 && result.getDay() !== 6) remaining -= 1; }
  return result.toISOString().slice(0, 10);
}

const configuredTimeZone = import.meta.env.VITE_APP_TIMEZONE || "Australia/Melbourne";

export function todayInConfiguredTimezone() {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: configuredTimeZone, year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
  return `${parts.find((part) => part.type === "year")?.value}-${parts.find((part) => part.type === "month")?.value}-${parts.find((part) => part.type === "day")?.value}`;
}

function isActiveStatus(status: string) {
  return !["Rejected", "Withdrawn", "Archived"].includes(status);
}

export type ReminderNoticeState = { applicationId: number; jobTitle: string; previousDate: string; error?: string };

export function ReminderNotice({ notice, onClose, onRestored, showUndo = true }: { notice: ReminderNoticeState; onClose: () => void; onRestored: (updated: Application) => void; showUndo?: boolean }) {
  const [busy, setBusy] = useState(false); const [error, setError] = useState(notice.error || "");
  useEffect(() => { const timer = window.setTimeout(onClose, 8000); return () => window.clearTimeout(timer); }, [notice, onClose]);
  async function undo() { if (busy) return; setBusy(true); try { onRestored(await updateApplication(notice.applicationId, { follow_up_date: notice.previousDate })); } catch (reason) { setError(reason instanceof Error ? reason.message : "Undo could not be completed."); } finally { setBusy(false); } }
  return <div className="reminder-notice" role="status"><span>{error || (notice.jobTitle === "Details updated" ? notice.jobTitle : `Reminder removed for ${notice.jobTitle}`)}</span>{showUndo && !error && <button className="button button--quiet" disabled={busy} onClick={undo}>Undo</button>}<button className="reminder-notice__close" aria-label="Close reminder notice" onClick={onClose}>×</button></div>;
}

export function ReminderControls({ applicationId, followUpDate, reminderState, onChanged, onConflict, onRemoved, onDelete }: { applicationId: number; followUpDate: string | null; reminderState: Application["reminder_state"]; onChanged: (updated: Application) => void; onConflict?: () => void; onRemoved?: (previousDate: string) => void; onDelete?: () => void }) {
  const [busy, setBusy] = useState(false); const [menu, setMenu] = useState(false); const [editing, setEditing] = useState(false); const [confirming, setConfirming] = useState(false); const [dateValue, setDateValue] = useState(followUpDate || ""); const [message, setMessage] = useState("");
  const menuTrigger = useRef<HTMLButtonElement>(null); const menuPopup = useRef<HTMLDivElement>(null); const dateTrigger = useRef<HTMLButtonElement>(null); const datePopup = useRef<HTMLDivElement>(null);
  useMenuDismiss(menu, () => setMenu(false), menuTrigger, menuPopup);
  useMenuDismiss(editing, () => setEditing(false), menuTrigger, datePopup);
  async function run(action: () => Promise<Application>, success?: () => void) { if (busy) return; setBusy(true); setMessage(""); try { const updated = await action(); success?.(); onChanged(updated); } catch (reason) { if (reason instanceof StudioApiError && reason.code === "REMINDER_CONFLICT") { setMessage("This reminder changed, refreshing"); onConflict?.(); } else setMessage(reason instanceof Error ? reason.message : "Reminder could not be updated."); } finally { setBusy(false); } }
  if (!followUpDate && reminderState === "stopped" && !onDelete) return null;
  if (!followUpDate && reminderState !== "stopped" && !onDelete) return <button className="button button--quiet" disabled={busy} onClick={() => run(() => setReminder(applicationId))}>Set reminder</button>;
  const dateObject = dateValue ? new Date(`${dateValue}T00:00:00`) : null; const weekend = dateObject && (dateObject.getDay() === 0 || dateObject.getDay() === 6); const passed = dateValue && dateValue < todayInConfiguredTimezone();
  return <div className="reminder-controls">{followUpDate && <button className="button" disabled={busy} onClick={() => run(() => markFollowedUp(applicationId, followUpDate))}><Icon name="Check"/>Mark followed up</button>}{!followUpDate && reminderState !== "stopped" && <button className="button button--quiet" disabled={busy} onClick={() => run(() => setReminder(applicationId))}>Set reminder</button>}{!followUpDate && reminderState === "stopped" && <span className="muted">Reminders stopped</span>}<div className="reminder-menu-wrap"><button ref={menuTrigger} className="button button--quiet" aria-haspopup="menu" aria-expanded={menu} disabled={busy} onClick={() => setMenu((value) => !value)} aria-label="More"><span aria-hidden="true" className="more-dots">...</span></button>{menu && <div ref={menuPopup} className="reminder-menu" role="menu"><button role="menuitem" onClick={() => { setDateValue(followUpDate || addBusinessDaysUi(todayInConfiguredTimezone(), 5)); setEditing(true); setMenu(false); }}>Change date</button>{followUpDate && <button role="menuitem" onClick={() => { setConfirming(true); setMenu(false); }}>Remove reminder</button>}{onDelete && <button role="menuitem" onClick={() => { setMenu(false); onDelete(); }}>Delete application</button>}</div>}</div>{confirming && <div className="reminder-confirm" role="dialog"><p>Stop reminders for this job?</p><button className="button button--primary" disabled={busy} onClick={() => run(() => removeReminder(applicationId), () => { setConfirming(false); onRemoved?.(followUpDate!); })}>Confirm</button><button className="button" onClick={() => setConfirming(false)}>Cancel</button></div>}{editing && <div ref={datePopup} className="reminder-popover" role="dialog"><label>Follow-up date<input type="date" value={dateValue} onChange={(event) => setDateValue(event.target.value)} /></label>{dateObject && <p>{dateObject.toLocaleDateString("en-AU", { weekday: "long" })}{weekend && <span className="reminder-weekend">This is a {dateObject.getDay() === 6 ? "Saturday" : "Sunday"}</span>}{passed && <span className="muted">This date has passed</span>}</p>}<button ref={dateTrigger} className="button button--quiet" disabled={busy} onClick={() => setDateValue(addBusinessDaysUi(todayInConfiguredTimezone(), 5))}>Use 5 business days from today</button><button className="button button--primary" disabled={busy || !dateValue} onClick={() => run(() => updateApplication(applicationId, { follow_up_date: dateValue }), () => setEditing(false))}>Save</button><button className="button" onClick={() => setEditing(false)}>Cancel</button></div>}{message && <span role="status" className="reminder-message">{message}</span>}</div>;
}

function ApplicationRow({ application, onChanged, onRemoved }: { application: Application; onChanged: () => void; onRemoved: (notice: ReminderNoticeState) => void }) {
  return <article className="application-row"><div><CompanyMark company={application.company}/><a className="row-link" href={`/jobs/${application.job_id}`}><strong>{application.job_title}</strong><span>{application.company}</span></a></div><span className="status-chip" data-status={application.current_status}>{application.current_status}</span><div className="application-contact"><strong>{application.contact_name || ""}{application.contact_role ? ` · ${application.contact_role}` : ""}</strong>{application.contact_email ? <a href={`mailto:${application.contact_email}`}>{application.contact_email}</a> : null}{application.contact_phone ? <a href={`tel:${application.contact_phone}`}>{application.contact_phone}</a> : null}{!application.contact_name && !application.contact_email && !application.contact_phone && <a href={`/jobs/${application.job_id}?edit=contact`}><Icon name="Person"/>Add contact</a>}</div><div className="application-followup"><strong className={application.follow_up_date && application.follow_up_date <= todayInConfiguredTimezone() ? "attention-date--due" : "muted"}>{application.follow_up_date ? dueLabel(application.follow_up_date) : application.reminder_state === "stopped" ? "Reminders stopped" : "No reminder"}</strong><ReminderControls applicationId={application.id} followUpDate={application.follow_up_date} reminderState={application.reminder_state} onChanged={onChanged} onRemoved={(previousDate) => onRemoved({ applicationId: application.id, jobTitle: application.job_title, previousDate })} /></div></article>;
}

export function barWidth(count: number, largest: number) {
  return largest > 0 ? `${Math.max(0, Math.min(100, count / largest * 100))}%` : "0%";
}

export function BarRow({ label, count, largest }: { label: string; count: number; largest: number }) {
  return <div className="bar-row" role="img" aria-label={`${label}, ${count}`}><span className="bar-row__label" title={label}>{label}</span><span className="bar-row__track"><i style={{ width: barWidth(count, largest) }} /></span><strong>{count}</strong></div>;
}

function OverviewSkeleton() {
  return <main className="page-shell dashboard-page overview-page"><section className="page-heading"><div><h1>Overview</h1><p className="muted">Your next job-search actions.</p></div><span className="skeleton skeleton--button" /></section><section className="overview-metrics" aria-label="Loading summary">{[1, 2, 3, 4].map((item) => <div className="overview-metric-skeleton" key={item}><span className="skeleton skeleton--number" /><span className="skeleton skeleton--line" /></div>)}</section><section className="overview-section overview-section--attention"><div className="section-heading"><h2><Icon name="Clock"/>Needs attention</h2></div><div className="overview-loading-rows">{[1, 2, 3].map((item) => <span className="skeleton skeleton--row" key={item} />)}</div></section><div className="overview-chart-grid">{[1, 2].map((item) => <section className="overview-section" key={item}><span className="skeleton skeleton--line" /><div className="overview-loading-bars">{[1, 2, 3, 4, 5].map((bar) => <span className="skeleton skeleton--bar" key={bar} />)}</div></section>)}</div></main>;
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
  const followUpRow = (item: DashboardAttention) => { const openJob = (event: React.MouseEvent<HTMLElement>) => { if (!(event.target as HTMLElement).closest("a,button")) navigate(`/jobs/${item.job_id}`); }; return <article className="attention-row" key={item.application_id} onClick={openJob}><div><CompanyMark company={item.company}/><a className="row-link" href={`/jobs/${item.job_id}`}><strong>{item.job_title}</strong></a><span>{item.company}</span></div><div className="attention-contact">{item.contact_name ? <strong>{item.contact_name}</strong> : <a href={`/jobs/${item.job_id}?edit=contact`}><Icon name="Person"/>Add contact</a>}{item.contact_email ? <span>{item.contact_email}</span> : !item.contact_phone && !item.contact_name && <span>No recruiter saved</span>}{item.contact_phone && <span>{item.contact_phone}</span>}</div><span className={`status-chip status-chip--${item.status.toLowerCase().replace(/\s+/g, "-")}`}>{item.status}</span><span className={`attention-date${item.due_state !== "upcoming" ? " attention-date--due" : ""}`}>{dueLabel(item.follow_up_date)}</span><div className="compact-actions"><ReminderControls applicationId={item.application_id} followUpDate={item.follow_up_date} reminderState="active" onChanged={() => reload()} onConflict={reload} onRemoved={(previousDate) => { setReminderNotice({ applicationId: item.application_id, jobTitle: item.job_title, previousDate }); reload(); }} /></div></article>; };
  return <main className="page-shell dashboard-page overview-page">
    <section className="page-heading"><div><h1>Overview</h1><p className="muted">Your next job-search actions.</p></div><button className="button button--primary" onClick={requestAddJob}><Icon name="Plus"/>Add job</button></section>
    <section className="overview-metrics" aria-label="Job search summary"><a href="/jobs"><Icon name="Jobs"/><strong>{summary.counts.saved_jobs}</strong><span>Saved jobs</span></a><a href="/applications"><Icon name="Applications"/><strong>{summary.counts.active_applications}</strong><span>Active applications</span></a><a href="/applications?status=Interview"><Icon name="Interview"/><strong>{summary.counts.interviews}</strong><span>Interviews</span></a><a className={summary.counts.followups_due > 0 ? "metric--due" : ""} href="/applications?sort=follow_up"><Icon name="Due"/><strong>{summary.counts.followups_due}</strong><span>Follow-ups due</span></a></section>
    <section className="overview-section overview-section--attention"><div className="section-heading"><h2><Icon name="Clock"/>Needs attention</h2><a href="/applications?sort=follow_up">View all</a></div>{summary.needs_attention.length ? <div className="attention-list">{summary.needs_attention.map(followUpRow)}</div> : <div className="empty-state"><h3>Nothing needs attention.</h3><p>Add a follow up date to an application to see it here.</p></div>}{summary.needs_attention_total > 5 && <p className="muted">Showing 5 of {summary.needs_attention_total}</p>}</section>
    <div className="overview-chart-grid"><section className="overview-section"><div className="section-heading"><div><h2><Icon name="Chart"/>Application pipeline</h2></div><a href="/applications">View all</a></div><div className="bar-list">{["Saved", "Applied", "Interview", "Offer", "Rejected"].map((status) => <BarRow key={status} label={status} count={summary.pipeline[status] || 0} largest={Math.max(...Object.values(summary.pipeline), 0)} />)}</div></section><section className="overview-section"><div className="section-heading"><div><h2><Icon name="Folder"/>Applications by field</h2></div><span className="muted">All time</span></div>{Object.keys(summary.by_field).filter((field) => field !== "Not set").length === 0 ? <div className="empty-state"><h3>{summary.counts.saved_jobs ? "Set a field on your jobs to see this trend." : "Add a job to get started."}</h3><a href="/jobs">Open Jobs</a></div> : <div className="bar-list">{Object.entries(summary.by_field).sort(([a, av], [b, bv]) => a === "Not set" ? 1 : b === "Not set" ? -1 : bv - av || a.localeCompare(b)).map(([field, count]) => <BarRow key={field} label={field} count={count} largest={Math.max(...Object.values(summary.by_field), 0)} />)}</div>}</section></div>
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
  return <main className="page-shell dashboard-page"><section className="page-heading"><div><h1>{overview ? "Overview" : "Applications"}</h1><p className="muted">{overview ? "Your saved applications and next follow-ups." : `${applications.length} applications`}</p></div><button className="button button--primary" onClick={() => navigate("/jobs/new")}><Icon name="Plus"/>Add job</button></section>{!overview && <div className="list-controls"><input aria-label="Search applications" placeholder="Search title or company" value={search} onChange={(event) => setSearch(event.target.value)} /><select aria-label="Filter status" value={status} onChange={(event) => setStatus(event.target.value)}><option value="">All statuses</option>{[...new Set(applications.map((item) => item.current_status))].map((item) => <option key={item}>{item}</option>)}</select><select aria-label="Sort applications" value={sort} onChange={(event) => setSort(event.target.value)}><option value="date">Newest</option><option value="title">Title</option><option value="company">Company</option><option value="follow_up">Follow-up due</option></select>{(search || status) && <button className="button button--quiet" onClick={() => { setSearch(""); setStatus(""); }}>Clear filters</button>}</div>}{visible.length ? <section className="application-list" aria-label="Applications">{visible.map((application) => <ApplicationRow key={application.id} application={application} onChanged={() => reload()} onRemoved={(notice) => { setReminderNotice(notice); reload(); }} />)}</section> : <section className="empty-state"><h2>{overview ? "No follow-ups scheduled" : "No applications found"}</h2><p>{overview ? "Add a reminder from an application when you need to follow up." : "Try changing the search or filters."}</p></section>}{overview && <button className="button" onClick={() => navigate("/applications")}>View applications</button>}{reminderNotice && <ReminderNotice notice={reminderNotice} onClose={() => setReminderNotice(null)} onRestored={() => { setReminderNotice(null); reload(); }} />}</main>;
}

function LegacyCvLibraryPage() {
  const query = new URLSearchParams(window.location.search); const [cvs, setCvs] = useState<CvLibraryItem[] | null>(null); const [pool, setPool] = useState<CvPoolItem[] | null>(null); const [archived, setArchived] = useState(query.get("archived") === "1"); const [category, setCategory] = useState(query.get("category") || ""); const [dialog, setDialog] = useState(false); const [menuFor, setMenuFor] = useState<number | null>(null); const [notice, setNotice] = useState("");
  const [error, setError] = useState<string | null>(null);
  const reload = () => { setError(null); setCvs(null); Promise.all([loadCvLibrary({ include_archived: true }), loadCvPool()]).then(([items, categories]) => { setCvs(items); setPool(categories); }).catch((reason) => setError(formatApiError(reason, "CVs could not be loaded."))); };
  useEffect(() => { const q = new URLSearchParams(); if (category) q.set("category", category); if (archived) q.set("archived", "1"); window.history.replaceState({}, "", `/cv-library${q.size ? `?${q}` : ""}`); reload(); }, [category, archived]);
  if (error) return <main className="page-shell"><PageError error={error} retry={reload} /></main>;
  if (!cvs || !pool) return <PageStatus label="Loading CV library" />;
  const hasArchived = cvs.some(cv => cv.status === "archived"); const visible = cvs.filter(cv => (archived || cv.status !== "archived") && (category === "none" ? !cv.category : !category || cv.category === category)); const uncategorised = cvs.filter(cv => !cv.category && cv.status !== "archived").length;
  return <main className="page-shell dashboard-page"><section className="page-heading"><div><h1>CV Library</h1><p className="muted">Your base CVs. The app picks the best match for each job.</p></div><button className="button button--primary" onClick={() => setDialog(true)}>Add CV</button></section><div className="cv-toolbar"><label><input type="checkbox" checked={archived} onChange={e => setArchived(e.target.checked)} /> Show archived</label></div><section className="cv-pool-grid" aria-label="CV pool">{pool.map(item => <button key={item.category} className={`cv-pool-card ${item.job_count && !item.primary_cv ? "cv-pool-card--warning" : ""}`} aria-pressed={category === item.category} onClick={() => setCategory(item.category === "Not set" ? "" : item.category)}><span className="eyebrow">{item.category}</span><strong>{item.primary_cv?.label || "No CV yet"}</strong><span className="muted">{item.primary_cv ? `${item.active_cv_count} CVs, ${item.job_count} jobs` : item.job_count ? `${item.job_count} jobs, no CV yet` : `${item.active_cv_count} CVs, ${item.job_count} jobs`}</span>{!item.primary_cv && <span className="button cv-pool-add">Add CV</span>}</button>)}</section>{uncategorised > 0 && <aside className="cv-uncategorised">{uncategorised} CV(s) have no category. <button className="plain-link" onClick={() => setCategory("")}>Choose a category</button></aside>}{category && <div className="filter-chip">Showing {category} <button onClick={() => setCategory("")}>×</button></div>}<div className="cv-table-wrap"><table className="cv-table"><thead><tr><th>CV</th><th>Category</th><th>Format</th><th>Updated</th><th>Best match for</th><th>Status</th></tr></thead><tbody>{cvs.map(cv => <tr key={cv.id} onClick={() => navigate(`/cv-library/${cv.id}`)}><td><a className="row-link" href={`/cv-library/${cv.id}`} onClick={e => e.stopPropagation()}><strong>{cv.label || cv.name}</strong><span>{cv.original_file_name || cv.source_filename || "DOCX"}</span></a>{cv.is_primary && <small className="primary-chip">Primary</small>}</td><td>{cv.category || <span className="muted">Not set</span>}</td><td>DOCX</td><td>{cv.updated_at ? formatDate(cv.updated_at.slice(0, 10)) : "—"}</td><td>{cv.best_match_job_count ? `${cv.best_match_job_count} jobs` : <span className="muted">—</span>}</td><td><span className="status-chip">{cv.status === "archived" ? "Archived" : cv.parse_status === "needs_attention" ? "Needs attention" : "Ready"}</span></td></tr>)}</tbody></table></div>{dialog && <CvUploadDialog category={category} onClose={() => setDialog(false)} onSaved={() => { setDialog(false); reload(); }} />}</main>;
}

function CvUploadDialog({ category, onClose, onSaved }: { category: string; onClose: () => void; onSaved: () => void }) { const [file, setFile] = useState<File | null>(null); const [label, setLabel] = useState(""); const [selectedCategory, setSelectedCategory] = useState(category); const [error, setError] = useState(""); const [busy, setBusy] = useState(false); async function submit(e: FormEvent) { e.preventDefault(); if (!file || !label || !selectedCategory) { setError("Choose a file, label and category."); return; } setBusy(true); try { await createCv(file, label, selectedCategory, false); onSaved(); } catch (reason) { setError(formatApiError(reason)); } finally { setBusy(false); } } return <div className="overlay-backdrop"><section className="overlay-card" role="dialog" aria-modal="true" aria-labelledby="cv-dialog-title"><div className="detail-card__heading"><h2 id="cv-dialog-title">Add CV</h2><button className="button" onClick={onClose} disabled={busy}>×</button></div><form onSubmit={submit}><label>CV file<input type="file" accept=".docx" onChange={e => setFile(e.target.files?.[0] || null)} /></label><label>Label<input required value={label} onChange={e => setLabel(e.target.value)} /></label><label>Category<select required value={selectedCategory} onChange={e => setSelectedCategory(e.target.value)}><option value="">Choose a category</option>{["Networking","Cloud","Cybersecurity","IT Support","Infrastructure and Systems"].map(item => <option key={item}>{item}</option>)}</select></label>{error && <div className="inline-error" role="alert">{error}</div>}<div className="card-actions"><button className="button button--primary" disabled={busy}>{busy ? "Uploading…" : "Add CV"}</button><button type="button" className="button" onClick={onClose} disabled={busy}>Cancel</button></div></form></section></div>; }

export function CvDetailPage({ cvId }: { cvId: number }) {
  const [detail, setDetail] = useState<CvDetail | null>(null);
  const [preview, setPreview] = useState<Awaited<ReturnType<typeof loadCvPreview>> | null>(null);
  const [hidden, setHidden] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    loadCvDetail(cvId).then(value => {
      if (active) setDetail(value);
    }).catch(e => { if (active) setError(formatApiError(e, "CV not found")); });
    return () => { active = false; };
  }, [cvId]);

  useEffect(() => {
    let active = true;
    loadCvPreview(cvId, hidden).then(value => {
      if (active) setPreview(value);
    }).catch(e => { if (active) setError(formatApiError(e, "Preview unavailable")); });
    return () => { active = false; };
  }, [cvId, hidden]);

  if (error) return <main className="page-shell"><PageError error={error} /></main>;
  if (!detail) return <PageStatus label="Loading CV" />;
  const title = detail.label || detail.name;
  return <main className="page-shell dashboard-page cv-detail">
    <a className="button" href="/cv-library"><Icon name="Back"/>Back to CV Library</a>
    <section className="page-heading">
      <div>
        <h1>{title}</h1>
        {detail.category && detail.category.trim().toLowerCase() !== title.trim().toLowerCase() &&
          <p className="muted">{detail.category}</p>}
      </div>
      <span className="status-chip">{detail.status === "archived" ? "Archived" : "Ready"}</span>
    </section>
    <div className="cv-detail-grid">
      <section className="detail-card">
        <div className="detail-card__heading">
          <h2>Preview</h2>
          <label><input type="checkbox" checked={hidden} onChange={e => {
            setPreview(null);
            setHidden(e.target.checked);
          }} /> Contact details hidden</label>
        </div>
        {preview ? preview.sections.map(section => <section className="cv-section" key={section.name}>
          <h3>{section.name}</h3>
          {section.items.map((item,i) => <p key={i}>{item.text}</p>)}
        </section>) : <p role="status">Loading preview…</p>}
      </section>
      <aside className="detail-card">
        <h2>File</h2>
        <p>{detail.original_file_name || detail.source_filename}</p>
        <p className="muted">Version {detail.version || 1}</p>
        <div className="cv-downloads">
          {detail.versions.map(v => <a className="button" key={v.version}
            href={`/api/cvs/${cvId}/download?version=${v.version}`}>Download version {v.version}</a>)}
        </div>
      </aside>
    </div>
  </main>;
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

export { ResearchPage } from "./ResearchPage";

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

function JobDetailPage({ jobId, onJob }: { jobId: number; onJob:(job:JobListItem)=>void }) {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [jobApplication, setJobApplication] = useState<Application | null>(null);
  const [analysis, setAnalysis] = useState<JobAnalysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [analysing, setAnalysing] = useState(false);
  const [editingAnalysis, setEditingAnalysis] = useState(false);
  const [analysisDirty, setAnalysisDirty] = useState(false);
  const [descriptionCorrection, setDescriptionCorrection] = useState<DescriptionCorrection | null>(null);
  const [form, setForm] = useState({ title: "", company: "", location: "", work_mode: "", state_territory: "", field: "", contact_name: "", contact_role: "", contact_email: "", contact_phone: "" });
  const [detailOptions, setDetailOptions] = useState({ states: states.map(([code]) => code), work_arrangements: ["On-site", "Hybrid", "Remote", "Unknown"], fields: [] as string[] });
  const [detection, setDetection] = useState<any>(null);
  const [detecting, setDetecting] = useState(false);
  const [detailsNotice, setDetailsNotice] = useState<ReminderNoticeState | null>(null);
  const [applyingDetails, setApplyingDetails] = useState(false);
  const [lastDetectionApply, setLastDetectionApply] = useState<{ fields: string[]; overwrite: boolean } | null>(null);
  const [noChangeNote, setNoChangeNote] = useState<string | null>(null);
  const contactRequested = new URLSearchParams(window.location.search).get("edit") === "contact";
  useEffect(() => { if (!noChangeNote) return; const timer = window.setTimeout(() => setNoChangeNote(null), 4000); return () => window.clearTimeout(timer); }, [noChangeNote]);
  useEffect(() => {
    let active = true;
    Promise.all([loadJob(jobId), loadJobAnalysis(jobId), loadApplications(), loadJobDetailsOptions().catch(() => ({ states: states.map(([code]) => code), work_arrangements: ["On-site", "Hybrid", "Remote"], fields: [] }))])
      .then(([loadedJob, loadedAnalysis, applications, options]) => {
        if (!active) return;
        setJob(loadedJob);
        const application = applications.find((item) => item.job_id === jobId) ?? null;
        setForm({ title: loadedJob.title, company: loadedJob.company, location: loadedJob.location ?? "", work_mode: loadedJob.arrangement_note ? "Unknown" : (loadedJob.work_mode ?? "Unknown"), state_territory: canonicalState(loadedJob.state_territory ?? ""), field: loadedJob.field ?? "", contact_name: application?.contact_name ?? loadedJob.contact_name ?? "", contact_role: application?.contact_role ?? loadedJob.contact_role ?? "", contact_email: application?.contact_email ?? loadedJob.contact_email ?? "", contact_phone: application?.contact_phone ?? loadedJob.contact_phone ?? "" });
        setAnalysis(loadedAnalysis);
        setJobApplication(application);
        setDetailOptions(options);
        // This is optional legacy-review metadata. It must never block the saved-job page.
        loadDescriptionCorrection(jobId).then((correction) => { if (active) setDescriptionCorrection(correction); }).catch(() => undefined);
      })
      .catch((reason: unknown) => { if (active) setLoadError(formatApiError(reason, "The job could not be loaded.")); });
    return () => { active = false; };
  }, [jobId]);
  useUnsavedChanges((editingAnalysis && analysisDirty) || (!!job && editing && Object.entries(form).some(([key,value]) => value !== (key === "state_territory" ? canonicalState(job.state_territory ?? "") : job[key as keyof JobDetail] ?? ""))));
  useEffect(()=>{
    if (job) onJob({...job, application_status: jobApplication?.current_status ?? job.application_status});
  },[job,jobApplication?.current_status,onJob]);
  if (loadError) return <main className="page-shell"><PageError error={loadError} retry={() => { setLoadError(null); window.location.reload(); }} /></main>;
  if (!job || !analysis) return <PageStatus label="Loading job details" />;
  const currentAnalysis = analysis;
  const normaliseFormValue = (key: string, value: string | null | undefined) => key === "work_mode" ? (value === "" || value === "Unknown" || value == null ? null : value) : (value === "" || value === "Not set" || value == null ? null : value);
  const jobFieldKeys = ["title", "company", "location", "work_mode", "state_territory", "field"] as const;
  const changedJobFields = jobFieldKeys.filter((key) => normaliseFormValue(key, form[key]) !== normaliseFormValue(key, key === "state_territory" ? canonicalState(job.state_territory ?? "") : (job[key] as string | null | undefined)))
    .reduce((result, key) => ({ ...result, [key]: form[key] === "" ? null : form[key] }), {} as Partial<typeof form>);
  const contactChanged = !!jobApplication && ["contact_name", "contact_role", "contact_email", "contact_phone"].some((key) => form[key as keyof typeof form] !== (jobApplication[key as keyof Application] as string || ""));
  async function saveDetails(event: FormEvent) { event.preventDefault(); setError(null); if (!Object.keys(changedJobFields).length && !contactChanged) { setNoChangeNote("No changes to save"); return; } try { const updated = Object.keys(changedJobFields).length ? await updateJob(jobId, changedJobFields) : job; if (jobApplication && contactChanged) setJobApplication(await updateApplication(jobApplication.id, { contact_name: form.contact_name, contact_role: form.contact_role, contact_email: form.contact_email, contact_phone: form.contact_phone })); setJob(updated); setNoChangeNote(null); setEditing(false); window.dispatchEvent(new Event("job-updated")); } catch (reason) { setError(formatApiError(reason, "The job details could not be saved.")); } }
  async function runDetection() { setDetecting(true); setError(null); try { setDetection(await detectJobDetails(jobId)); } catch (reason) { setError(formatApiError(reason, "Details could not be detected.", "detecting job details")); } finally { setDetecting(false); } }
  async function applyDetection(fields: string[], overwrite: boolean) { setApplyingDetails(true); setLastDetectionApply({ fields, overwrite }); setError(null); try { const updated = await applyDetectedDetails(jobId, fields, overwrite); setJob(updated); setForm((current) => ({ ...current, work_mode: updated.work_mode || "Unknown", state_territory: canonicalState(updated.state_territory ?? ""), field: updated.field || "" })); try { const refreshed = await loadJob(jobId); setJob(refreshed); setForm((current) => ({ ...current, work_mode: refreshed.work_mode || "Unknown", state_territory: canonicalState(refreshed.state_territory ?? ""), field: refreshed.field || "" })); } catch { setError("Details were saved, but the page could not refresh."); } setDetection(null); setDetailsNotice({ applicationId: 0, jobTitle: "Details updated", previousDate: "" }); } catch (reason) { setError(formatApiError(reason, "The request could not be completed.", "applying detected details")); } finally { setApplyingDetails(false); } }
  async function runAnalysis() { setAnalysing(true); setError(null); try { setAnalysis(await analyseJob(jobId)); } catch (reason) { setError(reason instanceof Error ? reason.message : "The job could not be analysed."); } finally { setAnalysing(false); } }
  async function saveAnalysis() { setError(null); try { setAnalysis(await updateJobAnalysis(jobId, { criteria: currentAnalysis.criteria, locations: currentAnalysis.locations, work_arrangement: currentAnalysis.work_arrangement, work_rights: currentAnalysis.work_rights })); setEditingAnalysis(false); setAnalysisDirty(false); } catch (reason) { setError(formatApiError(reason, "The analysis correction could not be saved.")); } }
  const setField = (key: keyof typeof form, value: string) => setForm((current) => ({ ...current, [key]: value }));
  const setCriterionStrength = (id: string, strength: Criterion["strength"]) => setAnalysis({ ...currentAnalysis, criteria: currentAnalysis.criteria.map((item) => item.id === id ? { ...item, strength } : item) });
  const setRightStatus = (index: number, status: WorkRightsFinding["status"]) => setAnalysis({ ...currentAnalysis, work_rights: currentAnalysis.work_rights.map((item, itemIndex) => itemIndex === index ? { ...item, status } : item) });
  async function acceptCorrection() { try { setDescriptionCorrection(await acceptDescriptionCorrection(jobId)); setError(null); } catch (reason) { setError(reason instanceof Error ? reason.message : "The description correction could not be accepted."); } }
  return <main className="page-shell job-detail">
    {error && !detection && <div className="inline-error" role="alert">{error}{error === "Details were saved, but the page could not refresh." && <button type="button" className="button button--quiet" onClick={() => window.location.reload()}>Refresh</button>}</div>}
    <div className="role-layout"><div className="role-facts">
    <section className="detail-card"><div className="detail-card__heading"><div><h2><Icon name="Jobs"/>Job details</h2></div><div className="detail-actions">{!editing && <button className="button" onClick={() => setEditing(true)}><Icon name="Edit"/>Edit details</button>}{job.source_url && <a className="button" href={job.source_url} target="_blank" rel="noreferrer"><Icon name="External"/>Open source</a>}</div></div>{job.state_conflict && <div className="review-notice" role="status"><strong>Location and state need review.</strong><p>The saved state does not match the state named in the location. No value was changed.</p></div>}{editing ? <JobDetailsForm values={form} options={detailOptions} sources={{ state_territory: job.state_source, work_mode: job.arrangement_source, field: job.field_source }} arrangementNote={job.arrangement_note} onChange={(key, value) => setField(key, value)} onSubmit={saveDetails} onCancel={() => { setNoChangeNote(null); setEditing(false); }} onDetect={runDetection} detecting={detecting} proposal={detection} applying={applyingDetails} detectionError={error} onRetryApply={() => lastDetectionApply && applyDetection(lastDetectionApply.fields, lastDetectionApply.overwrite)} onApplyDetection={applyDetection} onCancelDetection={() => { setDetection(null); setError(null); }} noChanges={!Object.keys(changedJobFields).length && !contactChanged} noChangesNote={noChangeNote} /> : <dl className="detail-grid"><div><dt>Source</dt><dd>{job.source_url ? "Imported from URL" : "Pasted description"}</dd></div><div><dt>Field</dt><dd>{<CategoryValue value={job.field} />}{job.field_source === "auto" && <small className="auto-label">Auto</small>}</dd></div><div><dt>Arrangement</dt><dd>{job.work_mode || "Unknown"}{job.arrangement_source === "auto" && <small className="auto-label">Auto</small>}</dd></div><div><dt>State</dt><dd>{job.state_territory || "Not set"}{job.state_source === "auto" && <small className="auto-label">Auto</small>}</dd></div></dl>}</section>
    <RecruiterCard application={jobApplication} onSaved={setJobApplication} startEditing={contactRequested} /></div>
    <ApplicationCard application={jobApplication} onSaved={setJobApplication} onDeleted={() => { setJobApplication(null); setJob({ ...job, application_status: "Saved" }); setDetailsNotice(null); window.dispatchEvent(new Event("job-updated")); }} onNotice={setDetailsNotice} /></div>
    {detailsNotice && <ReminderNotice notice={detailsNotice} onClose={() => setDetailsNotice(null)} onRestored={updated => { setJobApplication(updated); setDetailsNotice(null); }} showUndo={detailsNotice.applicationId !== 0} />}
    {!!job.tailored_versions?.length && <section className="detail-card saved-versions">
      <h2><Icon name="Document"/>Tailored CVs</h2>
      {job.tailored_versions.map((version, index, versions) => <a className="button" key={version.id}
        href={`/api/jobs/${jobId}/documents/${version.id}`} download>
        Download v{versions.length-index} · {new Date(version.created_at).toLocaleString("en-AU")}</a>)}
    </section>}
    <section className="detail-card analysis-card"><div className="detail-card__heading"><div><h2><Icon name="Chart"/>Requirements</h2></div><div className="detail-actions"><button type="button" className="button" disabled={analysing} onClick={runAnalysis}>{analysing ? "Reanalysing…" : analysis.state === "ready" ? "Reanalyse" : "Analyse job"}</button>{analysis.state === "ready" && <button type="button" className="button" onClick={() => setEditingAnalysis((value) => !value)}>{editingAnalysis ? "Cancel" : "Correct analysis"}</button>}</div></div>{analysis.state === "not_assessed" ? <div className="empty-state"><h3>Job analysis has not run</h3><p>Review the saved posting, then analyse its requirements.</p></div> : <><p className="muted">Source: saved job description · {analysis.user_confirmed ? "Includes your corrections" : "Extracted for review"}</p>{analysis.criteria.length ? <div className="analysis-list">{analysis.criteria.map((criterion) => <article className="analysis-row" key={criterion.id}><div><strong>{criterion.summary_state === "ready" && criterion.summary ? criterion.summary : criterion.text}</strong>{!!criterion.details?.length && <ul>{criterion.details.map(detail => <li key={detail}>{detail}</li>)}</ul>}<details><summary>View source</summary>{criterion.source_match === "matched" ? <>{criterion.basis && <p>{criterion.basis}</p>}{(criterion.passages?.length ? criterion.passages : [criterion.source_quote]).map(quote => <blockquote key={quote}>{quote}</blockquote>)}</> : <p className="muted">The saved source passage could not be matched to the current job description. Reanalyse to review it safely.</p>}</details></div>{editingAnalysis ? <select value={criterion.strength} onChange={(event) => { setAnalysisDirty(true); setCriterionStrength(criterion.id, event.target.value as Criterion["strength"]); }}><option value="required">Required</option><option value="preferred">Preferred</option><option value="expected">Stated expectation</option><option value="unclear">Unclear</option></select> : <span className={`status-chip status-chip--${criterion.strength}`}>{strengthLabel(criterion.strength)}</span>}</article>)}</div> : <p className="muted">No clear requirements were found in the saved description.</p>}{analysis.summary_refresh_required && <div className="review-notice" role="status"><strong>Older requirement display needs refresh</strong><p>Reanalyse to create concise summaries. Your saved job description and corrections are preserved.</p></div>}{analysis.work_rights.some((finding) => finding.category === "sponsorship" && finding.status !== "not_stated") && <p className="compact-eligibility"><strong>Sponsorship:</strong> {analysis.work_rights.find((finding) => finding.category === "sponsorship")?.status === "required" ? "Required" : "Mentioned — review posting"}</p>}{error && <div className="inline-error" role="alert">{error}</div>}{editingAnalysis && <div className="form-actions"><button type="button" className="button button--primary" onClick={saveAnalysis}>Save analysis corrections</button></div>}</>}</section>
    {descriptionCorrection && !descriptionCorrection.accepted && <section className="detail-card correction-card"><div className="detail-card__heading"><div><h2>Review a cleaned description</h2><p className="muted">The saved original is unchanged. Accept only if the proposed version contains this role and no unrelated listings.</p></div><button className="button button--primary" onClick={acceptCorrection}>Accept correction</button></div><details><summary>Compare proposed version</summary><div className="correction-comparison"><div><strong>Saved original</strong><p>{descriptionCorrection.original_text}</p></div><div><strong>Proposed cleaned version</strong><p>{descriptionCorrection.candidate_text}</p></div></div></details></section>}
    <section className="detail-card"><div className="detail-card__heading"><h2><Icon name="Document"/>Job description</h2></div><details className="job-description-disclosure"><summary>View saved description</summary><p className="job-description">{job.raw_description || "No description was saved."}</p></details></section></main>;
}








