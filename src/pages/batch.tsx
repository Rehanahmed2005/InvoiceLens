import { useEffect, useState, type FormEvent } from 'react'
import { BookOpen, CheckCircle2, CircleAlert, Files, Inbox, Upload, Search, FileText } from 'lucide-react'
import { amount, request, title, type Document } from '../api'
import { Dialog, Mark } from '../ui'
import './batch.css'

type Vendor = { id:string; name:string; aliases:string[] }
type Purchase = { id:string; vendor:string; date:string; kind:string; currency:string; tax:string
  lines:{sku:string;name:string;qty:string;price:string;aliases:string[]}[] }
type Units = {id:string; order:string; date:string; units:Record<string,string>}
type Ledger = {id:number;number:string;currency:string;total:string;state:string}
type Records = {vendors:Vendor[];orders:Purchase[];receipts:Units[];history:Units[]}
type Evidence = { id:string;tool:string;turn?:number;data:Partial<Vendor> & {
  orders?:Purchase[];accepted?:Units[];bills?:Units[];matches?:Ledger[];recent?:Ledger[]
  order?:string;partner?:number;problem?:string;printed_owned_elsewhere?:boolean;unavailable?:string
}}
type Step = { type:string;entry?:Evidence;message?:string;name?:string;turn?:number }
type Job = {id:string;run:string;file:string;status:string;summary:string;mode:string;doc?:Document
  events:Step[];previous:{summary:string;events:Step[];mode?:string;trace?:{model:string}}[];posting:string[];note?:string;created:string;reviewed?:string
  decision?:{order:string;balance:Record<string,{accepted:string;billed:string;ordered:string}>}
  trace?:{model:string;turns:number;elapsed_ms:number;citations:string[]}
  proof?:{entry:string;id:number;debit_inr:string;credit_inr:string;payment:string}
}
type State = {jobs:Job[];records:Records;gemini:boolean;sandbox:string}
type Modal = 'records'|'batch'|'approve'|'reject'|'original'|''
const stages:Record<string,string> = {queued:'Queued',reading:'Reading',investigating:'Investigating',
  waiting:'Awaiting evidence',hold:'Needs review',failed:'Check failed',ready:'Ready for review',
  authorised:'Approved',posting:'Posting',posted:'Posted',unconfirmed:'Check Odoo',rejected:'Rejected'}
const tools:Record<string,string> = {supplier:'Supplier register',orders:'Purchasing records',
  acceptances:'Delivery & service records',history:'Previous invoices',ledger:'Odoo vendor bills'}
const active = (j:Job)=>['queued','investigating','reading','posting','authorised'].includes(j.status)
const units = (u:Units)=>Object.entries(u.units).map(([sku,q])=>sku+' × '+q).join(' · ')
const tabs = [{name:'Batches',Icon:Inbox},{name:'Business records',Icon:Files},{name:'Accounting',Icon:BookOpen}]

function Order({o}:{o:Purchase}) {
  return <div><strong>{o.id}</strong> · {o.vendor} · {o.date} · {o.kind==='goods'?'Goods':'Service agreement'} · {o.tax}% tax
    {o.lines.map(i=><p key={i.sku}>{i.sku} · {i.name} {i.aliases.length ? '('+i.aliases.join(', ')+')' : ''}
      {' · '}{i.qty} × {amount(i.price,o.currency)}</p>)}</div>
}
function Allocation({row}:{row:Units}) {
  return <p><strong>{row.id}</strong> · {row.order} · {row.date} · {units(row)}</p>
}
function EvidenceRow({entry:e,cited}:{entry:Evidence;cited:boolean}) {
  const d=e.data
  const rows=d.bills||d.accepted
  const bills=[...(d.matches||[]),...(d.recent||[])]
  const label = d.orders ? d.orders.map(o=>o.id).join(', ') || 'No order' : rows ?
    rows.map(r=>r.id).join(', ') || (d.bills?'No prior billing':'No acceptance') :
    e.tool==='ledger' ? d.matches?.length ? 'Reference found' : d.problem ? 'Check history' :
    d.partner ? 'No duplicate' : 'Unavailable' : d.name||'No supplier'
  return <details className="evidence-row">
    <summary><strong>{e.id}</strong> {tools[e.tool]} <span>{label}</span>{cited && <small> Cited</small>}</summary>
    {d.orders?.map(o=><Order key={o.id} o={o}/>)}
    {d.printed_owned_elsewhere && <p>The printed reference belongs to another supplier.</p>}
    {d.order && <p>Checked {d.order}</p>}
    {rows?.map(r=><Allocation key={r.id} row={r}/>)}
    {d.partner && <p>Odoo partner #{d.partner} · {d.matches?.length || 0} matching bill references</p>}
    {bills.map(b=><p key={b.id}>{b.number} · {amount(b.total,b.currency)} · {b.state}</p>)}
    {d.name && <p>{d.id} · {d.name} · {d.aliases?.join(', ')}</p>}
    {d.problem && <p>{d.problem}</p>}{d.unavailable && <p>{d.unavailable}</p>}
    {(!rows?.length && !d.orders?.length && !d.name && !d.partner) && <p>No matching record returned.</p>}
  </details>
}

function Stage({job}:{job:Job}) {
  const good=['posted','ready'].includes(job.status)
  return <small className={'status '+(good?'posted':active(job)?'':'review')}>
    {good?<CheckCircle2/>:!active(job)&&<CircleAlert/>}{stages[job.status]}</small>
}

function Review({job:j,open,retry,busy}:{job:Job;open:(m:Modal)=>void;retry:(action:'local'|'retry')=>void;busy:boolean}) {
  const d=j.doc, last=j.events.at(-1), trace=j.trace
  const review=['hold','failed','waiting'].includes(j.status)
  const progress=last?.type==='request'?'Gemini request '+last.turn :
    last?.type==='call'?'Checking '+tools[last.name||''] : last?.message || 'Processing evidence'
  return <article className="detail">
    <div className="scroll">
      <div className="detail-head"><h1>{d?.number || j.file}</h1><Stage job={j}/></div>
      <dl className="fields">
        <section><dt>Supplier</dt><dd>{title(d?.supplier||'')||'Reading'}</dd></section>
        <section><dt>Printed order</dt><dd>{d?.po||'None'}</dd></section>
        <section><dt>Evidence points to</dt><dd>{j.decision?.order||'—'}</dd></section>
        <section><dt>Invoice total</dt><dd>{d?amount(d.total,d.currency):'—'}</dd></section>
      </dl>
      <div className={'conclusion '+j.status} role="status"><strong>{j.summary}</strong>
        {j.status==='ready' && <p>{d?.currency==='INR'?'Review the original before authorising this bill.':
          'Foreign currency matched. Posting is blocked until a verified exchange rate is available.'}</p>}
        {j.status==='waiting' && <p>Import the missing record to resume this investigation.</p>}
        {j.status==='failed' && d && j.mode!=='rules' && <p>Use the saved fields for a separate check without Gemini.
          <button type="button" className="link" disabled={busy} onClick={()=>retry('local')}>Run local checks</button></p>}
        {j.status==='investigating' && <p>{progress}</p>}
        {j.note && <p>Reviewer · {j.note}</p>}
        {j.proof && <p>{j.proof.entry} · #{j.proof.id} · Debit {amount(j.proof.debit_inr)} · Credit {amount(j.proof.credit_inr)} · Unpaid</p>}
      </div>
      <div className="section-heading"><h2>{j.mode==='rules'?'Local checks':'Gemini investigation'}</h2>
        <button type="button" className="link" onClick={()=>open('original')}><FileText/>View original</button></div>
      {trace && <small>{trace.model} · {trace.turns} requests · {(trace.elapsed_ms/1000).toFixed(1)} s</small>}
      {j.events.map((step,i)=>step.entry?<EvidenceRow key={i} entry={step.entry} cited={!!trace?.citations.includes(step.entry.id)}/>:
        step.message?<p key={i} className="error">{step.message}</p>:null)}
      {j.status==='queued' && <p>This batch continues if you close the tab. Keep both servers running.</p>}
      {d && <><h2>Line checks</h2><div className="batch-table"><table><thead>
        <tr>{['Item','Ordered','Accepted','Billed earlier','Now','Unit price','Amount'].map(t=><th key={t}>{t}</th>)}</tr>
      </thead><tbody>{d.lines.map((i,k)=>{
        const b=j.decision?.balance[i.sku]
        return <tr key={k}><td>{i.description}<br/><small>{i.sku}</small></td><td>{b?.ordered||'—'}</td>
          <td>{b?.accepted||'—'}</td><td>{b?.billed||'—'}</td><td>{i.qty}</td>
          <td>{amount(i.price,d.currency)}</td><td>{amount(i.amount,d.currency)}</td></tr>
      })}</tbody></table></div>
      <p className="batch-totals">{d.date} · Subtotal {amount(d.subtotal,d.currency)} · Tax {amount(d.tax,d.currency)}</p>
      {d.uncertain.map((u,i)=><p key={i}>{u}</p>)}</>}
      {j.posting.length>0 && <><h2>Odoo submission</h2>{j.posting.map((s,i)=><p key={i}>{s}</p>)}</>}
      {j.previous.map((r,k)=><details key={k} className="batch-previous"><summary>Earlier run · {r.trace?.model||'Local checks'} · {r.summary}</summary>
        {r.events.map((s,i)=>s.entry?<EvidenceRow key={i} entry={s.entry} cited={false}/>:null)}</details>)}
    </div>
    {(review||j.status==='ready'||j.status==='unconfirmed') && <footer className="decision">
      {j.status!=='unconfirmed' && <button className="btn reject" onClick={()=>open('reject')}>Reject invoice</button>}
      {j.status==='ready' ? <button className="btn primary" disabled={d?.currency!=='INR'||busy}
        onClick={()=>open('approve')}>Approve &amp; post</button> :
      <button className="btn" disabled={busy} onClick={()=>retry('retry')}>{j.status==='unconfirmed'?'Reconcile with Odoo':'Retry investigation'}</button>}
    </footer>}
  </article>
}

function Original({job}:{job:Job}) {
  const [page,setPage]=useState(1), [count,setCount]=useState(1)
  const url='/api/desk/'+job.id+'/preview?page='+page
  useEffect(()=>{void fetch(url).then(r=>setCount(Number(r.headers.get('X-Pages'))||1))},[url])
  return <>{count>1 && <div className="section-heading">
    <button className="btn" disabled={page===1} onClick={()=>setPage(page-1)}>Previous</button>{page} / {count}
    <button className="btn" disabled={page===count} onClick={()=>setPage(page+1)}>Next</button></div>}
    <img style={{width:'100%'}} src={url} alt="Original invoice"/></>
}

export default function BatchDesk(){
  const [state,setState]=useState<State>(), [tab,setTab]=useState(0), [selected,select]=useState('')
  const [modal,open]=useState<Modal>(''), [busy,setBusy]=useState(false), [error,setError]=useState('')
  const [query,search]=useState(''), [notice,notify]=useState(''), [mode,setMode]=useState('agent')
  const refresh=async()=>setState(await request<State>('desk'))
  const fail=(e:unknown)=>setError(e instanceof Error ? e.message : 'Unable to refresh. Retry.')
  useEffect(()=>{void refresh().catch(fail)},[])
  const working=state?.jobs.some(active)
  useEffect(()=>{
    if (!working) return
    const id=setInterval(()=>void refresh().catch(fail),900)
    return ()=>clearInterval(id)
  },[working])
  const all=state?.jobs||[]
  const jobs=all.filter(j=>[j.file,j.doc?.supplier,j.doc?.number,stages[j.status]].join(' ').toLowerCase().includes(query.toLowerCase()))
  const job=jobs.find(j=>j.id===selected)||jobs[0]
  const reader=state?.gemini ? mode : 'rules'
  function show(m:Modal){setError('');notify('');open(m)}
  async function send(path:string,body:FormData|string){
    if(busy)return
    setBusy(true);setError('');notify('')
    try{
      const result=await request<{accepted?:string[];duplicates?:string[];invalid?:string[]}>('desk/'+path,
        {method:'POST',body,headers:{'x-invoicelens-action':'desk',...(typeof body==='string'?{'Content-Type':'application/json'}:{})}})
      if(result.accepted){
        search('');select(result.accepted[0]||'');setTab(0)
        notify([result.accepted.length+' queued',result.duplicates?.length ? result.duplicates.length+' already uploaded' : '',
          result.invalid?.length ? 'Unreadable files · '+result.invalid.join(', '):''].filter(Boolean).join(' · '))
      } else if(path==='records') notify('Records imported. Affected invoices will be checked again.')
      open('')
    }catch(e){fail(e)}
    finally {await refresh().catch(fail);setBusy(false)}
  }
  function act(action:string,note=''){
    if(job)void send(job.id+'/action',JSON.stringify({action,note,run:job.run,confirmation:job.doc?.number||''}))
  }
  function demo(){const fd=new FormData();fd.set('mode',reader==='rules'?'rules':'agent');void send('demo',fd)}
  function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault()
    const fd=new FormData(e.currentTarget)
    if(modal==='records'||modal==='batch')void send(modal,fd)
    else act(modal,String(fd.get('note')))
  }
  const warning=error && <p role="alert" className="error">{error}</p>
  const r=state?.records
  const method=<label>Investigation mode<select name="mode" value={reader} onChange={e=>setMode(e.target.value)}>
    {state?.gemini && <><option value="agent">Gemini · local sample reader</option>
      <option value="vision">Gemini · other PDFs and images</option></>}
    <option value="rules">Local checks · no model</option></select></label>
  const disclosure=reader==='rules'?'Checks use local records and Odoo. No Gemini requests.':
    'Gemini receives '+(reader==='vision'?'the documents, ':'')+'invoice fields and retrieved evidence. Use synthetic records only.'
  return <>
    <header className="top">
      <a className="brand" href="./"><img src="/mark.svg" width="32" height="32" alt=""/>InvoiceLens</a>
      <nav aria-label="Main">{tabs.map(({name,Icon},i)=><button key={i} aria-current={tab===i?'page':undefined}
        onClick={()=>{setTab(i);notify('');setError('')}}><Icon/>{name}</button>)}</nav>
      <section className="tools"><button className="btn primary" onClick={()=>show('batch')} disabled={!state}><Upload/>New batch</button></section>
    </header>
    {!modal && warning}
    {notice && <output>{notice}<button onClick={()=>notify('')}>Dismiss</button></output>}
    <section className="work batch">
    {!r ? <section className="empty"><button className="btn" onClick={()=>void refresh().catch(fail)}>Refresh records</button></section> :
    tab===1?<section className="records batch-records">
      <div className="section-heading"><h1>Business records</h1><button className="btn primary" onClick={()=>show('records')}>Import records</button></div>
      <p>Trusted purchasing exports · Odoo Community · {state?.sandbox}</p>
      <h2>Suppliers · {r.vendors.length}</h2>{r.vendors.map(v=><p key={v.id}>{v.id} · {v.name} {v.aliases.join(', ')}</p>)}
      <h2>Purchase orders &amp; contracts · {r.orders.length}</h2>{r.orders.map(o=><Order key={o.id} o={o}/>)}
      <h2>Accepted deliveries &amp; services · {r.receipts.length}</h2>{r.receipts.map(v=><Allocation key={v.id} row={v}/>)}
      <h2>Previous bills &amp; reservations · {r.history.length}</h2>{r.history.map((v,i)=><Allocation key={i} row={v}/>)}
    </section>:tab===2?<section className="records batch-records">
      <h1>Accounting</h1><p>Odoo Community · {state?.sandbox} · Confirmations at the time of posting</p>
      {!all.some(j=>j.proof||j.posting.length||j.status==='authorised') && <p>Approved bills will appear here.</p>}
      {all.filter(j=>j.posting.length||j.proof||j.status==='authorised').map(j=><button className="record" key={j.id}
        onClick={()=>{search('');select(j.id);setTab(0)}}><strong>{j.doc?.number}</strong> {j.proof?.entry}
        <span>{j.doc && amount(j.doc.total,j.doc.currency)}</span><Stage job={j}/></button>)}
    </section>: !all.length?<section className="batch-empty">
      <h1>Investigate a batch</h1>
      <p>Match invoices to purchase orders, accepted deliveries and past bills. Only you can approve a posting to Odoo.</p>
      <div className="batch-start"><button className="btn" onClick={()=>show('records')}>Import records</button>
        <button className="btn primary" onClick={()=>show('batch')}>Add invoices</button></div>
      <hr/><h2>Try four sample invoices</h2><p>Includes a missing reference, split billing and two delivery exceptions.</p>
      {method}<small>{disclosure}</small>
      <button className="btn" onClick={demo} disabled={busy}>{busy?'Preparing…':reader==='rules'?'Run local example':'Investigate with Gemini'}</button>
    </section>:<div className="batch-layout">
      <aside className="queue"><header><h2>Batch inbox <span className="count">{all.length}</span></h2>
        <label className="search"><Search/><input aria-label="Find invoice" placeholder="Supplier, number or status" value={query} onChange={e=>search(e.target.value)}/></label>
        <p>{all.filter(active).length} in progress · {all.filter(j=>j.status==='ready').length} ready for review</p></header>
        <div className="batch-list">{jobs.map(j=><button className="entry" key={j.id} aria-current={j.id===job?.id}
          onClick={()=>select(j.id)}><Mark name={j.doc?.supplier||j.file}/><strong>{j.doc?title(j.doc.supplier):j.file}</strong>
          <b>{j.doc && amount(j.doc.total,j.doc.currency)}</b><small>{j.doc?.number||j.file}</small><Stage job={j}/></button>)}</div>
        <button className="btn" onClick={()=>show('records')}>Import records</button>
      </aside>
      {job?<Review key={job.id} job={job} open={show} retry={act} busy={busy}/>:<p className="empty">No invoices match.</p>}
    </div>}
    </section>
    {modal && <Dialog wide={modal==='original'} close={()=>{if(!busy)show('')}}
      name={{batch:'Add invoices',records:'Import records',approve:'Approve & post to Odoo?',reject:'Reject invoice?',original:job?.file||'Original'}[modal]}>
      {modal==='original' && job?<Original job={job}/>:<form onSubmit={submit}>
        {modal==='batch'?<>
          <label>PDF, JPEG or PNG · up to 25 files<input required name="files" type="file" multiple accept=".pdf,.jpg,.jpeg,.png"/></label>
          <small>8 MB per invoice · 32 MB per batch</small>{method}<p>{disclosure}</p>
        </>:modal==='records'?<>
          <p>Add a trusted JSON export of suppliers, orders, service agreements, receipts or prior bills. New suppliers are also created in the test company.</p>
          <a className="link" href="/api/desk/example" download>Download example records</a>
          <label>Record export<input required type="file" name="file" accept=".json"/></label>
          <small>Use new IDs. Affected investigations will run again in their original mode, including Gemini.</small>
        </>:<>
          <p>{job?.doc?.number} · {job?.doc && amount(job.doc.total,job.doc.currency)} · {job?.decision?.order}</p>
          <p>{modal==='approve'?'Authorise one vendor bill in the isolated Odoo company. No payment will be made.':'The document stays on file and will not post.'}</p>
          <label>Review note<textarea name="note" required minLength={3} maxLength={500} rows={3}/></label>
        </>}{warning}
        <button className="btn primary" disabled={busy}>{busy?'Saving…':({records:'Import records',batch:'Start batch',approve:'Authorise bill',reject:'Reject invoice',original:''})[modal]}</button>
      </form>}
    </Dialog>}
  </>
}
