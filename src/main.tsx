import '@astryxdesign/core/reset.css'
import '@astryxdesign/core/astryx.css'
import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { HStack } from '@astryxdesign/core/HStack'
import { BookOpen, ChartNoAxesColumn, Files, FlaskConical, Inbox, Upload, X } from 'lucide-react'
import { amount, keyOf, proposal, request, type Modal, type Workspace } from './api'
import { InvestigationDialog } from './investigation'
import { Dialog } from './ui'
import InvoiceInbox from './pages/table-inbox'
import BatchDesk from './pages/batch'
import { Evaluation, Ledger, Orders, OrderDetails, Original, UploadForm } from './pages/records'

const destinations = [
  {id:'',name:'Invoices',Icon:Inbox}, {id:'orders',name:'Purchase orders',Icon:Files},
  {id:'ledger',name:'Accounting',Icon:BookOpen}, {id:'results',name:'Evaluation',Icon:ChartNoAxesColumn},
]
const onPhone = matchMedia('screen and (max-width: 60rem)')
const current = ()=> new URLSearchParams(location.search)
function App() {
  const [data,setData] = useState<Workspace>()
  const [query,setQuery] = useState(current)
  const [modal,show] = useState<Modal>()
  const [mobile,setMobile] = useState(onPhone.matches)
  const [note,setNote] = useState('')
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [notice,setNotice] = useState('')
  const tab = query.get('tab') || ''
  const filter = query.get('filter')
  const term = (query.get('q')||'').toLowerCase()
  const entries = data?.invoices.filter(i=>{
    const d=i.document
    return (!filter || i.status===filter) && [d.number,d.po,d.supplier].join(' ').toLowerCase().includes(term)
  })||[]
  const chosen = entries.find(i=>i.id===query.get('id')) || entries[0]
  const proposed = proposal(chosen)
  const po = tab==='orders' ? query.get('po') : chosen?.document.po || proposed?.po
  const order = data?.orders.find(o=>keyOf(o.po)===keyOf(po||''))
  const bill = data?.bills.find(b=>b.invoice_id===chosen?.id)
  const report = (err:unknown) => setError(err instanceof Error ? err.message : 'Something went wrong. Retry.')
  async function reload(){
    const state=await request<Workspace>('workspace')
    setData(state)
    return state
  }
  useEffect(()=>{
    void reload().catch(report)
    const back=()=>{setQuery(current());show(undefined);setError('');setNotice('')}
    const resize=()=>setMobile(onPhone.matches)
    addEventListener('popstate',back); onPhone.addEventListener('change',resize)
    return ()=>{removeEventListener('popstate',back);onPhone.removeEventListener('change',resize)}
  },[])
  function update(params:Record<string,string>,reset=false) {
    const next = reset ? new URLSearchParams() : current()
    for (const [k,v] of Object.entries(params)) v ? next.set(k,v) : next.delete(k)
    history['q' in params || 'diff' in params ? 'replaceState':'pushState'](null,'',location.pathname+(next.size?'?'+next:''))
    setQuery(next); show(undefined); setError(''); setNotice(''); setNote('')
  }
  function close() {
    if (busy) return
    if (query.has('po')) update({po:''})
    show(undefined); setNote(''); setError('')
  }
  async function act(path:string,body?:FormData|string) {
    if (busy) return
    setBusy(true);setError('')
    try {
      const result = await request<{id?:string;invoice_id?:string;duplicate?:boolean}>(path,
        {method:'POST',body,headers:typeof body==='string'?{'Content-Type':'application/json'}:undefined})
      const updated=await reload()
      update({id:result.id||result.invoice_id||''},true)
      if (result.duplicate) setNotice('Already in the inbox. No new bill was created.')
      else if ((body instanceof FormData && body.has('investigate_first') ||
        Object.keys(updated.cases).some(name=>path==='samples/'+name)) &&
        updated.invoices.find(i=>i.id===result.id)?.status==='review')
          show('investigation')
    } catch(err) {
      report(err)
      const state = await reload().catch(()=>undefined)
      if (state && modal && modal !== 'upload' &&
          state.invoices.find(i=>i.id===chosen?.id)?.status!=='review') show(undefined)
    } finally {setBusy(false)}
  }
  const open = (m:Modal)=>{setError('');setNotice('');show(m)}
  const alert = error && <p className="error" role="alert">{error}</p>
  if (data?.desk) return <BatchDesk/>
  const decision = modal==='approve' || modal==='reject'
  const approving = modal==='approve'
  return <>
    <header className="top">
      <a className="brand" href="./" onClick={e=>{e.preventDefault();update({},true)}}>
        <img src="/mark.svg" width="32" height="32" alt=""/>InvoiceLens</a>
      <nav aria-label="Main">{destinations.map(({id,name,Icon})=>
        <button key={id} type="button" aria-current={tab===id?'page':undefined} onClick={()=>update({tab:id},true)}>
          <Icon/>{name}</button>)}</nav>
      <section className="tools">
        <button type="button" className="mode" aria-label="Demo mode" onClick={()=>open('demo')} title="How the demo works">
          <FlaskConical/>Demo mode</button>
        <button className="btn primary" type="button" onClick={()=>open('upload')} disabled={!data}>
          <Upload/>{mobile?'Upload':'Upload invoice'}</button>
      </section>
    </header>
    {notice && <output>{notice}<button type="button" aria-label="Dismiss" onClick={()=>setNotice('')}><X/></button></output>}
    {data && !modal && alert}
    <section className="work">
      {!data ? error ? <section className="empty">{alert}
        <button className="btn" type="button" onClick={()=>{setError('');void reload().catch(report)}}>Try again</button>
      </section> : <section className="loading" role="status">Loading invoices…</section> :
      tab==='orders' ? <Orders data={data} choose={po=>update({po})}/> :
      tab==='ledger' ? <Ledger data={data} choose={id=>update({id},true)}/> :
      tab==='results' ? <Evaluation data={data}/> :
      <InvoiceInbox {...{data,chosen,entries,query,update,mobile,open,busy}}
        send={()=>void act('invoices/'+chosen.id+'/send')}/>}
    </section>
    {modal==='demo' && <Dialog name="Demo mode" close={close}>
      <p>Compare synthetic invoices with purchase orders. Check the highlighted prices and quantities, then record your decision.</p>
      <p>Matches go straight to the test ledger. Try the same file twice to see duplicate protection.</p>
      <p>Storage uses {data?.database || 'a local database'}. {data?.gemini ? 'Choose a case, then Run with Gemini to investigate.' :
        'Local mode works offline. Evaluation shows recorded Gemini investigations.'}</p>
      <button className="btn primary" type="button" onClick={()=>open('upload')}>Try a sample</button>
    </Dialog>}
    {modal==='upload' && data && <Dialog name="Upload invoice" close={close}>
      <UploadForm data={data} busy={busy} submit={act}/>{alert}
    </Dialog>}
    {modal==='investigation' && data && chosen &&
      <InvestigationDialog key={chosen.id} invoice={chosen} enabled={data.gemini} close={close} reload={async()=>{
        const next=await reload()
        // A clean match can leave the review filter while its receipt is still on screen.
        if(filter && next.invoices.find(i=>i.id===chosen.id)?.status!==filter) {
          const params=current()
          params.delete('filter')
          params.set('id',chosen.id)
          history.replaceState({},'',location.pathname+'?'+params)
          setQuery(params)
        }
      }}/>}
    {order && (modal==='order'||query.has('po')) && <Dialog name={order.po} close={close} wide><OrderDetails order={order}/></Dialog>}
    {modal==='source' && chosen && <Dialog name={chosen.file_name} close={close} wide><Original invoice={chosen}/></Dialog>}
    {modal==='activity' && chosen && <Dialog name="Invoice activity" close={close}>
      <ol className="events">
        {[[chosen.created,'Read by '+chosen.reader],
          [chosen.created,chosen.investigation?.outcome==='match' ? 'Held for investigation' :
            chosen.findings.length ? 'Sent for review':'Automatically approved'],
          [chosen.investigation?.created, 'Gemini investigation · '+chosen.investigation?.summary],
          [chosen.reviewed,'Review recorded'],
          [chosen.posted,'Posted to test accounting / '+bill?.receipt]
        ].map(([time,msg],i)=>time && <li key={i}><strong>{msg}</strong><small>{new Date(time).toLocaleString()}</small>
          {i===1 && chosen.findings.map((f,j)=><p key={j}>{f.message}</p>)}
          {i===3 && <p>{chosen.note}</p>}</li>)}
      </ol>
    </Dialog>}
    {decision && chosen && <Dialog name={approving?'Approve and post?':'Reject invoice?'} close={close}>
      <p>{chosen.document.number} / {amount(chosen.document.total,chosen.document.currency)}</p>
      <p>{approving && proposed ? 'Confirm the verified '+(proposed.outcome==='link'?'order link':'catalogue alias')+
        ' on '+proposed.po+'. This posts one bill to test accounting. The printed invoice stays unchanged.' :
        approving?'You are accepting the highlighted differences. This posts one bill to test accounting.':
        'The invoice will stay in the inbox as rejected. A corrected file can be uploaded separately.'}</p>
      <form onSubmit={e=>{e.preventDefault();void act('invoices/'+chosen.id+'/decision',
        JSON.stringify({action:modal,note,confirmation:approving ? proposed?.id : undefined}))}}>
        <label>Reason for {approving?'approval':'rejection'}
          <textarea name="note" required minLength={3} maxLength={500} rows={3} value={note} onChange={e=>setNote(e.target.value)}
            placeholder={approving?'What explains the difference?':'What needs to be corrected?'}/>
        </label>
        {alert}
        <HStack gap={2} hAlign="end">
          <button className="btn" type="button" onClick={close}>Cancel</button>
          <button className={'btn '+(approving?'primary':'danger')} type="submit" disabled={busy||note.trim().length<3}>
            {busy?'Saving…':approving?'Approve & post':'Reject invoice'}</button>
        </HStack>
      </form>
    </Dialog>}
  </>
}

createRoot(document.getElementById('root')!).render(<App/>)
