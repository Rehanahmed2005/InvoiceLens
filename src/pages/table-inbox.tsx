import { Layout, LayoutPanel, LayoutContent } from '@astryxdesign/core/Layout'
import { HStack } from '@astryxdesign/core/HStack'
import { Button } from '@astryxdesign/core/Button'
import { Switch } from '@astryxdesign/core/Switch'
import { ArrowLeft, ArrowRight, Check, ChevronDown, ChevronUp, CircleCheck, CircleAlert, FileText,
  FileSearch, History, Inbox, ListFilter, ScanLine, Search, Send, X } from 'lucide-react'
import { amount, duplicateRisk, formatDate, keyOf, proposal, statusNames, title, type Invoice, type Order, type Modal, type Workspace } from '../api'
import { outcomes } from '../investigation'
import { Mark, Pair, Status } from '../ui'

type Props = {
  data: Workspace; chosen?: Invoice; entries: Invoice[]; mobile: boolean
  update: (query: Record<string,string>)=>void; query: URLSearchParams; open:(m:Modal)=>void
  send:()=>void; busy:boolean
}

export default function InvoiceInbox(props: Props) {
  const {data,entries,chosen,query,update,mobile} = props
  const reviewCount = data.invoices.filter(i=>i.status==='review').length
  const state = query.get('filter') || ''
  const search = query.get('q') || ''
  const queue = <aside className="queue">
    <header>
      <HStack vAlign="center" hAlign="between">
        <h2>Inbox <small className="count">{data.invoices.length}</small></h2>
        <label className={'filter '+(state ? 'selected':'')}>
          <ListFilter/> {state ? statusNames[state as keyof typeof statusNames] : 'Filter'}
          <select aria-label="Filter by status" value={state} onChange={e=>update({filter:e.currentTarget.value,id:''})}>
            <option value="">All invoices</option>
            {Object.entries(statusNames).map(([s, name])=><option key={s} value={s}>{name}</option>)}
          </select>
        </label>
      </HStack>
      <label className="search"><Search/>
        <input type="search" name="query" placeholder="Search invoices..." aria-label="Search invoices"
          value={search} onChange={e=>update({q:e.currentTarget.value,id:''})} autoComplete="off"/>
      </label>
      <nav aria-label="Queue">
        <button type="button" aria-pressed={!state} onClick={()=>update({filter:'',id:''})}>All invoices</button>
        <button type="button" aria-pressed={state==='review'} onClick={()=>update({filter:'review',id:''})}>
          Needs review <small>{reviewCount}</small></button>
      </nav>
    </header>
    <ul>{entries.map(({id,document:d,status})=><li key={id}>
      <button type="button" className="entry" aria-current={id===chosen?.id} onClick={()=>update({id})}>
        <Mark name={d.supplier}/>
        <strong>{title(d.supplier)}</strong>
        <b>{amount(d.total,d.currency)}</b>
        <small>{d.number || 'Unreadable'}</small>
        <Status status={status}/>
      </button>
    </li>)}
    {!entries.length && <li className="empty"><Inbox/>No matching invoices
      <button className="link" type="button" onClick={()=>update({filter:'',q:''})}>Clear filters</button></li>}
    </ul>
  </aside>
  const detail = chosen ? <Detail key={chosen.id} {...props} invoice={chosen}/> :
    <section className="empty"><Inbox/>Select an invoice to compare with its order</section>
  if (mobile) return chosen && query.get('id') ? detail : queue
  return <Layout start={<LayoutPanel label="Invoice queue" padding={0} width="clamp(20rem, 28%, 25rem)" isScrollable={false}>
    {queue}</LayoutPanel>} content={<LayoutContent padding={0}>{detail}</LayoutContent>}/>
}

function Detail({invoice, data, entries, open, update, query, mobile, send, busy}:Props & {invoice:Invoice}) {
  const {document:d,findings,status} = invoice
  const proposed = proposal(invoice)
  const report = invoice.investigation
  const order = data.orders.find(o=>keyOf(o.po)===keyOf(d.po || proposed?.po || ''))
  const index = entries.indexOf(invoice)
  const blocked = duplicateRisk(invoice) || (!proposed && findings.some(f=>f.blocked))
  const pending = findings.some(f=>f.code==='pending')
  const reviewing = status==='review'
  const only = query.has('diff')
  const delta = order && d.total && order.currency===d.currency ? Number(d.total)-Number(order.total) : null
  const difference = delta ? amount(Math.abs(delta)) + (delta>0 ? ' above' : ' below') + ' the order total, including tax.' : ''
  const changed = new Set(findings.map(f=>f.row).filter(i=>i!==null))
  const headings = {review:findings.length + (findings.length===1?' discrepancy found':' discrepancies found'),
    posted:invoice.reviewed ? 'Approved after review' : 'All checks passed', rejected:'Invoice rejected', approved:'Waiting for a receipt'}
  const details = findings.filter(f=>f.blocked).map(f=>f.message).join('. ')
  const summary = reviewing && report && report.outcome!=='stopped' ? report.summary :
    (reviewing ? details || difference || 'Check the highlighted quantities and unit prices.' :
    invoice.note || (status==='posted' ? 'Every line matches the purchase order. Posted to test accounting.' : 'Retry to confirm the accounting entry.'))
  return <article className="detail">
    <section className="scroll">
      {mobile && <button className="link back" type="button" onClick={()=>update({id:''})}><ArrowLeft/>Inbox</button>}
      <header className="detail-head">
        <HStack gap={3} vAlign="center" wrap="wrap">
          <h1>{d.number || 'Missing number'}</h1><Status status={status}/>
        </HStack>
        <HStack gap={2} vAlign="center">
          <button className="btn" type="button" onClick={()=>open('source')}><FileText/>View original</button>
          <Button label="Previous invoice" icon={<ChevronUp/>} isIconOnly isDisabled={index<=0}
            onClick={()=>update({id:entries[index-1].id})}/>
          <Button label="Next invoice" icon={<ChevronDown/>} isIconOnly isDisabled={index===entries.length-1}
            onClick={()=>update({id:entries[index+1].id})}/>
        </HStack>
      </header>
      <dl className="fields">
        <section><dt>Supplier</dt><dd>{title(d.supplier)}</dd></section>
        <section><dt>{reviewing && proposed?.outcome==='link'?'Proposed order':'Purchase order'}</dt><dd>{order ? <button type="button" className="link"
          onClick={()=>open('order')}>{order.po}</button> : d.po || 'Missing'}</dd></section>
        <section><dt>Invoice date</dt><dd>{formatDate(d.date)}</dd></section>
        <section><dt>Invoice total</dt><dd>{amount(d.total,d.currency)}</dd></section>
      </dl>
      <section className={'finding '+status}>
        <Pair/>
        <section>
          <h2><ScanLine/>{reviewing && report && report.outcome!=='stopped' ? outcomes[report.outcome] :
            pending && reviewing ? 'Investigation requested' : headings[status]}</h2>
          <p>{summary}</p>
          {blocked && reviewing && !pending && <p className="block">Posting is blocked until the issue is resolved.</p>}
        </section>
      </section>
      {(reviewing || report) && <button className="investigate-row" type="button" onClick={()=>open('investigation')}>
        <FileSearch/><strong>{report?'View investigation':'Investigate with Gemini'}</strong>
        <small>{report ? report.evidence.length+' tool calls · '+outcomes[report.outcome] :
          data.gemini?'Check supporting records':'Setup required'}</small><ArrowRight/>
      </button>}
      <section className="section-heading">
        <h2>Line items <small className="count">{d.lines.length}</small></h2>
        {changed.size>0 && <Switch label="Differences only" value={only} size="sm"
          onChange={v=>update({diff:v?'1':''})}/>}
      </section>
      <Comparison invoice={invoice} order={order} only={only && changed.size>0}/>
      <section className="totals">
        <table aria-label="Invoice totals">
          <thead><tr><th scope="col">Summary</th><th scope="col">Order</th><th scope="col">Invoice</th></tr></thead>
          <tbody>{(['subtotal','tax','total'] as const).map(k=><tr key={k}>
            <th scope="row">{{subtotal:'Subtotal',tax:'Tax',total:'Total'}[k]}</th>
            <td>{order ? amount(order[k]):'—'}</td>
            <td>{amount(d[k],d.currency)}</td>
          </tr>)}</tbody>
        </table>
      </section>
    </section>
    <footer className="decision">
      <button type="button" className="link quiet" aria-label="Activity" onClick={()=>open('activity')}><History/>Activity</button>
      {reviewing ? <HStack gap={2}>
        <button className="btn reject" type="button" onClick={()=>open('reject')}><X/>Reject</button>
        {!blocked && <button className="btn primary" type="button" onClick={()=>open('approve')}><Check/>{proposed?'Confirm & post':'Approve & post'}</button>}
      </HStack> : status==='approved' ? <button className="btn primary" type="button" disabled={busy} onClick={send}>
        <Send/>Retry posting</button> : <Status status={status}/>}
    </footer>
  </article>
}

function Comparison({invoice,order,only}:{invoice:Invoice;order?:Order;only:boolean}) {
  const {document:d,findings} = invoice
  return <table className="items" aria-label="Line comparison">
    <thead><tr>{['Item','Quantity','Unit price','Line total','Check'].map(k=><th key={k} scope="col">{k}</th>)}</tr></thead>
    <tbody>{d.lines.map((line,i)=>{
      const expected = order?.lines.find(l=>keyOf(l.sku)===keyOf(line.sku))
      const issues = findings.filter(f=>f.row===i)
      if (!issues.length && only) return null
      const label = issues.length!==1 ? 'Review' : issues[0].code==='price' ? 'Price mismatch'
        : issues[0].code==='qty' ? 'Qty mismatch' : 'Review'
      const value = (k:'price'|'qty')=>{
        const diff = issues.find(f=>f.code===k)
        const fmt = (n:string) => k==='price' ? amount(n,d.currency) : n || 'Missing'
        return diff && expected ? <mark aria-label={'Order '+fmt(expected[k])+', invoice '+fmt(line[k])}><del>{fmt(expected[k])}</del><ArrowRight size={13}/>{fmt(line[k])}</mark> : fmt(line[k])
      }
      return <tr key={i}>
        <th scope="row">{line.description || 'Unknown item'}<small>{line.sku || 'Missing SKU'}</small></th>
        <td data-label="Quantity">{value('qty')}</td>
        <td data-label="Unit price">{value('price')}</td>
        <td data-label="Line total">{amount(line.amount,d.currency)}</td>
        <td data-label="Check">{issues.length ? <small className="flag"><CircleAlert/>{label}</small> :
          expected ? <small className="pass"><CircleCheck/>Matched</small> : 'No order'}</td>
      </tr>
    })}</tbody>
  </table>
}
