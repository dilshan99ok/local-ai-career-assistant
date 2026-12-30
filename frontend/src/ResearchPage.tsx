import { useContext, useEffect, useRef, useState } from "react";
import { formatApiError, jsonRequest, loadResearch } from "./api";
import type { Advertiser, ResearchWorkspace } from "./types";
import { CompanyMark, Icon } from "./DashboardArt";
import { AdvertiserContext, navigate, useUnsavedChanges } from "./Dashboard";
import "./research.css";

type Company = { id:number|null; kind:string; name:string; site:string; stale:boolean; refreshed:string|null };
type Fact = { id:number; category:string; summary:string; passage:string; origin:string; selected:number;
  published:string|null; retrieved:string; url:string };
export type Brief = {
  insights?:{priorities:string[];examples:{section:string;term:string;text:string}[];prompt:string};
  audience?:{guidance:string;employer:string|null;recipient:string|null};
  notes:{interest:string; contribution:string};
  topics:{term:string;priority:string;references:string[]}[];
  sources:{id:number;summary:string;previous:boolean;topics:string[]}[];
};
type Website = {site:string; reason:string};
type Workspace = { listed:string; company:Company|null; facts:Fact[]; reserve:number|null; brief:Brief;
  advertiser?:Advertiser;
  suggestion:Website|null; lookup_hold:number|null };
type Action = (route:string, body:object, message:string)=>Promise<boolean>;

const date = (stamp:string) => new Date(stamp).toLocaleDateString("en-AU",{day:"numeric",month:"short",year:"numeric"});
function Source({url}:{url:string}) {
  try {
    const parsed = new URL(url);
    if (parsed.protocol==="https:" && !parsed.username && !parsed.password)
      return <a href={parsed.href} target="_blank" rel="noreferrer">{parsed.hostname} <Icon name="External"/></a>;
  } catch { /* Unusable legacy links remain plain text. */ }
  return <span>Link unavailable</span>;
}

function EmployerForm({base,state,legacy,run,cancel}:{base:string;state:Workspace;legacy?:ResearchWorkspace;run:Action;cancel:()=>void}) {
  const company=state.company;
  const ad=state.advertiser;
  const [kind,setKind]=useState(ad?.kind || company?.kind || "direct");
  const [name,setName]=useState(kind==="agency"?ad?.client || (company?.kind==="agency"?company.name:""):company?.name || state.listed);
  const [choice,setChoice]=useState<Website>();
  const [finding,setFinding]=useState(false);
  const [error,setError]=useState("");
  const initial = company?.site && company.kind===kind ? {site:company.site,reason:""} : kind!=="direct"?{site:"",reason:""}:state.suggestion ??
    {site:!company && legacy?.official_url || "",reason:!company && legacy?.official_url?"Previously saved for this job":""};
  const {site,reason}=choice ?? initial;
  useUnsavedChanges(!!choice || finding);
  async function findSite(){
    setFinding(true);setError("");
    try {
      setChoice(await jsonRequest<Website>(base+"/lookup",{
        method:"POST",headers:{"X-Studio-Settings":"1"},body:JSON.stringify({kind,name})
      }));
    } catch(e){setError(formatApiError(e));}
    finally{setFinding(false);}
  }
  return <form className="detail-card research-form" onSubmit={e=>{
    e.preventDefault();
    if(!finding) void run("/identify",{kind,name:kind==="unknown"?"":name,site:kind==="unknown"?"":site},"Employer saved.");
  }}>
    <h3>Who is hiring?</h3>
    {ad && <small>{ad.reason}</small>}
    <label>Listing type<select className="form-control" disabled={finding} value={kind} onChange={e=>{
      const value=e.target.value; setKind(value); setError("");
      setChoice(value===company?.kind || (value==="direct" && !company)?undefined:{site:"",reason:""});
      setName(value===company?.kind?company.name || "":value==="direct"?state.listed:ad?.client || "");
    }}>
      <option value="direct">Direct employer</option><option value="agency">Agency with a known client</option>
      <option value="unknown">Client undisclosed</option>
    </select></label>
    {kind!=="unknown" ? <>
      <label>{kind==="agency"?"Client name":"Employer name"}<input className="form-control" maxLength={120} required disabled={finding} value={name} onChange={e=>{
        setName(e.target.value);setChoice({site:"",reason:""});setError("");
      }}/></label>
      <div className="website-picker">
        <label>Official website<input type="url" className="form-control" value={site} placeholder="Optional" disabled={finding}
          onChange={e=>{setChoice({site:e.target.value,reason:""});setError("");}}/></label>
        {state.lookup_hold!=null && <button type="button" className="button" disabled={finding||!name.trim()} aria-describedby="lookup-cost"
          onClick={findSite}>{finding?"Finding website…":"Find website"}</button>}
      </div>
      {error && <div role="alert" className="inline-error">{error}</div>}
      {reason && <div role="status" className="research-actions"><Source url={site}/><small>{reason} · {reason.endsWith("email")?"Check whether this belongs to the employer or a recruiter.":"Check the domain before confirming."}</small></div>}
      {state.lookup_hold!=null ? <small id="lookup-cost">Find website sends only the employer name to OpenAI. Estimated hold USD ${(Math.ceil(state.lookup_hold*100)/100).toFixed(2)}.</small> :
        !site && <small>You can save notes without a website or <a href="/ai-settings">enable company research</a> to search by name.</small>}
    </> : <p>Skip company research until the employer is disclosed. You can still prepare your application.</p>}
    {company && <small className="research-stale">Switching employers clears this job’s notes and selections.</small>}
    {company?.id && !company.site && site && state.facts.length>0 && <small>Confirming a website shares this employer’s manual findings across linked jobs.</small>}
    <div className="research-actions"><button disabled={finding} className="button button--primary">{kind==="unknown"?"Skip research":site?"Confirm employer":"Continue without website"}</button>
      {company && <button type="button" className="button" onClick={cancel}>Cancel</button>}</div>
  </form>;
}

function ManualForm({run,close,base,company}:{run:Action;close:()=>void;base:string;company:Company}) {
  const [url,setUrl]=useState(company.site||"");
  const [options,setOptions]=useState<string[]>([]);
  const [passage,setPassage]=useState("");
  const [summary,setSummary]=useState("");
  const [loading,setLoading]=useState(false);
  const [error,setError]=useState("");
  function choose(line:string){
    setPassage(line);
    const first=line.split(/(?<=[.!?])\s/)[0];
    setSummary(first.length>320?first.slice(0,317)+"…":first);
  }
  async function read(){
    setLoading(true);setError("");
    try{
      const result=await jsonRequest<{passages:string[]}>(base+"/passages",{
        method:"POST",headers:{"X-Studio-Settings":"1"},body:JSON.stringify({url,employer:company.id})
      });
      setOptions(result.passages);
      if(!passage && !summary)choose(result.passages[0]);
    }catch(e){setError(formatApiError(e));}
    finally{setLoading(false);}
  }
  return <form className="detail-card research-form" onSubmit={async e=>{
    e.preventDefault();
    const values=Object.fromEntries(new FormData(e.currentTarget));
    if(await run("/facts",{...values,published:values.published||null},"Source saved.")) close();
  }}>
    <h3>Add a source</h3>
    <label>Category<select name="category" className="form-control">{["Overview","Services","Values","Developments"].map(c=><option key={c}>{c}</option>)}</select></label>
    <div className="website-picker">
      <label>Source URL<input type="url" name="url" className="form-control" placeholder="https://…" required
        value={url} readOnly={loading} onChange={e=>{
          setUrl(e.target.value);setError("");
          if(options.includes(passage)){
            setPassage("");
            const first=passage.split(/(?<=[.!?])\s/)[0];
            if(summary===(first.length>320?first.slice(0,317)+"…":first))setSummary("");
          }
          setOptions([]);
        }}/></label>
      <button type="button" className="button" disabled={!url.trim()||loading} onClick={read}>{loading?"Reading…":"Read page"}</button>
    </div>
    <small>Read a public HTTPS page to fill in a passage and finding. No AI charge.</small>
    {!company.site && /^https:\/\/[a-z0-9.-]+\/?$/i.test(url) &&
      <div className="research-actions">
        <button type="button" disabled={loading} className="button" onClick={()=>{
          if(window.confirm("Set this as the official website for "+company.name+"? This closes the source form without saving it. Existing manual findings may be shared with linked jobs."))
            void run("/identify",{kind:company.kind,name:company.name,site:url},"Website saved. You can now research the company.");
        }}>Use as official website</button>
        <small>Save the homepage for company research without adding a finding.</small>
      </div>}
    {error && <div className="inline-error" role="alert">{error}</div>}
    {options.length>0 && <label>Page passages<select className="form-control" value={passage} onChange={e=>choose(e.target.value)}>
      {!options.includes(passage) && <option value="" disabled>Choose a passage</option>}
      {options.map((line,i)=><option key={line} value={line}>{i+1}. {line.slice(0,100)}</option>)}
    </select></label>}
    <label>Publication date (optional)<input type="date" className="form-control" name="published"/></label>
    <label>Exact source passage<textarea className="form-control" rows={3} name="passage" readOnly={loading} value={passage} onChange={e=>setPassage(e.target.value)} minLength={10} maxLength={1200} required/></label>
    <label>Finding<textarea className="form-control" rows={2} name="summary" readOnly={loading} value={summary} onChange={e=>setSummary(e.target.value)} minLength={5} maxLength={320} required/></label>
    <small>Manual sources are shared with this employer’s other jobs. Check the passage before including it.</small>
    <div className="research-actions"><button disabled={loading} className="button button--primary">Save source</button>
      <button type="button" className="button" onClick={close}>Cancel</button></div>
  </form>;
}

function Finding({fact,run}:{fact:Fact;run:Action}) {
  const [editing,setEditing]=useState(false);
  const [text,setText]=useState(fact.summary);
  const path="/facts/"+fact.id;
  useUnsavedChanges(editing && text!==fact.summary);
  return <article className="research-fact">
    <div className="research-actions"><span className="status-chip">{fact.category}</span>
      <small>{fact.origin==="Web"?"Passage matched":fact.origin}</small>
      {fact.published && <small>Published {date(fact.published)}</small>}</div>
    {editing ? <form className="research-form" onSubmit={async e=>{
      e.preventDefault();
      if(await run(path,{summary:text},"Finding updated. Review before including again.")) setEditing(false);
    }}>
      <label>Edit finding<textarea className="form-control" value={text} minLength={5} maxLength={320} required onChange={e=>setText(e.target.value)}/></label>
      <small>Updates all linked jobs and clears this finding’s letter selections.</small>
      <div className="research-actions"><button className="button button--primary">Save changes</button>
        <button type="button" className="button" onClick={()=>setEditing(false)}>Cancel</button></div>
    </form> : <p>{fact.summary}</p>}
    <div className="research-actions"><Source url={fact.url}/><small>Saved {date(fact.retrieved)}</small></div>
    <details><summary>Why this fact?</summary><blockquote>{fact.passage}</blockquote>
      <div className="research-actions">
        <button className="button" onClick={()=>{setEditing(true);setText(fact.summary);}}>Edit finding</button>
        <button className="button button--danger" onClick={()=>{
          if(window.confirm("Remove this finding from all jobs linked to the employer?")) void run(path,{remove:true},"Finding removed.");
        }}>Remove</button>
      </div>
    </details>
    <label className="research-choice"><input type="checkbox" checked={!!fact.selected} disabled={editing}
      onChange={e=>void run(path,{selected:e.target.checked},e.target.checked?"Included for this job.":"Excluded from this job.")}/>
      Include in cover letter</label>
  </article>;
}

function PersonalNotes({brief,run}:{brief:Brief;run:Action}) {
  const [interest,setInterest]=useState(brief.notes.interest);
  const [contribution,setContribution]=useState(brief.notes.contribution);
  const dirty=interest!==brief.notes.interest || contribution!==brief.notes.contribution;
  useUnsavedChanges(dirty);
  return <form className="research-form personal-notes" onSubmit={async e=>{
    e.preventDefault();
    if(await run("/notes",{interest,contribution},"Your notes are saved with this job.")){
      setInterest(interest.trim());setContribution(contribution.trim());
    }
  }}>
    <label>What drew you to this role?
      <textarea className="form-control" maxLength={600} value={interest} onChange={e=>setInterest(e.target.value)}
        placeholder="What caught your attention about the team or its work?"/>
    </label>
    <label>How could you help the team?
      <textarea className="form-control" maxLength={600} value={contribution} onChange={e=>setContribution(e.target.value)}
        placeholder="Give one real example and say why it would matter here."/>
    </label>
    <small>Write as you’d speak to a hiring manager. A couple of sentences is plenty.</small>
    <button className="button" disabled={!dirty}>Save my notes</button>
  </form>;
}

function RoleInsights({brief}:{brief:Brief}) {
  const insights=brief.insights;
  if(!insights)return null;
  return <section className="detail-card role-insights">
    <h3>Role insights</h3>
    <p className="eyebrow">Priorities from the job ad</p>
    {insights.priorities.length ? <ul>{insights.priorities.map(line=><li key={line}>{line}</li>)}</ul> :
      <p>Check the saved description for responsibilities. There’s too little detail to highlight tasks here.</p>}
    <div className="research-actions">{brief.topics.map(t=><span className="status-chip" key={t.term}>{t.term} · {t.priority}</span>)}</div>
    <p className="eyebrow">Relevant lines from your CV</p>
    {insights.examples.length ? insights.examples.map(e=><div className="role-example" key={e.text}>
      <strong>{e.term} · {e.section}</strong><p>{e.text}</p></div>) :
      <p>No matching passage available. Add a real example in your notes.</p>}
    <blockquote><strong>For your letter</strong><br/>{insights.prompt}</blockquote>
  </section>;
}

export function ResearchPage({jobId}:{jobId:number}) {
  const {edit,update}=useContext(AdvertiserContext);
  const stack=useRef<HTMLDivElement>(null);
  const base="/api/jobs/"+jobId+"/company";
  const [data,setData]=useState<Workspace>();
  const [legacy,setLegacy]=useState<ResearchWorkspace>();
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [editing,setEditing]=useState(false);
  const [adding,setAdding]=useState(false);
  const [all,setAll]=useState(false);
  useUnsavedChanges(adding || editing);
  useEffect(()=>{if(data?.advertiser)update(data.advertiser);},[data,update]);
  useEffect(()=>{if(edit)setEditing(true);},[edit]);
  useEffect(()=>{if(edit && editing && data)stack.current?.querySelector("select")?.focus();},[edit,editing,!!data]);
  useEffect(()=>{
    let active=true;
    jsonRequest<Workspace>(base).then(s=>{if(active)setData(s);}).catch(e=>{if(active)setError(formatApiError(e));});
    loadResearch(jobId).then(r=>{if(active)setLegacy(r);}).catch(()=>{});
    return ()=>{active=false;};
  },[base,jobId]);
  const run:Action=async(route,body,message)=>{
    if(busy) return false;
    setBusy(route);setError("");setNotice("");
    try {
      const next=await jsonRequest<Workspace>(base+route,{
        method:route.startsWith("/facts/")?"PATCH":"POST",
        headers:{"X-Studio-Settings":"1"},
        body:JSON.stringify(route==="/identify"?body:{...body,employer:data?.company?.id})
      });
      setData(next);setNotice(message);
      if(route==="/identify"){setEditing(false);setAdding(false);setAll(false);}
      return true;
    } catch(e){setError(formatApiError(e));return false;}
    finally{setBusy("");}
  };
  if(!data) return <main className="page-shell">{error?<div role="alert">{error} <button className="button" onClick={()=>window.location.reload()}>Retry</button></div>:<p role="status">Loading research…</p>}</main>;
  const {company,facts,reserve,brief}=data;
  const selected=brief.sources;
  const refresh=!!company?.refreshed;
  return <main className="page-shell dashboard-page company-research">
    <div className="page-heading"><div><h2>Company research</h2><p className="muted">Find a specific reason to apply and connect it to what you can offer.</p></div></div>
    {error?<div className="inline-error" role="alert">{error}</div>:notice && <p role="status">{notice}</p>}
    <fieldset disabled={!!busy} className="research-grid">
      <div className="research-stack" ref={stack}>
        {data.advertiser?.review && <div role="status" className="detail-card research-stale">
          <strong>Check the advertiser</strong>
          <p>{data.advertiser.reason} Saved findings and notes are excluded from the letter until you confirm the employer.</p>
          {!editing && <button className="button" onClick={()=>setEditing(true)}>Review advertiser</button>}
        </div>}
        {(!company || editing) ? <EmployerForm base={base} state={data} legacy={legacy} run={run} cancel={()=>setEditing(false)}/> :
          <section className="detail-card employer-panel">
            <div className="research-actions">
              <CompanyMark company={company.name || data.listed}/>
              <div><h3>{company.name || "Client undisclosed"}</h3>{company.site && <Source url={company.site}/>}</div>
              <button className="button" disabled={adding} onClick={()=>setEditing(true)}>{company.id && !company.site?"Add website or change employer":"Change employer"}</button>
            </div>
            {company.id && !data.advertiser?.review && <>
              {refresh && <p className={company.stale?"research-stale":"muted"}>{company.stale?"Over 30 days old · ":""}Last search {date(company.refreshed!)}</p>}
              <div className="research-actions">
                {reserve!=null ? <button className="button button--primary" onClick={()=>void run("/search",{refresh},"Research updated.")}>
                  {busy==="/search"?"Checking sources…":refresh?"Refresh research":"Research company"}</button> :
                  !company.site ? <small>Confirm a website for web research. Notes and manual sources are available now.</small> :
                  <a href="/ai-settings">Enable web research in AI settings</a>}
                <button className="button" onClick={()=>setAdding(true)} disabled={adding}>Add source</button>
              </div>
              {reserve!=null && <small>Estimated hold USD ${(Math.ceil(reserve*100)/100).toFixed(2)} · Sends only the public name and domain to OpenAI. Check summaries against linked passages.</small>}
            </>}
          </section>}
        {company?.kind==="unknown" && !editing && <RoleInsights brief={brief}/>}
        {adding && !editing && company && <ManualForm run={run} base={base} company={company} close={()=>setAdding(false)}/>}
        {company?.id && <section className="detail-card"><h3>Findings · {facts.length}</h3>
          {!facts.length && <p className="muted">No findings yet. {reserve!=null?"Add a source or run a search.":"Add a source to get started."}</p>}
          {data.advertiser?.review ? facts.map(f=><p key={f.id}>{f.summary}</p>) :
            facts.slice(0,all?facts.length:3).map(f=><Finding key={f.id} fact={f} run={run}/>)}
          {!data.advertiser?.review && facts.length>3 && <button className="button" onClick={()=>setAll(!all)}>{all?"Show fewer":"Show all findings"}</button>}
        </section>}
        {legacy && (legacy.official_url || legacy.findings?.length>0) && <details className="detail-card">
          <summary>Previously saved research</summary>
          {legacy.official_url && <Source url={legacy.official_url}/>}
          {legacy.findings?.map(f=><article key={f.id}><p>{f.approved_use||f.proposed_use}</p><blockquote>{f.source_passage}</blockquote>{f.source_url && <Source url={f.source_url}/>}</article>)}
        </details>}
      </div>
      <aside className="detail-card letter-brief"><p className="eyebrow">For this application</p>
        <h3>{company?.kind==="unknown"?"Cover letter notes":"Cover letter notes · "+selected.length}</h3>
        {brief.audience && <div className="research-topics">
          <strong>{data.advertiser?.kind==="direct"?brief.audience.employer || data.listed:
            "Via "+data.listed+(brief.audience.employer?" · Client · "+brief.audience.employer:"")}</strong>
          <p>{brief.audience.guidance}</p>
        </div>}
        {selected.length ? <ul>{selected.map(f=><li key={f.id}>{f.summary}
          {f.topics.length>0 && <small>Also in the job ad · {f.topics.join(", ")}</small>}
          {f.previous && <small className="research-stale">Missing from the latest search. Recheck the source.</small>}</li>)}</ul> :
          data.advertiser?.kind!=="unknown" && !data.advertiser?.review && <p>Choose one or two findings that genuinely interest you. Research is optional.</p>}
        {company?.kind!=="unknown" && brief.topics.length>0 && <details className="research-topics">
          <summary>Topics from the job ad</summary>
          <ul>{brief.topics.map(t=><li key={t.term}><strong>{t.term}</strong> · {t.priority}
            <small>{t.references.join(" · ") || "No CV reference found"}</small></li>)}</ul>
          <small>Check the original example in your recommended CV before using it. A mention alone doesn’t establish experience.</small>
        </details>}
        {company && !data.advertiser?.review && <PersonalNotes key={company.id ?? "unknown"} brief={brief} run={run}/>}
        <button className="button" onClick={()=>navigate("/jobs/"+jobId+"/letter")}>Open Cover Letter Studio</button>
      </aside>
    </fieldset>
  </main>;
}
