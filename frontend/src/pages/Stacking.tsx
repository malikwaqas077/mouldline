import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import type { Meta, Pallet } from '../api/types'
import { box, stage } from '../components/three'
import { ErrorBox, Good, PageHead, Section, Slider, Spinner, Stat } from '../components/ui'
import { pct, useMeta, useSettled } from '../lib/hooks'

function View({ p, height }: { p: Pallet; height: number }) {
  const el = useRef<HTMLDivElement>(null)
  const [broken, setBroken] = useState(false)
  useEffect(() => {
    if (!el.current) return
    let v: ReturnType<typeof stage>
    try { v = stage(el.current, [2.3, -2.4, 1.9], [0, 0, 0.55]) } catch { setBroken(true); return }
    v.scene.add(box(6, 6, 0.02, '#c5cad0', 0, 0, -0.011))
    for (const y of [-0.45, 0, 0.45]) v.scene.add(box(1.2, 0.1, 0.1, '#b08a5b', 0, y, 0.05))
    for (let i = 0; i < 7; i++) v.scene.add(box(0.12, 1.0, 0.022, '#c9a271', -0.54 + i * 0.18, 0, 0.125))
    for (const b of p.boxes) v.scene.add(box((b.w - 8) / 1000, (b.h - 8) / 1000, height / 1000 - 0.003, b.layer % 2 ? '#e88b4e' : '#d2641f', (b.x + b.w / 2 - 600) / 1000, (b.y + b.h / 2 - 500) / 1000, 0.15 + ((b.layer + 0.5) * height) / 1000))
    return () => v.stop()
  }, [p, height])
  return broken ? <p className="text-sm text-ink-soft p-6 bg-panel rounded-md">This browser cannot show 3D. The figures still work.</p> : <div ref={el} role="img" aria-label={`3D view of ${p.total} parts on a pallet in ${p.layers} layers. Drag to turn it.`} className="w-full aspect-[4/3] rounded-md overflow-hidden border border-line cursor-grab touch-pan-y" />
}
export function StackingPage() {
  const meta = useMeta()
  if (!meta.data) return meta.error ? <ErrorBox error={meta.error} /> : <Spinner />
  return <Inner meta={meta.data} />
}
function Inner({ meta }: { meta: Meta }) {
  const from = (id: string) => { const p = meta.parts.find((x) => x.id === id)!; return { length: Math.max(p.box[0], p.box[1]), width: Math.min(p.box[0], p.box[1]), height: p.box[2], mass: p.mass } }
  const [ask, setAsk] = useState({ ...from('foot'), max_height: 1500, max_mass: 1000 })
  const settled = useSettled(ask, 250)
  const q = useQuery({ queryKey: ['pallet', settled], queryFn: async () => ({ asked: settled, plan: await api.pallet(settled) }), placeholderData: keepPreviousData })
  const set = (k: keyof typeof ask) => (v: number) => setAsk((a) => ({ ...a, [k]: v }))
  const p = q.isError ? undefined : q.data?.plan
  return (
    <>
      <PageHead title="Stack finished parts on a pallet">Finds a full layer, turns every second layer so that the stack locks together where it safely can, and checks weight, support and tipping.</PageHead>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Section title="Pallet, 1200 × 1000 mm">
          <div className="flex flex-wrap gap-2 mb-3" role="group" aria-label="Part">{meta.parts.map((x) => { const f = from(x.id), on = (Object.keys(f) as (keyof typeof f)[]).every((k) => f[k] === ask[k]); return <button key={x.id} aria-pressed={on} className={on ? 'btn-primary' : 'btn-ghost'} onClick={() => setAsk((a) => ({ ...a, ...f }))}>{x.name}</button> })}</div>
          <ErrorBox error={q.error} />
          {p && q.data ? <View p={p} height={q.data.asked.height} /> : !q.isError && <Spinner />}
        </Section>
        <div className="space-y-5">
          <Section title="Result">{p && <>
            <dl className="grid grid-cols-2 gap-3"><Stat label="Parts" value={p.total} note={`${p.layers} layers of ${p.per_layer}`} /><Stat label="Weight" value={`${p.mass.toFixed(0)} kg`} /><Stat label="Height with pallet" value={`${p.height.toFixed(0)} mm`} /><Stat label="Layer area used" value={pct(p.used)} />
              <Stat label="Parts tied to two below" value={pct(p.locked)} note={p.how === 'same' ? 'All layers alike' : 'Every second layer turned'} /><Stat label="Starts to tip at" value={`${p.tip_g.toFixed(2)} g`} note="Sideways, if rigid" /></dl>
            <div className="mt-4 space-y-2">{p.notes.length ? p.notes.map((n) => <p key={n} className="text-sm rounded-md bg-warn-soft text-warn px-3 py-2">{n}</p>) : <Good>Every check passes.</Good>}</div></>}
          </Section>
          <Section title="Part and limits"><div className="space-y-3">
            <Slider label="Length" value={ask.length} min={100} max={1200} step={5} unit=" mm" onChange={set('length')} /><Slider label="Width" value={ask.width} min={90} max={1000} step={5} unit=" mm" onChange={set('width')} /><Slider label="Height" value={ask.height} min={10} max={500} step={5} unit=" mm" onChange={set('height')} />
            <Slider label="Weight" value={ask.mass} min={1} max={40} step={0.5} unit=" kg" onChange={set('mass')} /><Slider label="Tallest stack" value={ask.max_height} min={400} max={2200} step={50} unit=" mm" onChange={set('max_height')} /><Slider label="Heaviest load" value={ask.max_mass} min={100} max={1500} step={50} unit=" kg" onChange={set('max_mass')} />
          </div></Section>
        </div>
      </div>
    </>
  )
}
