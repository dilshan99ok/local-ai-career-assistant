import { useEffect, useRef, useState } from "react";
import { loadHealth } from "./api";

export function VersionBanner({ enabled = !import.meta.env.DEV }: { enabled?: boolean }) {
  const [stale, setStale] = useState(false);
  const [ready, setReady] = useState(false);
  const current = useRef<string | null>(null);
  const saveInFlight = useRef(false);

  useEffect(() => {
    if (!enabled) return;
    let active = true;
    const check = async () => {
      if (saveInFlight.current) return;
      try {
        const health = await loadHealth();
        if (!active || !health.version) return;
        if (current.current && current.current !== health.version) setStale(true);
        current.current = health.version;
        setReady(true);
      } catch { /* The app is already usable; a health poll is best effort. */ }
    };
    const onSave = (event: Event) => { saveInFlight.current = (event as CustomEvent<boolean>).detail === true; };
    check();
    const timer = window.setInterval(check, 60_000);
    window.addEventListener("aija-save-state", onSave);
    const onFocus = () => { void check(); };
    window.addEventListener("focus", onFocus);
    return () => { active = false; window.clearInterval(timer); window.removeEventListener("aija-save-state", onSave); window.removeEventListener("focus", onFocus); };
  }, [enabled]);

  if (!ready || !stale) return null;
  return <aside className="version-banner" role="status">A newer version is available. <button className="button" onClick={() => window.location.reload()}>Reload</button></aside>;
}
