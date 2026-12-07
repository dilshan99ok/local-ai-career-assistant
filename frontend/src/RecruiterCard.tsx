import { FormEvent, useState } from "react";
import { updateApplication } from "./api";
import type { Application } from "./types";

export function RecruiterCard({ application, onSaved }: { application: Application | null; onSaved: (application: Application) => void }) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ name: application?.contact_name || "", role: application?.contact_role || "", email: application?.contact_email || "", phone: application?.contact_phone || "" });
  if (!application) return <section className="detail-card recruiter-card"><div className="detail-card__heading"><h2>Recruiter / follow-up contact</h2><span className="muted">No application saved</span></div></section>;
  const currentApplication = application;
  function set(key: keyof typeof form, value: string) { setForm((current) => ({ ...current, [key]: value })); }
  async function save(event: FormEvent) { event.preventDefault(); setError(""); if (form.email && !/^\S+@\S+\.\S+$/.test(form.email)) { setError("Enter a valid email address."); return; } setBusy(true); try { onSaved(await updateApplication(currentApplication.id, { contact_name: form.name, contact_role: form.role, contact_email: form.email, contact_phone: form.phone })); setEditing(false); } catch (reason) { setError(reason instanceof Error ? reason.message : "The contact could not be saved."); } finally { setBusy(false); } }
  return <section className="detail-card recruiter-card"><div className="detail-card__heading"><h2>Recruiter / follow-up contact</h2><button className="button button--quiet" onClick={() => setEditing((value) => !value)}>{editing ? "Cancel" : "Edit"}</button></div>{editing ? <form className="recruiter-form" onSubmit={save}><label>Name<input value={form.name} onChange={(e) => set("name", e.target.value)} /></label><label>Role<input value={form.role} onChange={(e) => set("role", e.target.value)} /></label><label>Email<input type="email" value={form.email} onChange={(e) => set("email", e.target.value)} /></label><label>Phone<input value={form.phone} onChange={(e) => set("phone", e.target.value)} /></label>{error && <p className="inline-error" role="alert">{error}</p>}<button className="button button--primary" disabled={busy}>{busy ? "Saving…" : "Save contact"}</button></form> : <p>{application.contact_name || "No recruiter saved"}{application.contact_role ? ` · ${application.contact_role}` : ""}<br /><span className="muted">{application.contact_email || ""}{application.contact_phone ? ` · ${application.contact_phone}` : ""}</span></p>}</section>;
}
