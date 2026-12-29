import { Icon } from "./DashboardArt";
import { useUnsavedChanges } from "./Dashboard";
import { FormEvent, useEffect, useState } from "react";
import { formatApiError, updateApplication } from "./api";
import type { Application } from "./types";

export function RecruiterCard({ application, onSaved, startEditing = false }: { application: Application | null; onSaved: (application: Application) => void; startEditing?: boolean }) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [emailError, setEmailError] = useState("");
  const [phoneError, setPhoneError] = useState("");
  const [form, setForm] = useState({ name: application?.contact_name || "", role: application?.contact_role || "", email: application?.contact_email || "", phone: application?.contact_phone || "" });


  useEffect(() => { if (startEditing && application) { setEditing(true); window.setTimeout(() => document.querySelector<HTMLInputElement>(".recruiter-card input")?.focus(), 0); document.querySelector(".recruiter-card")?.scrollIntoView({ behavior: "smooth", block: "center" }); } }, [startEditing, application?.id]);
  useUnsavedChanges(editing && !!application && (form.name !== (application.contact_name || "") ||
    form.role !== (application.contact_role || "") || form.email !== (application.contact_email || "") ||
    form.phone !== (application.contact_phone || "")));
  if (!application) return <section className="detail-card recruiter-card"><div className="detail-card__heading"><h2><Icon name="Contact"/>Recruiter</h2><span className="muted">No application saved</span></div></section>;
  const currentApplication = application;
  function set(key: keyof typeof form, value: string) { setForm((current) => ({ ...current, [key]: value })); }
  async function save(event: FormEvent) { event.preventDefault(); setError(""); setEmailError(""); setPhoneError(""); const values = Object.fromEntries(Object.entries(form).map(([key, value]) => [key, value.trim()])) as typeof form; if (values.email && !/^\S+@\S+\.\S+$/.test(values.email)) setEmailError("Enter a valid email address."); if (values.phone && !/^[\d +()\-]+$/.test(values.phone)) setPhoneError("Use only digits, spaces, plus, minus or brackets in the phone number."); if ((values.email && !/^\S+@\S+\.\S+$/.test(values.email)) || (values.phone && !/^[\d +()\-]+$/.test(values.phone))) return; setForm(values); setBusy(true); try { onSaved(await updateApplication(currentApplication.id, { contact_name: values.name, contact_role: values.role, contact_email: values.email, contact_phone: values.phone })); setEditing(false); } catch (reason) { setError(formatApiError(reason, "The contact could not be saved.")); } finally { setBusy(false); } }
  return <section className="detail-card recruiter-card"><div className="detail-card__heading"><h2><Icon name="Contact"/>Recruiter</h2>{!editing && <button className="button button--quiet" onClick={() => setEditing(true)}><Icon name="Edit"/>Edit</button>}</div>{editing ? <form className="recruiter-form" onSubmit={save}><label>Name<input value={form.name} onChange={(e) => set("name", e.target.value)} /></label><label>Role<input value={form.role} onChange={(e) => set("role", e.target.value)} /></label><label>Email<input type="text" inputMode="email" value={form.email} onChange={(e) => set("email", e.target.value)} />{emailError && <span className="field-error" role="alert">{emailError}</span>}</label><label>Phone<input value={form.phone} onChange={(e) => set("phone", e.target.value)} />{phoneError && <span className="field-error" role="alert">{phoneError}</span>}</label>{error && <p className="inline-error recruiter-form__error" role="alert">{error}</p>}<div className="recruiter-form__actions"><button type="submit" className="button button--primary" disabled={busy}>{busy ? "Saving…" : "Save contact"}</button><button type="button" className="button" disabled={busy} onClick={() => setEditing(false)}>Cancel</button></div></form> : <div className="contact-info">
    <strong>{application.contact_name || "No recruiter saved"}</strong>
    {application.contact_role && <span className="muted">{application.contact_role}</span>}
    {application.contact_email && <a href={`mailto:${application.contact_email}`}><Icon name="Mail"/>{application.contact_email}</a>}
    {application.contact_phone && <a href={`tel:${application.contact_phone}`}><Icon name="Phone"/>{application.contact_phone}</a>}
  </div>}</section>;
}
