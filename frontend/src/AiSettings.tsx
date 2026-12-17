import { useEffect, useState } from "react";
import { Icon } from "./DashboardArt";
import "./ai-settings.css";

type Config = { has_key:boolean; enabled:boolean; model:string; models:Record<string,string>; source:string };

async function request(action = "", body?:object) {
  const response = await fetch("/api/ai-settings" + action, {
    method: body ? "POST" : "GET", signal: AbortSignal.timeout(30000),
    headers: {"X-Studio-Settings":"1", "Content-Type":"application/json"},
    body: body ? JSON.stringify(body) : undefined
  });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Settings unavailable.");
  return data;
}

export function AiSettings() {
  const [config, setConfig] = useState<Config>();
  const [model, setModel] = useState("");
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [confirm, setConfirm] = useState(false);
  function reset() { setNotice(""); setError(""); setConfirm(false); }

  async function run(action:string) {
    reset(); setBusy(action);
    try {
      const data = await request(action === "load" ? "" : "/" + action,
        action === "load" ? undefined : action === "remove" ? {} : {model, key:key.trim()});
      if (action === "test") {
        setNotice("Connection successful. The selected model responded.");
      } else {
        setConfig(data); setModel(data.model); setKey("");
        if (action !== "load") setNotice(action === "save" ? "Settings saved." : "Saved settings removed.");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to reach the local app.");
    } finally { setBusy(""); }
  }
  useEffect(() => { void run("load"); }, []);
  const ready = !!(config?.has_key || key.trim()) && !!config?.models[model];
  return <main className="page-shell dashboard-page ai-settings">
    <div className="page-heading"><div><h1>AI settings</h1><p className="muted">Manage OpenAI for Tailoring Studio.</p></div></div>
    <section className="detail-card">
      <div className="detail-card__heading"><h2><Icon name="AI settings"/> OpenAI</h2>
        {config && <span className="status-chip">{config.enabled ? "Configured" : "Local only"}</span>}
      </div>
      {config ? <fieldset disabled={!!busy}>
        <label>API key
          <input className="form-control" type="password" autoComplete="new-password" spellCheck={false}
            placeholder={config.has_key ? "Leave blank to keep current key" : "Enter your OpenAI API key"}
            value={key} onChange={e=>{reset(); setKey(e.target.value);}}/>
        </label>
        <small>{config.source === "Environment" ? "Using an environment key. Saving creates a protected copy." :
          config.has_key ? "Key saved for this Windows account." : "Windows encrypts your key for this account when you save."}</small>
        <label>Model<select className="form-control" value={model} onChange={e=>{reset();setModel(e.target.value);}}>
          {!config.models[model] && <option value={model}>Choose a supported model</option>}
          {Object.entries(config.models).map(([id,name])=><option value={id} key={id}>{name}</option>)}
        </select></label>
        <small>Testing sends a short sample to OpenAI and may incur a small API charge. It saves nothing.</small>
        <div className="ai-actions">
          <button className="button button--primary" disabled={!ready} onClick={()=>run("save")}>{busy==="save"?"Saving…":"Save settings"}</button>
          <button className="button" disabled={!ready} onClick={()=>run("test")}>{busy==="test"?"Testing…":"Test connection"}</button>
        </div>
      </fieldset> : busy && <p role="status">Loading settings…</p>}
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert" className="inline-error">{error}</p>}
      {!config && error && <button className="button" onClick={()=>run("load")}>Retry</button>}
      {(config?.source === "Windows" || error.startsWith("Cannot unlock")) &&
        (confirm ? <div className="ai-actions"><p>Remove the saved key and model? Environment settings will still apply.</p>
          <button className="button button--danger" onClick={()=>run("remove")}>Confirm removal</button>
          <button className="button" onClick={()=>setConfirm(false)}>Cancel</button></div> :
          <button disabled={!!busy} className="plain-link" onClick={()=>setConfirm(true)}>Remove saved settings</button>)}
    </section>
    <aside><h2>What leaves this device?</h2>
      <p>When you choose <strong>Refine profile with AI</strong>, the studio sends role and skill tags and their priority to OpenAI. Your CV text stays local.</p>
      <p>Review every suggestion before applying it. You can keep using local suggestions without a key.</p>
      <p>Job analysis and field detection use separate settings.</p>
    </aside>
  </main>;
}
