import { useEffect, useRef, useState, type FormEvent } from "react";
import { createCv, formatApiError } from "./api";
import { CategorySelect } from "./CategorySelect";
import { Icon } from "./DashboardArt";
import "./cvUpload.css";

type Props = { category: string; onClose: () => void; onSaved: () => void };

export function CvUploadDialog({ category, onClose, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [label, setLabel] = useState("");
  const [selected, setSelected] = useState(category);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    const modal = dialog.current!;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    modal.showModal();
    return () => { modal.close(); document.body.style.overflow = previous; };
  }, []);

  function choose(files: FileList) {
    if (busy || !files.length) return;
    const next = files[0];
    setFile(null);
    if (files.length !== 1) return setError("Choose one CV at a time.");
    if (!/\.docx$/i.test(next.name)) return setError("Choose a Word document (.docx).");
    if (!next.size) return setError("This document is empty. Choose another file.");
    if (next.size > 5 * 1024 * 1024) return setError("Choose a DOCX file no larger than 5 MB.");
    setError("");
    setFile(next);
  }

  const ready = file && label.trim() && selected && !busy;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || !file || event.currentTarget.querySelector(".category-inline")) return;
    setBusy(true);
    setError("");
    try {
      await createCv(file, label.trim(), selected, false);
      onSaved();
    } catch (reason) {
      setError(formatApiError(reason));
      setBusy(false);
    }
  }

  return <dialog className="cv-upload" ref={dialog} aria-labelledby="upload-heading"
    onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}>
    <form onSubmit={submit}>
      <header>
        <h2 id="upload-heading">Add CV</h2>
        <button type="button" className="button" disabled={busy} onClick={onClose} aria-label="Close Add CV">×</button>
      </header>
      <fieldset disabled={busy}>
        <label className="upload-target" data-dragging={dragging}
          onDragOver={event => { event.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={event => { event.preventDefault(); setDragging(false); choose(event.dataTransfer.files); }}>
          <input aria-label="CV file" type="file" accept=".docx"
            onChange={event => { if (event.target.files) choose(event.target.files); event.target.value = ""; }} />
          <Icon name={file ? "Document" : "Upload"} />
          {file ? <>
            <strong>{file.name}</strong>
            <span>{Math.ceil(file.size / 1024)} KB · <b>Choose another file</b></span>
          </> : <>
            <strong>Drop your CV here or <b>browse files</b></strong>
            <span>Word document (.docx) · Up to 5 MB</span>
          </>}
        </label>
        <div>
          <label>Label<input className="form-control" value={label} required maxLength={80}
            placeholder="e.g. Cloud engineering CV" aria-describedby="label-help"
            onChange={event => { setLabel(event.target.value); setError(""); }} /></label>
          <small id="label-help">The name you’ll see in your CV Library.</small>
        </div>
        <CategorySelect label="Category" required value={selected} onChange={value => { setSelected(value); setError(""); }} placeholder="Choose a category" />
        {error && <div className="inline-error" role="alert">{error}</div>}
      </fieldset>
      <footer>
        <button type="button" className="button" disabled={busy} onClick={onClose}>Cancel</button>
        <button className="button button--primary" disabled={!ready}><Icon name="Plus"/>{busy ? "Adding…" : "Add CV"}</button>
      </footer>
    </form>
  </dialog>;
}
