import {useEffect,useState} from "react";
import {jsonRequest} from "./api";
import "./finalReview.css";

type Version={id:number;created_at:string};
type Review={
  working:Review["check"];
  selected:number|null;suggested:number|null;versions:Version[];document:number|null;provenance:number|null;
  candidates:{profile_id:number;cv_id:number|null;label:string;name:string;available:boolean;missing:string[];
    keywords:{numerator:number;denominator:number}}[];
  check:{terms:{present:string[];related:string[];missing:string[];priority:Record<string,string>};
    required:{text:string;passage:string}[]}|null;
  letters:(Version & {body:string;warnings:string[]})[];research:string[];greeting:string;role:string;
  audience:{guidance:string;employer:string|null};
};
function Versions({items,id,change,label}:{items:Version[];id:number;change:(id:number)=>void;label:string}){
  return <select aria-label={label} value={id} onChange={e=>change(Number(e.target.value))}>
    {items.map((v,i)=><option key={v.id} value={v.id}>Version {items.length-i} · {new Date(v.created_at).toLocaleString("en-AU")}</option>)}
  </select>;
}

export function FinalReview({jobId}:{jobId:number}){
  const base="/jobs/"+jobId;
  const api="/api"+base;
  const [data,setData]=useState<Review>();
  const [version,setVersion]=useState<number>();
  const [working,setWorking]=useState(false);
  const [letterId,setLetterId]=useState<number>();
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState("");
  const [refresh,setRefresh]=useState(0);
  useEffect(()=>{
    const c=new AbortController();
    setBusy(true);
    setError("");
    jsonRequest<Review>(api+"/review"+(version?"?document="+version:""),{signal:c.signal})
      .then(r=>{if(!c.signal.aborted)setData(r);})
      .catch(()=>{if(!c.signal.aborted)setError("Could not check this version. Reload the review or choose another version.");})
      .finally(()=>{if(!c.signal.aborted)setBusy(false);});
    return ()=>c.abort();
  },[api,version,refresh]);
  async function choose(id:number){
    if(!window.confirm("Use this CV for this job? Saved versions and drafts stay available. Review your letter again after switching."))return;
    setBusy(true);setNotice("");
    try{
      await jsonRequest(api+"/review/source/"+id,{method:"POST",headers:{"X-Studio-Settings":"1"}});
      setData(undefined);setRefresh(n=>n+1);setNotice("Source CV updated for this job.");
    }catch{setError("Could not switch CVs. Refresh the list and try again.");setBusy(false);}
  }
  const letter=data?.letters.find(l=>l.id===letterId)??data?.letters[0];
  const source=data?.candidates.find(c=>c.profile_id===data.selected);
  const check=working&&data?.working?data.working:data?.check;
  const terms=check?.terms;
  return <main className="page-shell dashboard-page final-review" aria-busy={busy}>
    <section className="page-heading"><div><h1>Final review</h1><p className="muted">Check the documents you plan to send. Nothing is submitted here.</p></div>
      <button className="button" disabled={busy} onClick={()=>{setVersion(undefined);setRefresh(n=>n+1);}}>Refresh review</button></section>
    {error&&<p role="alert" className="inline-error">{error}</p>}
    {busy&&<p role="status">Checking documents…</p>}
    {notice&&<p role="status">{notice}</p>}
    {data&&!busy&&!error&&<>
      <section className="detail-card"><h2>Compare source CVs</h2>
        <p className="muted">Keyword matches in active CVs. Choosing one changes the source for tailoring and future letters.</p>
        {data.candidates.length===0&&<a href="/cv-library">Add a CV to the library</a>}
        <div className="review-pool">{data.candidates.map(c=><article key={c.profile_id} className={source===c?"chosen":""}>
          <strong>{c.label||c.name}</strong>
          <div>{c.profile_id===data.suggested&&<span className="status-chip">Recommended</span>} {source===c&&<span className="status-chip">Selected</span>}</div>
          <span>{c.keywords.denominator?c.keywords.numerator+" of "+c.keywords.denominator+" keywords":"No keywords identified"}</span>
          {c.missing.length>0&&<details><summary>Missing wording</summary>{c.missing.join(", ")}</details>}
          <div className="review-actions">{c.cv_id&&<a href={"/cv-library/"+c.cv_id}>Preview</a>}
          {source!==c&&<button className="button" disabled={!c.available} onClick={()=>choose(c.profile_id)}>{c.available?"Use this CV":"Needs review"}</button>}</div>
        </article>)}</div>
      </section>
      <div className="review-columns">
        <section className="detail-card"><h2>{data.document?"Saved tailored CV":"Source CV"}</h2>
          {data.document?<><Versions items={data.versions} id={data.document} label="CV version" change={setVersion}/>
            {(!data.provenance||data.provenance!==data.selected)&&<p className="review-alert">{data.provenance?"This export uses a different source CV.":"The source of this export could not be verified."}</p>}
            <a className="button button--primary" href={api+"/documents/"+data.document}>Download tailored CV</a></>:
            <><p>No tailored export yet. Download a working copy in Tailor CV to save it here.</p>
            {source?.cv_id&&<a className="button" href={"/api/cvs/"+source.cv_id+"/download"}>Download source CV</a>}</>}
          <a href={base+"/tailor"}>Open Tailor CV</a>
          {data.working&&<label><input type="checkbox" checked={working} onChange={e=>setWorking(e.target.checked)}/> Check accepted edits instead of the {data.document?"saved export":"source"}</label>}
          {terms&&<>
            <h3>Keyword check · {working&&data.working?"Working copy":data.document?"Saved export":"Source CV"}</h3>
            <p>{terms.present.length?terms.present.join(", "):"No exact matches."}</p>
            {terms.related.length>0&&<p>Related wording · {terms.related.join(", ")}</p>}
            {terms.missing.length>0&&<p className="review-alert">Check wording · {terms.missing.map(t=>t+" ("+terms.priority[t]+")").join(", ")}</p>}
            <h3>Required criteria</h3><p className="muted">Similar words can point to evidence. Check each passage yourself.</p>
            {!check?.required.length&&<a href={base}>Review the job requirements in Overview</a>}
            {check?.required.map((r,i)=><details key={i}><summary>{r.text}</summary>
              <p>{r.passage||"No close wording found. Check the source before adding a claim."}</p></details>)}
          </>}
        </section>
        <section className="detail-card"><h2>Cover letter</h2>
          <strong>{data.role}{data.audience.employer&&" · "+data.audience.employer}</strong>
          <span>{data.greeting}</span>
          {letter?<><Versions items={data.letters} id={letter.id} label="Letter version" change={setLetterId}/>
            {letter.warnings.map(w=><p className="review-alert" key={w}>{w}</p>)}
            <a className="button button--primary" href={api+"/letter/"+letter.id+"/docx"}>Download letter</a>
            <details open><summary>Read saved letter</summary><p style={{whiteSpace:"pre-wrap"}}>{letter.body}</p></details></>:
            <p>No saved letter yet. Save a version in Cover Letter Studio if you need one.</p>}
          <a href={base+"/letter"}>Open Cover Letter Studio</a>
          <h3>Check company references</h3><p>{data.audience.guidance}</p>
          {data.research.map((fact,i)=><blockquote key={i}>{fact}</blockquote>)}
          <a href={base+"/research"}>Review company sources</a>
        </section>
      </div>
    </>}
  </main>;
}
