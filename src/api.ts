export type Line = { sku: string; description: string; qty: string; price: string; amount: string }
export type Totals = { subtotal: string; tax: string; total: string }
export type Order = Totals & {
  po: string; supplier: string; currency: string; date: string; lines: Line[]; tax_rate: string
}
export type Document = Omit<Order, 'tax_rate'> & { number: string; uncertain: string[] }
export type Finding = { code: string; message: string; row: number | null; blocked: boolean }
export type RecordStatus = 'review' | 'approved' | 'posted' | 'rejected'
export type Invoice = {
  id: string; file_name: string; reader: string; document: Document; findings: Finding[]
  created: string; reviewed: string | null; posted: string | null; note: string; status: RecordStatus
  investigation: Investigation | null
}
export type Tool = 'search_orders' | 'compare_order' | 'lookup_item' | 'check_ledger' | 'inspect_source'
export type Evidence = {
  id: string; name: Tool; args: Record<string,string>; turn: number; summary: string
  facts: {
    orders?: {po:string; shared_skus:number; items:number; total:string; date:string}[]
    matches?: {number:string; receipt:string; total:string; by:string[]}[]
    differences?: ({sku:string; field:string; invoice?:string; order?:string} | string)[]
    catalogue?: {name:string; aliases:string[]}[]
    po?:string; printed?:string; invoice_total?:string; order_total?:string; findings?:string[]
    tax_rate?:string; total?:string; subtotal?:string; tax?:string; warnings?:string[]; truncated?:boolean
  }
}
export type Investigation = {
  id:string; model:string; created:string; elapsed_ms:number; turns:number; citations:string[]
  outcome:'match'|'link'|'alias'|'review'|'duplicate'|'stopped'
  summary:string; po:string; evidence:Evidence[]; warnings:string[]
}
export function proposal(invoice?:Invoice) {
  const r=invoice?.investigation
  return r && (r.outcome==='link' || r.outcome==='alias') ? r : undefined
}
export const duplicateRisk = (invoice: Invoice) =>
  invoice.investigation?.evidence.some(e=>e.facts.matches?.length)
export type Bill = {
  receipt: string; invoice_id: string; number: string; supplier: string
  total: string; currency: string; created: string
}
type Score = {
  invoices: number; accuracy: number; fields: number; correct: number; caught: number; planted: number
  rule_hits: number; false_holds: number; unreadable: number; controls: number; unsafe: number
}
type Results = Score & {
  formats: Record<string, Score>; development: Score; holdout: Score
  ledger: { posted: number; duplicates: number; expected: number; duplicate_uploads_blocked: number; repeated_sends_reused: number }
}
export type Workspace = {
  desk?: boolean
  orders: Order[]; invoices: Invoice[]; bills: Bill[]; samples: string[]
  database: string; gemini: boolean; results: Results | null; cases:Record<string,string>
}
export const statusNames = { review: 'Needs review', posted: 'Posted', approved: 'Approved', rejected: 'Rejected' }
export type Modal = 'approve' | 'reject' | 'activity' | 'upload' | 'source' | 'demo' | 'order' | 'investigation'
export const keyOf = (s: string) => s.replace(/[\s./_-]/g, '').toUpperCase()
export const title = (s: string) => !s ? 'Unknown supplier' : s === s.toUpperCase()
  ? s.toLowerCase().replace(/\b[a-z]/g, c => c.toUpperCase()) : s
export const formatDate = (s: string) => s ? new Date(s+'T12:00:00').toLocaleDateString('en-GB',
  {day:'numeric',month:'short',year:'numeric'}) : 'Missing'
export const amount = (s: string | number, currency = 'INR') => {
  if (s === '') return 'Missing'
  const formatted = Number(s).toLocaleString('en-IN', {minimumFractionDigits:2, maximumFractionDigits:2})
  return (currency === 'INR' ? '₹' : currency + ' ') + formatted
}
export async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const result = await fetch('/api/' + url, options)
  if (!result.ok) {
    const body = await result.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'Request failed. Check the document and try again.')
  }
  return result.json()
}
