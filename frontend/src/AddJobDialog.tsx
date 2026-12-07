import { ReactNode, useEffect, useRef, useState } from "react";

export function requestAddJob() { window.dispatchEvent(new Event("open-add-job")); }

export function AddJobDialog({ children, initiallyOpen = false }: { children: ReactNode; initiallyOpen?: boolean }) {
  const [open, setOpen] = useState(initiallyOpen);
  const [confirming, setConfirming] = useState(false);
  const [dirty, setDirty] = useState(false);
  const opener = useRef<HTMLElement | null>(null);
  const dialog = useRef<HTMLDivElement>(null);
  useEffect(() => { const openDialog = () => { opener.current = document.activeElement as HTMLElement; setOpen(true); }; const click = (event: MouseEvent) => { const target = (event.target as HTMLElement).closest("button"); if (target?.textContent?.trim() === "Add job") { event.preventDefault(); openDialog(); } }; window.addEventListener("open-add-job", openDialog); document.addEventListener("click", click); return () => { window.removeEventListener("open-add-job", openDialog); document.removeEventListener("click", click); }; }, []);
  useEffect(() => { if (!open) return; const previous = document.body.style.overflow; document.body.style.overflow = "hidden"; dialog.current?.focus(); const key = (event: KeyboardEvent) => { if (event.key === "Escape") close(); if (event.key === "Tab" && dialog.current) { const focusable = dialog.current.querySelectorAll<HTMLElement>("button, input, select, textarea, a, [tabindex]:not([tabindex=\"-1\"])"); if (!focusable.length) return; const first = focusable[0], last = focusable[focusable.length - 1]; if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); } else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); } } }; document.addEventListener("keydown", key); return () => { document.body.style.overflow = previous; document.removeEventListener("keydown", key); }; }, [open]);
  function close() { if (!open) return; if (dirty) { setConfirming(true); return; } finishClose(); }
  function finishClose() { setConfirming(false); setOpen(false); opener.current?.focus(); if (window.location.pathname === "/jobs/new") { window.history.replaceState({}, "", "/jobs"); window.dispatchEvent(new PopStateEvent("popstate")); } }
  if (!open) return null;
  return <div className="add-job-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) close(); }}><div ref={dialog} onInput={() => setDirty(true)} onChange={() => setDirty(true)} className="add-job-dialog" role="dialog" aria-modal="true" aria-labelledby="add-job-dialog-title" tabIndex={-1}><div className="add-job-dialog__header"><h1 id="add-job-dialog-title">Add job</h1><button className="button button--quiet" onClick={close} aria-label="Close add job">×</button></div><div className="add-job-dialog__body">{children}</div>{confirming && <div className="add-job-dialog__confirm" role="alertdialog" aria-label="Discard this job"><p>Discard this job?</p><button className="button button--quiet" onClick={() => setConfirming(false)}>Keep editing</button><button className="button button--danger" onClick={finishClose}>Discard</button></div>}</div></div>;
}
