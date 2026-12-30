import { useEffect, useState } from "react";
import { formatApiError, jsonRequest } from "./api";
import { navigate, useUnsavedChanges } from "./Dashboard";
import "./research.css";

type Version = {id:number;body:string;context:string;created_at:string};
type Studio = {
  context:string;versions:Version[];greeting:string;hold:number|null;blocked:string;model:string;omitted:boolean;
  audience:{employer:string|null;recipient:string|null;guidance:string};
  inputs:{role:string;audience:string;priorities:string[];topics:string[];research:string[];
    examples:{section:string;text:string}[];notes:Record<string,string>};
};

export function LetterStudio({jobId}:{jobId:number}) {
  const path="/api/jobs/"+jobId+"/letter";
  const [studio,setStudio]=useState<Studio>();
  const [text,setText]=useState("");
  const [version,setVersion]=useState<Version>();
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const dirty=text!==(version?.body??"");
  const outdated=!!version && version.context!==studio?.context;
  useUnsavedChanges(dirty || !!busy);
  useEffect(()=>{
    let active=true;
    jsonRequest<Studio>(path).then(data=>{
      if(!active)return;
      setStudio(data);
      const current=data.versions.find(v=>v.context===data.context);
      setVersion(current);setText(current?.body??"");
    }).catch(e=>{if(active)setError(formatApiError(e));});
    return ()=>{active=false;};
  },[path]);

  function switchVersion(v?:Version){
    if(dirty && !window.confirm("Discard unsaved edits?"))return;
    setVersion(v);setText(v?.body??"");setNotice("");setError("");
  }
  async function run(action:"save"|"generate"){
    if(!studio || busy)return;
    if(action==="generate" && dirty && !window.confirm("Replace unsaved edits if a new draft is returned?"))return;
    setError("");setNotice("");setBusy(action);
    const options={method:"POST",headers:{"X-Studio-Settings":"1"}};
    const context=studio.context;
    try{
      if(action==="generate"){
        const draft=await jsonRequest<{body:string;has_name:boolean}>(path+"/generate",{...options,body:JSON.stringify({context})});
        setVersion(undefined);setText(draft.body);
        setNotice(draft.has_name?"Draft ready. Check the details and your name before saving.":"Draft ready. Check the details and add your name before saving.");
      }else{
        const saved=await jsonRequest<Version>(path,{...options,body:JSON.stringify({context,latest:studio.versions[0]?.id??null,body:text})});
        setVersion(saved);setText(saved.body);setStudio({...studio,versions:[saved,...studio.versions]});
        setNotice("Version saved with this job.");
      }
    }catch(e){setError(formatApiError(e));}
    finally{setBusy("");}
  }
  if(!studio)return <main className="page-shell">{error?<p role="alert">{error}</p>:<p role="status">Loading letter…</p>}</main>;
  const {inputs,audience,versions}=studio;
  return <main className="page-shell dashboard-page company-research">
    <div className="page-heading"><div><h2>Cover Letter Studio</h2>
      <p className="muted">Introduce yourself, share one example and explain how it would help the team.</p></div></div>
    <fieldset className="research-grid" disabled={!!busy}>
      <section className="detail-card research-form letter-editor">
        <div className="research-actions">
          <h3>{dirty?"Unsaved draft":version?"Saved letter":"Your letter"}</h3>
          <span className="status-chip">{text.trim()?text.trim().split(/\s+/).length:0} words</span>
          {versions.length>0 && <select className="form-control" aria-label="Letter versions" value={version?.id??""}
            onChange={e=>switchVersion(versions.find(v=>v.id===Number(e.target.value)))}>
            <option value="">New draft</option>
            {versions.map((v,i)=><option key={v.id} value={v.id}>Version {versions.length-i} · {new Date(v.created_at).toLocaleString("en-AU")}{v.context!==studio.context?" · Previous inputs":""}</option>)}
          </select>}
        </div>
        {outdated && <p className="research-stale">This version uses previous inputs. Check the employer and every claim before reusing it.</p>}
        <textarea className="form-control" aria-label="Cover letter" maxLength={8000} value={text} spellCheck
          onChange={e=>{setText(e.target.value);setNotice("");}}
          placeholder={studio.greeting+"\n\nStart writing here or generate a draft from your brief."}/>
        {error && <div role="alert" className="inline-error">{error}</div>}
        {notice && <small role="status">{notice}</small>}
        <div className="research-actions">
          <button className="button button--primary" disabled={!dirty||!text.trim()} onClick={()=>run("save")}>{busy==="save"?"Saving…":"Save version"}</button>
          {version && !dirty && <a className="button" href={path+"/"+version.id+"/docx"} download>Download DOCX</a>}
          {dirty && <button className="button" onClick={()=>switchVersion(version)}>Discard edits</button>}
        </div>
      </section>
      <aside className="detail-card letter-brief research-form">
        <div><p className="eyebrow">Letter brief</p><h3>{audience.employer || (audience.recipient?"Via "+audience.recipient:"Hiring team")}</h3>
          <p>{audience.guidance}</p></div>
        {inputs.topics.length>0 && <div className="research-actions">{inputs.topics.map(t=><span className="status-chip" key={t}>{t}</span>)}</div>}
        <details><summary>Review what goes to OpenAI</summary>
          <p>{inputs.role} · {inputs.audience==="direct"?"Direct employer":inputs.audience==="agency"?"Recruiter with client":"Undisclosed client"}</p>
          {inputs.priorities.map(s=><p key={s}>{s}</p>)}
          {inputs.examples.map(e=><blockquote key={e.text}><strong>{e.section}</strong><br/>{e.text}</blockquote>)}
          {Object.values(inputs.notes).map((n,i)=><p key={i}>{n}</p>)}
          {inputs.research.map((s,i)=><p key={i}>{s}</p>)}
        </details>
        {studio.omitted && <small>Some notes were excluded by the privacy filter.</small>}
        <button className="button" onClick={()=>navigate("/jobs/"+jobId+"/research")}>Edit notes and research</button>
        {studio.blocked?<small>{studio.blocked} You can still write and save manually.</small>:<>
          <button className="button button--primary" onClick={()=>run("generate")}>{busy==="generate"?"Writing…":"Generate draft with AI"}</button>
          <small>Sends the filtered brief to OpenAI using {studio.model}. Estimated budget hold USD ${(Math.ceil(studio.hold!*100)/100).toFixed(2)}.</small>
        </>}
      </aside>
    </fieldset>
  </main>;
}
