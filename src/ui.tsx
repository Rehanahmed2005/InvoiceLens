import { useEffect, useRef, type ReactNode } from 'react'
import { CheckCircle2, CircleAlert, CircleSlash, Clock3, X } from 'lucide-react'
import { HStack } from '@astryxdesign/core/HStack'
import { Button } from '@astryxdesign/core/Button'
import { statusNames, type RecordStatus } from './api'
import './pair.js'

declare global {
  interface Window {
    HL: { inject: (doc: Document) => void }
    sheetFigure: { mount: (els: {stage: HTMLElement; svg: SVGElement; read: object}, value: number) => {destroy: () => void} }
  }
}

export function Pair() {
  const stage = useRef<HTMLElement>(null)
  const svg = useRef<SVGSVGElement>(null)
  useEffect(() => {
    if (!window.HL || !window.sheetFigure) return
    window.HL.inject(document)
    const pair = window.sheetFigure.mount({stage: stage.current!, svg: svg.current!, read: {}}, 22)
    return () => pair.destroy()
  }, [])
  return <figure aria-hidden="true" className="pair" ref={stage} data-hairline="pair">
    <svg ref={svg} viewBox="0 0 400 320" />
  </figure>
}

const emblems = [
  'M3 24V8l5-3 8 12 8-12 5 3v16l-5 3V15l-8 12-8-12v12Z',
  'M4 4h24L18 14H4ZM4 16h14L4 30Z',
  'M2 26L14 4h6L8 26ZM13 26l9-16 8 16Z',
  'M16 1l3 10 10-4-7 9 7 9-10-4-3 10-3-10-10 4 7-9-7-9 10 4Z',
  'M6 5h12a10 10 0 1 1 0 20h-3V13h-2v16H6Z',
  'M2 17C2 2 16 2 16 17c0-15 14-15 14 0 0 14-14 14-14 0 0 14-14 14-14 0',
  'M16 2 30 27H2Zm0 11-5 10h10Z',
  'M3 6h26v6H3ZM7 15h18v5H7Zm5 8h8v5h-8Z',
  'M3 25 12 6h6L9 25Zm11 0 7-15 8 15Z',
  'M2 17a14 14 0 0 1 28 0ZM5 20h22l-6 8H11Z',
]
const names = ['meridian','forma','arc','northstar','paper','kora','prism','terra','axis','sona']
export function Mark({name}: {name: string}) {
  const i = name.toLowerCase()==="kora goods" ? 6 : names.indexOf(name.split(' ')[0].toLowerCase())
  return <i className={'emblem logo'+i} aria-hidden="true">{i < 0 ? name.slice(0,1).toUpperCase() :
    <svg viewBox="0 0 32 32" width="24" height="24" fill="currentColor" fillRule="evenodd"><path d={emblems[i]}/></svg>}</i>
}
export function Status({status}: {status: RecordStatus}) {
  const Symbol = {posted:CheckCircle2, approved:Clock3, review:CircleAlert, rejected:CircleSlash}[status]
  return <small className={'status '+status}><Symbol size={14}/>{statusNames[status]}</small>
}
export function Dialog({name, close, children, wide=false}: {name:string; close:()=>void; children:ReactNode; wide?:boolean}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const node = ref.current!
    node.showModal()
    return () => node.close()
  }, [])
  return <dialog ref={ref} className={wide ? 'wide' : undefined} aria-labelledby="dialog-name"
    onCancel={e=>{e.preventDefault();close()}} onClick={e=>{if (e.target === ref.current) close()}}>
    <article>
      <HStack hAlign="between" vAlign="center" gap={3}>
        <h2 id="dialog-name">{name}</h2>
        <Button variant="ghost" label="Close" isIconOnly icon={<X/>} onClick={close}/>
      </HStack>
      {children}
    </article>
  </dialog>
}
