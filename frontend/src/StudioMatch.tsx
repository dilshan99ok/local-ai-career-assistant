import type { TailoringDraft } from "./types";

const choices = { work: "At work", lab: "In a lab", skip: "Skip" };
type Props = {
  data: NonNullable<TailoringDraft["optimisation"]>;
  busy: boolean;
  answer: (term: string, context: string) => void;
};

export function StudioMatch({data: {before, after, answers}, busy, answer}: Props) {
  return <aside className="studio-match" aria-label="Job alignment">
    <div className="studio-score" aria-live="polite">
      <p>Keyword alignment</p>
      <strong>{after.score === null ? (after.total ? `${after.matched} of ${after.total}` : "—") : after.score + "%"}</strong>
      <span>{before.score === null ? (before.total ? "Too few terms for a reliable percentage" : "No recognised job terms") : `Original ${before.score}%`}</span>
      {after.score !== null && <progress aria-label="Keyword alignment" max="100" value={after.score}/>}
    </div>
    <details><summary>How it works</summary>
      One point per recognised concept and one for matching the employer’s wording.
      Repetition adds nothing. This measures wording, not experience or hiring chances.
    </details>
    {[["Exact wording", after.present], ["Equivalent", after.related], ["Missing", after.missing]].map(([label, terms]) =>
      <section key={String(label)}><h3>{label} · {terms.length}</h3>
        <div className="chips">{(terms as string[]).map(term => <span key={term} className={label === "Missing" ? "chip chip--missing" : "chip chip--matched"}>{term}</span>)}</div>
      </section>)}
    {before.missing.length > 0 && <section><h3>Where have you used these?</h3>
      <p>Answers are remembered locally for this base CV. Review proposed skills before accepting. Only related Skills lines get suggestions. Add other confirmed skills manually.</p>
      {before.missing.map(term => <fieldset key={term} disabled={busy}><legend>{term}</legend>
        {Object.entries(choices).map(([id,label]) => <button key={id} aria-pressed={answers[term] === id}
          onClick={() => answer(term,id)}>{label}</button>)}
        {answers[term] && <button onClick={() => answer(term,"forget")}>Forget</button>}
      </fieldset>)}
    </section>}
  </aside>;
}
