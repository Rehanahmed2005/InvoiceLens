import { useEffect, useState } from 'react'
import { ArrowLeft, CheckCircle2, ChevronLeft, ChevronRight, FileText, Upload } from 'lucide-react'
import { HStack } from '@astryxdesign/core/HStack'
import { Button } from '@astryxdesign/core/Button'
import { amount, formatDate, title, type Invoice, type Order, type Workspace } from '../api'
import { Mark } from '../ui'
import { AgentResults } from './agent-results'

export function Orders({data, choose}:{data:Workspace; choose:(po:string)=>void}) {
  return <article className="records">
    <h1>Purchase orders</h1>
    <p>Approved quantities, rates and tax for comparison.</p>
    <ul>{data.orders.map(order=><li key={order.po}>
      <button className="record" type="button" onClick={()=>choose(order.po)}>
        <Mark name={order.supplier}/><strong>{order.supplier}</strong><b>{order.po}</b>
        <small>{formatDate(order.date)}</small><small>{order.lines.length} items</small>
        <b>{amount(order.total)}</b><ChevronRight/>
      </button>
    </li>)}</ul>
  </article>
}

export function OrderDetails({order:o}:{order:Order}) {
  return <>
    <p>{o.supplier} / {formatDate(o.date)}</p>
    <table className="items">
      <thead><tr><th>Item</th><th>Quantity</th><th>Unit price</th><th>Line total</th></tr></thead>
      <tbody>{o.lines.map(l=><tr key={l.sku}>
        <th scope="row">{l.description}<small>{l.sku}</small></th>
        <td data-label="Quantity">{l.qty}</td><td data-label="Unit price">{amount(l.price)}</td>
        <td data-label="Line total">{amount(l.amount)}</td>
      </tr>)}</tbody>
    </table>
    <strong className="right">Total including {o.tax_rate}% tax &nbsp; {amount(o.total)}</strong>
  </>
}

export function Ledger({data,choose}:{data:Workspace;choose:(id:string)=>void}) {
  return <article className="records">
    <h1>Test accounting</h1>
    <p>{data.bills.length} receipts in the local ledger. No money moves.</p>
    {data.bills.length===0 ? <p className="empty">Approved invoices will appear here.</p> :
    <ul>{data.bills.map(b=><li key={b.receipt}>
      <button className="record" type="button" onClick={()=>choose(b.invoice_id)}>
        <Mark name={b.supplier}/><strong>{title(b.supplier)}</strong><b>{b.number}</b><small>{b.receipt}</small>
        <small className="pass"><CheckCircle2/>Posted</small><b>{amount(b.total)}</b><ChevronRight/>
      </button>
    </li>)}</ul>}
  </article>
}

export function Evaluation({data}:{data:Workspace}) {
  const r = data.results
  if (!r) return <section className="empty">Generate a local evaluation report to see results.</section>
  return <article className="records evaluation">
    <h1>Evaluation</h1>
    <AgentResults/>
    <h2>Document reading</h2>
    <p>Separate run on {r.invoices} synthetic invoices. The local reader uses a fixed layout. This run did not use Gemini.</p>
    <dl className="scores">
      <section><dt>Planted errors identified</dt><dd>{r.caught} / {r.planted}</dd></section>
      <section><dt>Fields read correctly</dt><dd>{r.accuracy}%</dd></section>
      <section><dt>Incorrect approvals</dt><dd>{r.unsafe}</dd></section>
    </dl>
    <h3>Accuracy by format</h3>
    <table className="items">
      <thead><tr><th>Format</th><th>Invoices</th><th>Correct fields</th><th>Accuracy</th><th>Errors found</th></tr></thead>
      <tbody>{Object.entries(r.formats).map(([key,v])=><tr key={key}>
        <th>{key.toUpperCase()}</th><td data-label="Invoices">{v.invoices}</td>
        <td data-label="Correct fields">{v.correct} / {v.fields}</td>
        <td data-label="Accuracy">{v.accuracy}%</td>
        <td data-label="Errors found">{v.caught} / {v.planted}</td>
      </tr>)}</tbody>
    </table>
    <p>{r.unreadable} documents could not be read. Every field on those documents counted as a miss.
      {' '}{r.false_holds} of {r.controls} clean invoices were held.</p>
    <h2>Performance on new scans and PDFs</h2>
    <p>After tuning on {r.development.invoices} files, the reader scored {r.holdout.accuracy}% on {r.holdout.invoices} new files.
      It identified {r.holdout.caught} of {r.holdout.planted} planted errors in that set.</p>
    <h2>Accounting retries</h2>
    <p>In a separate test, {r.ledger.posted} approved invoices produced {r.ledger.duplicates} duplicate bills.
      The API blocked {r.ledger.duplicate_uploads_blocked} repeat uploads and reused receipts on {r.ledger.repeated_sends_reused} retries.</p>
    <a href="/api/report" download="invoicelens-results.json" className="btn"><FileText/>Download results</a>
  </article>
}

export function Original({invoice}:{invoice:Invoice}) {
  const [page,setPage] = useState(1)
  const [count,setCount] = useState(1)
  const [url,setUrl] = useState('')
  const [zoom,setZoom] = useState(false)
  useEffect(()=>{
    let live=true, objectUrl=''
    setUrl('')
    fetch('/api/invoices/'+invoice.id+'/preview?page='+page).then(async r=>{
      if (!r.ok) throw Error()
      const blob = await r.blob()
      if (!live) return
      setCount(Number(r.headers.get('X-Page-Count') || 1))
      objectUrl = URL.createObjectURL(blob)
      setUrl(objectUrl)
    }).catch(()=>{ if (live) setUrl('error') })
    return ()=>{live=false; URL.revokeObjectURL(objectUrl)}
  },[invoice.id,page])
  return <>
    <HStack vAlign="center" gap={2}>
      <Button isIconOnly icon={<ChevronLeft/>} label="Previous page" isDisabled={page===1} onClick={()=>setPage(page-1)}/>
      <small>Page {page} of {count}</small>
      <Button isIconOnly icon={<ChevronRight/>} label="Next page" isDisabled={page>=count} onClick={()=>setPage(page+1)}/>
      <button className="link" type="button" onClick={()=>setZoom(!zoom)}>{zoom?'Fit to width':'Zoom in'}</button>
    </HStack>
    <section className={'paper '+(zoom?'zoom':'')}>
      {url==='error' ? 'Preview unavailable. Reopen to retry.' : url ?
      <img width="1200" height="1600" src={url} alt={'Original invoice '+invoice.document.number}/> : 'Preparing preview…'}
    </section>
  </>
}

export function UploadForm({data,busy,submit}:{data:Workspace;busy:boolean;submit:(path:string,form?:FormData)=>void}) {
  const [file,setFile] = useState<File>()
  const [reader,setReader] = useState('local')
  const [hold,setHold] = useState(false)
  const [drag,setDrag] = useState(false)
  return <>
    <label className={'drop '+(drag?'drag':'')} onDragOver={e=>{e.preventDefault();setDrag(true)}}
      onDragLeave={()=>setDrag(false)} onDrop={e=>{e.preventDefault();setDrag(false);setFile(e.dataTransfer.files[0])}}>
      <Upload/><strong>{file?.name || 'Choose a file or drop it here'}</strong><small>PDF, PNG or JPEG up to 8 MB</small>
      <input type="file" name="file" accept="application/pdf,image/png,image/jpeg" disabled={busy}
        onChange={e=>setFile(e.target.files?.[0])}/>
    </label>
    <label>Document reader
      <select name="reader" value={reader} disabled={busy} onChange={e=>setReader(e.target.value)}>
        <option value="local">Local sample layouts</option>
        <option value="gemini" disabled={!data.gemini}>Gemini {data.gemini ? 'for other layouts':'(setup required)'}</option>
      </select>
    </label>
    <label className="hold-option"><input type="checkbox" checked={hold} disabled={busy || !data.gemini}
      onChange={e=>setHold(e.target.checked)}/>Investigate before posting</label>
    <p>{reader==='local' ? 'Local reading supports the sample layouts.' :
      'Gemini sends this file to Google. Use synthetic files and a project with billing disabled.'}
      {' '}{hold ? 'The invoice will wait for you to start Gemini separately.' : 'Clean matches post to test accounting.'}</p>
    <button type="button" className="btn primary" disabled={!file||busy} onClick={()=>{
      if (!file) return
      const form = new FormData()
      form.append('file',file); form.append('mode',reader)
      if(hold) form.append('investigate_first','true')
      submit('invoices',form)
    }}>{busy ? 'Checking invoice…':'Check invoice'}</button>
    <h3>Try a sample</h3>
    {data.samples.map((name,i)=><button key={name} type="button" disabled={busy} className="sample"
      onClick={()=>submit('samples/'+name)}><FileText/>{name}<small>{i===0?'Unit price change':'Matching scan'}</small><ChevronRight/></button>)}
    <h3>Investigation cases</h3>
    {Object.entries(data.cases).map(([name,reason])=><button key={name} type="button" disabled={busy} className="sample"
      onClick={()=>submit('samples/'+name)}><FileText/>{name}<small>{reason}</small><ChevronRight/></button>)}
  </>
}
