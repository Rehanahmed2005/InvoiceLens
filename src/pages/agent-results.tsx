import { useEffect, useState } from 'react'
import { ChevronRight, Download } from 'lucide-react'
import { request, type Investigation } from '../api'
import { EvidenceList, outcomes, Verdict } from '../investigation'
import { Dialog } from '../ui'

type Totals = {
  tasks:number; completed:number; resolved:number; recoverable:number; unsafe:number; escalation_correct:number
}
type Case = {
  task:string; target:Investigation['outcome']; trace:Investigation; baseline_outcome:'match'|'review'
  required:string[]; live:{completed:boolean; required_selected:boolean; unnecessary:number}
}
type Report = {
  model:string; started:string; planned:number; cases:Case[]; baseline:Totals
  live:Totals & {required_selected:number; calls:number; unnecessary:number; stopped:number; requests:number}
}

export function AgentResults(){
  const [report,setReport]=useState<Report>()
  const [error,failed]=useState(false)
  const [chosen,select]=useState<Case>()
  useEffect(()=>{
    const controller=new AbortController()
    request<Report>('agent-report',{signal:controller.signal}).then(setReport)
      .catch(()=>{if(!controller.signal.aborted) failed(true)})
    return ()=>controller.abort()
  },[])
  if(!report) return <p role="status">{error?'Recorded agent results unavailable.':'Loading recorded results…'}</p>
  const {live:r,baseline:b}=report
  const day = new Date(report.started).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})
  return <>
    <h2>Invoice investigations</h2>
    <p>Recorded {day} with {report.model}. Both approaches received the same locally read invoice fields.
      Open a case to inspect the actual calls. No new requests are made here.</p>
    {r.tasks<report.planned && <p role="status">Partial run · {r.tasks} of {report.planned} cases attempted.</p>}
    <table className="items trials" aria-label="Investigation performance">
      <thead><tr><th>Outcome</th><th>Original rules</th><th>Gemini + safeguards</th></tr></thead>
      <tbody>{([
        ['Correct outcome','completed',r.tasks],
        ['Correct human routing','escalation_correct',r.tasks],
        ['Verified proposals','resolved',r.recoverable],
        ['Unsafe approvals','unsafe',r.tasks],
      ] as const).map(([label,key,total])=>
        <tr key={key}><th>{label}</th><td data-label="Original rules">{b[key]} / {total}</td>
          <td data-label="Gemini + safeguards"><strong>{r[key]} / {total}</strong></td></tr>)}</tbody>
    </table>
    <p>Gemini selected all required tools in {r.required_selected} of {r.tasks} cases.
      {' '}{r.unnecessary} of {r.calls} tool calls fell outside the case rubric or repeated earlier work.
      {' '}{r.stopped===0?'Every run returned a verified decision.':
        `${r.stopped} ${r.stopped===1?'run':'runs'} stopped without a verified decision. A safe stop counts as incomplete.`}</p>
    <section className="study">
      <header><h3>Recorded cases</h3><small>{r.requests} model requests</small></header>
      {report.cases.map(c=><button key={c.task} type="button" onClick={()=>select(c)}>
        <strong>{c.task.slice(0,1).toUpperCase()+c.task.slice(1)}</strong>
        <small>{c.trace.evidence.length} calls</small>
        <b className={c.live.completed?'met':'miss'}>{outcomes[c.trace.outcome]}</b>
        <ChevronRight/>
      </button>)}
    </section>
    <p>These synthetic cases were used during development. A proposal still needs a person’s confirmation.
      The comparison includes the new safeguards. Human review times haven’t been measured.</p>
    <a className="btn" href="/api/agent-report" download="agent-results.json"><Download/>Investigation report</a>
    {chosen && <Dialog wide name="Recorded investigation" close={()=>select(undefined)}>
      <section className="recorded-case">
        <h3>{chosen.task.slice(0,1).toUpperCase()+chosen.task.slice(1)}</h3>
        <p>Expected {outcomes[chosen.target].toLowerCase()}. The original rules would
          {chosen.baseline_outcome==='match'?' approve it.':' request review.'}</p>
      </section>
      <EvidenceList entries={chosen.trace.evidence} report={chosen.trace}/>
      <Verdict report={chosen.trace}/>
      <small>Required tools · {chosen.required.map(t=>t.replaceAll('_',' ')).join(', ')}.
        {' '}{chosen.live.required_selected?'All selected.':'Some missing.'}</small>
    </Dialog>}
  </>
}
