import { useEffect, useRef, useState } from 'react'
import { HStack } from '@astryxdesign/core/HStack'
import { ArrowRight, BookOpen, Check, ChevronDown, CircleAlert, FileSearch, Files, ListChecks, ScanLine, Search } from 'lucide-react'
import { amount, formatDate, title, type Evidence, type Investigation, type Invoice, type Tool } from './api'
import { Dialog, Mark } from './ui'

const actions = {
  search_orders: ['Search purchase orders', Files],
  compare_order: ['Compare line items', ListChecks],
  lookup_item: ['Check catalogue', BookOpen],
  check_ledger: ['Search accounting', Search],
  inspect_source: ['Re-read original', ScanLine],
} as const
export const outcomes = {match:'Verified match',link:'Order identified',alias:'Product name verified',
  review:'Human review',duplicate:'Possible duplicate',stopped:'Investigation stopped'}

function Facts({entry:e}:{entry:Evidence}) {
  const f=e.facts
  const format=(field:string,value:string)=>field==='price' ? amount(value) : value
  return <section className="facts">
    <code>{e.name}({Object.values(e.args).join(', ')})</code>
    {f.orders?.map(o=><p key={o.po}><strong>{o.po}</strong> · {formatDate(o.date)} · {amount(o.total)}
      {' '}· {o.shared_skus} of {o.items} SKUs shared</p>)}
    {f.truncated && <p>Showing the first eight candidates. Human review required.</p>}
    {f.order_total && <dl>
      <section><dt>Order</dt><dd>{amount(f.order_total)}</dd></section>
      <section><dt>Invoice</dt><dd>{amount(f.invoice_total || '')}</dd></section>
      <section><dt>Tax rate</dt><dd>{f.tax_rate}%</dd></section>
    </dl>}
    {f.findings?.length ? <p>Checks flagged {f.findings.join(', ')}</p> : null}
    {f.differences?.map((d,i)=>typeof d==='string' ? <p key={i}>{d} changed on re-read</p> :
      <p key={i}><strong>{d.sku}</strong> · {d.field}{d.order && d.invoice &&
        <> · {format(d.field,d.order)} <ArrowRight/> {format(d.field,d.invoice)}</>}</p>)}
    {f.printed && <p>Printed name · {f.printed}</p>}
    {f.catalogue?.map(c=><p key={c.name}>Catalogue · {c.name} · Also listed as {c.aliases.join(', ')}</p>)}
    {f.total && <dl>
      <section><dt>Order</dt><dd>{f.po || 'No reference'}</dd></section>
      <section><dt>Subtotal</dt><dd>{amount(f.subtotal || '')}</dd></section>
      <section><dt>Tax</dt><dd>{amount(f.tax || '')}</dd></section>
      <section><dt>Total</dt><dd>{amount(f.total)}</dd></section>
    </dl>}
    {f.warnings?.map((w,i)=><p key={i}>{w}</p>)}
    {f.matches?.map(m=><p key={m.receipt}><strong>{m.receipt}</strong> · {m.number} · {amount(m.total)} · Shared {m.by.join(', ')}</p>)}
    {f.matches?.length===0 && <p>No receipt for the same supplier with a matching number, order or date and amount.</p>}
    {f.orders?.length===0 && <p>No supplier record in the purchase order register.</p>}
  </section>
}

export function EvidenceList({entries, report}:{entries:Evidence[]; report?:Investigation}) {
  return <ol className="trace" aria-label="Tool activity">
    {entries.map(e=>{
      const [label,Icon]=actions[e.name]
      const cited=report?.citations.includes(e.id)
      return <li key={e.id}>
        <i aria-hidden="true"><Icon/></i>
        <details>
          <summary>
            <strong>{label} <small>{Object.values(e.args).join(' ')}</small></strong>
            <small className={cited?'cited':''}>{cited && <Check/>}{e.id}{cited && ' cited'}</small>
            <ChevronDown/><p>{e.summary}</p>
          </summary>
          <Facts entry={e}/>
        </details>
      </li>
    })}
  </ol>
}

export function Verdict({report:r}:{report:Investigation}) {
  return <section className="verdict" data-outcome={r.outcome}>
    <h3>{outcomes[r.outcome]}</h3><p>{r.summary}</p>
    <HStack gap={3} wrap="wrap">
      <small>{r.model}</small><small>{r.turns} {r.turns===1?'request':'requests'}</small>
      <small>{(r.elapsed_ms/1000).toFixed(1)} s</small>
    </HStack>
    {r.warnings.map((warning,i)=><p key={i} className="trace-warning">{warning.replace('Retrying once','Retried once')}</p>)}
  </section>
}

type Event = {type:'request'; turn:number} | {type:'call'; name:Tool} | {type:'evidence'; entry:Evidence} |
  {type:'done'; report:Investigation} | {type:'retry'|'conflict'; message:string} |
  {type:'receipt'; receipt:string} | {type:'pending'}

async function readEvents(id:string, signal:AbortSignal, consume:(event:Event)=>void) {
  const res=await fetch('/api/invoices/'+id+'/investigate',{
    method:'POST', headers:{'X-InvoiceLens-Action':'investigate'},signal})
  if(!res.ok) throw new Error((await res.json().catch(()=>({}))).detail || 'Could not start the investigation.')
  if(!res.body) throw new Error('This browser does not support live updates.')
  const reader=res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer='',finished=false
  try {
    while(true){
      const {done,value}=await reader.read()
      if(done) break
      buffer+=value
      const lines=buffer.split('\n')
      buffer=lines.pop() || ''
      for(const line of lines){
        if(!line.trim()) continue
        const event:Event=JSON.parse(line)
        consume(event)
        if(event.type==='done') finished=true
      }
    }
    if(!finished) throw new Error('Connection ended before a decision. Refresh to check the invoice.')
  } finally {await reader.cancel().catch(()=>{})}
}

export function InvestigationDialog({invoice,enabled,close,reload}:{
  invoice:Invoice; enabled:boolean; close:()=>void; reload:()=>Promise<unknown>
}) {
  const [report,setReport]=useState(invoice.investigation || undefined)
  const [entries,setEntries]=useState(report?.evidence || [])
  const [current,setCurrent]=useState('')
  const [warning,setWarning]=useState('')
  const [receipt,setReceipt]=useState('')
  const [turn,setTurn]=useState(0)
  const abort=useRef<AbortController | undefined>(undefined)
  const busy=!!current
  const doc=invoice.document
  const canRun=enabled && invoice.status==='review'
  useEffect(()=>()=>abort.current?.abort(),[])
  async function run(){
    if(abort.current || !canRun) return
    const controller=new AbortController()
    abort.current=controller
    setCurrent('Connecting to InvoiceLens…')
    setEntries([]);setReport(undefined);setWarning('');setTurn(0);setReceipt('')
    try {
      await readEvents(invoice.id,controller.signal,event=>{
        switch(event.type){
          case 'request': setTurn(event.turn);setCurrent('Waiting for Gemini…');break
          case 'call': setCurrent(actions[event.name][0]+'…');break
          case 'evidence': setEntries(old=>[...old,event.entry]);break
          case 'done': setReport(event.report);setWarning('');break
          case 'conflict': throw new Error(event.message)
          case 'retry': setWarning(event.message);break
          case 'pending': setReceipt('Receipt pending. Retry from the invoice.');break
          case 'receipt': setReceipt('Posted to test accounting · '+event.receipt);break
        }
      })
    } catch(err) {
      setWarning(controller.signal.aborted ? 'Connection stopped. Check the current invoice status.' :
        err instanceof Error ? err.message : 'Connection lost.')
    } finally {
      await reload().catch(()=>setWarning('Refresh the inbox to check the latest status.'))
      abort.current=undefined
      setCurrent('')
    }
  }
  return <Dialog name="Invoice investigation" wide close={close}>
    <header className="case-id">
      <Mark name={doc.supplier}/>
      <section><strong>{title(doc.supplier)}</strong><small>{doc.number} · {doc.po || 'Order number missing'}</small></section>
      <b>{amount(doc.total,doc.currency)}</b>
    </header>
    {!entries.length && !report && !busy && <section className="case-intro">
      <h3><FileSearch/> What needs checking</h3>
      <ul>{invoice.findings.map((f,i)=><li key={i}>{f.message}</li>)}</ul>
    </section>}
    {entries.length>0 && <EvidenceList entries={entries} report={report}/>}
    <section role="status" aria-live="polite" className="run-status">
      {busy && <p>{current} {turn>0 && <small>Request {turn} of 6</small>}</p>}
      {warning && <p className="trace-warning"><CircleAlert/> {warning}</p>}
      {report && <Verdict report={report}/>}
      {receipt && <p>{receipt}</p>}
    </section>
    {!busy && canRun && <p className="disclosure">Gemini chooses which records to check. Google receives invoice fields
      and relevant order, catalogue and receipt data. Use synthetic records only. Up to six requests.
      A verified clean match posts to test accounting.</p>}
    {!enabled && invoice.status==='review' && <p className="disclosure">Set GEMINI_API_KEY and GEMINI_FREE_TIER_CONFIRMED=1 in .env, then restart.
      Explore recorded Gemini calls in Evaluation without a key.</p>}
    <HStack gap={2} hAlign="end" wrap="wrap">
      {busy ? <button className="btn" type="button" onClick={()=>abort.current?.abort()}>Stop investigation</button> : <>
        <button className="btn" type="button" onClick={close}>Back to invoice</button>
        {canRun && <button className="btn primary" type="button" onClick={run}>
          <FileSearch/>{report?'Run again':'Run with Gemini'}</button>}
      </>}
    </HStack>
  </Dialog>
}
