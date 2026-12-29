import { useEffect, useState } from "react";
import { AiUsage, estimate, type Usage } from "./AiUsage";
import { Icon } from "./DashboardArt";
import "./ai-settings.css";

type Config = { usage?:Usage; routes?:Record<string,string>; has_key:boolean; enabled:boolean; model:string; models:Record<string,string>; source:string };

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
  const [routes,setRoutes] = useState<Record<string,string>>({analysis:"",field:""});
  const [limit,setLimit] = useState("");
  const [probe,setProbe] = useState("profile");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [confirm, setConfirm] = useState(false);
  function reset() { setNotice(""); setError(""); setConfirm(false); }

  async function run(action:string) {
    reset(); setBusy(action);
    try {
      const data = await request(["load","refresh"].includes(action) ? "" : "/" + action,
        ["load","refresh"].includes(action) ? undefined : action === "remove" ? {} :
        action === "budget" ? {cents:Math.round(Number(limit)*100)} :
        action === "save" ? {model,key:key.trim(),routes} :
        {model:probe==="profile"?model:routes[probe],key:key.trim()});
      if (data.usage) {
        setConfig(old=>old && {...old,usage:data.usage});
        if(action!=="test") setLimit((data.usage.cents/100).toFixed(2));
      }
      if (action === "budget" || action === "refresh") {
        setNotice(action==="budget"?"Monthly limit updated.":"Usage refreshed.");
      } else if (action === "test") {
        setNotice(key.trim() || model !== config?.model || Object.keys(routes).some(task => routes[task] !== (config?.routes?.[task] ?? ""))
          ? "Connection successful. Click Save settings to keep these changes."
          : "Connection successful. The selected model responded.");
      } else {
        setConfig(data); setRoutes(data.routes ?? {analysis:"",field:""}); setProbe("profile"); setModel(data.model); setKey("");
        if (action !== "load") setNotice(action === "save" ? "Settings saved." : "Saved settings removed.");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to reach the local app.");
    } finally { setBusy(""); }
  }
  useEffect(() => { void run("load"); }, []);
  const ready = !!(config?.has_key || key.trim()) && !!config?.models[model];
  return <main className="page-shell dashboard-page ai-settings">
    <div className="page-heading"><div><h1>AI settings</h1><p className="muted">Choose models and control spending across this app.</p></div></div>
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
        <label>CV optimisation<select className="form-control" value={model} onChange={e=>{reset();setModel(e.target.value);}}>
          {!config.models[model] && <option value={model}>Choose a supported model</option>}
          {Object.entries(config.models).map(([id,name])=><option value={id} key={id}>{name}</option>)}
        </select></label>
        {config.usage && <>
          <small>Example cost per optimisation · {estimate(config.usage,model,1000,100)} for 1,000 input and 100 output tokens.</small>
          {(["analysis","field"] as const).map(task=><div key={task}>
            <label>{task==="analysis"?"Job requirements":"Field detection"}
              <select className="form-control" value={routes[task]} onChange={e=>{reset();setProbe("profile");setRoutes({...routes,[task]:e.target.value});}}>
                <option value="">Local only</option>
                {Object.entries(config.models).map(([id,name])=><option key={id} value={id}>{name}</option>)}
              </select>
            </label>
            <small>{task==="analysis"?"Sends the job description for analysis.":"Sends the title and a filtered excerpt when rules are uncertain."}
              {routes[task] && (task==="analysis"?" Example (2,000 in / 1,000 out) · ":" Example (600 in / 100 out) · ")+estimate(config.usage,routes[task],task==="analysis"?2000:600,task==="analysis"?1000:100)}</small>
          </div>)}
          <label>Company research
            <select className="form-control" value={routes.research ?? ""} onChange={e=>{reset();setProbe("profile");setRoutes({...routes,research:e.target.value});}}>
              <option value="">Manual sources only</option>
              {Object.entries(config.models).map(([id,name])=><option key={id} value={id}>{name}</option>)}
            </select>
          </label>
          <small>Website lookup uses the employer name. Research also uses the confirmed domain. Web search and token charges apply when you click Find website, Research company or Refresh research.</small>
          <label>Test connection for<select className="form-control" value={probe} onChange={e=>{reset();setProbe(e.target.value);}}>
            <option value="profile">CV optimisation</option>
            {routes.analysis && <option value="analysis">Job requirements</option>}
            {routes.field && <option value="field">Field detection</option>}
            {routes.research && <option value="research">Company research (model only)</option>}
          </select></label>
        </>}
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
    {config?.usage && <AiUsage data={config.usage} limit={limit} setLimit={setLimit} busy={!!busy} run={run}/>}
    <aside><h2>What leaves this device?</h2>
      <p>When you choose <strong>Optimise CV with AI</strong>, the studio sends filtered profile, skills, experience and job excerpts and confirmed skills to OpenAI. Filtering may miss identifying details.</p>
      <p>Review every suggestion before applying it. You can keep using local suggestions without a key.</p>
      <p>Keyword matching, CV ranking, confirmed skills and DOCX export run locally at no API cost.</p>
    </aside>
  </main>;
}
