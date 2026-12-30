type Row = {task:string; model:string; job:number|null; input:number; output:number; calls:number; held:number; cost:number};
export type Usage = {month:string; cents:number; rates:Record<string,number[]>; rows:Row[]};
const names: Record<string,string> = {profile:"CV optimisation",analysis:"Job requirements",field:"Field detection",test:"Connection tests",research:"Company research",letter:"Cover letters"};
export const money = (value:number) => value > 0 && value < 0.01 ? "<$0.01" : "$" + value.toFixed(2);
export function estimate(data:Usage|undefined, model:string, input:number, output:number) {
  const rates = data?.rates[model];
  return rates ? money((input*rates[0]+output*rates[1])/1000000) : "Local";
}

export function AiUsage({data,limit,setLimit,busy,run}:{
  data:Usage; limit:string; setLimit:(n:string)=>void; busy:boolean; run:(action:string)=>void
}) {
  const total = data.rows.reduce((sum,r)=>sum+r.cost,0);
  const cap = data.cents/100;
  const held = data.rows.reduce((sum,r)=>sum+r.held,0);
  const jobs = new Map<number,number>();
  for(const r of data.rows) if(r.task==="profile" && r.job) jobs.set(r.job,(jobs.get(r.job)??0)+r.cost);
  return <section className="detail-card usage-card">
    <div className="detail-card__heading"><h2>Monthly usage</h2><span>{data.month} · USD</span></div>
    <strong>{money(total)} of {money(cap)}</strong>
    <progress aria-label="Monthly budget used" max={cap||1} value={cap?Math.min(total,cap):1}/>
    <p>{total>=cap ? "Paid requests paused" : money(cap-total)+" available"}</p>
    {held>0 && <p role="status">{held} pending or unconfirmed. Reserved costs count toward the limit.</p>}
    <form onSubmit={e=>{e.preventDefault();run("budget");}}>
      <label>Monthly limit (USD)<input className="form-control" type="number" step="0.01" required min="0" max="1000"
        value={limit} onChange={e=>setLimit(e.target.value)}/></label>
      <div className="ai-actions">
        <button className="button" disabled={busy}>Update limit</button>
        <button type="button" className="button" disabled={busy} onClick={()=>run("refresh")}>Refresh usage</button>
      </div>
    </form>
    <p className="muted">$0 pauses calls. Resets on the first of each month.</p>
    {Object.entries(names).map(([id,name])=>{
      const rows=data.rows.filter(r=>r.task===id);
      if(!rows.length) return null;
      return <details key={id}><summary>{name} · {money(rows.reduce((s,r)=>s+r.cost,0))}</summary>
        {rows.map((r,i)=><p key={i}>{r.model} · {r.calls} requests<br/>{r.input.toLocaleString()} in / {r.output.toLocaleString()} out · {money(r.cost)}{r.job ? " · Job #"+r.job : ""}</p>)}
      </details>;
    })}
    {!data.rows.length && <p>No tracked requests this month.</p>}
    {!!jobs.size && <details><summary>Tailoring cost per job</summary>{[...jobs].map(([id,cost])=>
      <p key={id}><a href={"/jobs/"+id}>Job #{id}</a> · {money(cost)}</p>)}</details>}
    <details><summary>How usage is estimated</summary>
      <p>Each call reserves its estimated maximum. Totals use reported tokens and standard rates for this app only. Check OpenAI billing for actual charges.</p>
    </details>
  </section>;
}
