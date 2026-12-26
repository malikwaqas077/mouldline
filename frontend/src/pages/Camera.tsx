import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Shuffle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'
import type { Kind, Look, Meta } from '../api/types'
import { axis, Chip, ErrorBox, PageHead, Section, Slider, Spinner, Stat, tip } from '../components/ui'
import { pct, useMeta, useSettled } from '../lib/hooks'

const RAMP = [[28, 31, 36], [58, 78, 110], [70, 130, 150], [150, 180, 120], [250, 205, 110], [255, 245, 215]]
const ramp = (u: number) => { const x = Math.max(0, Math.min(0.9999, u)) * (RAMP.length - 1), i = Math.floor(x), f = x - i; return RAMP[i].map((a, j) => a + (RAMP[i + 1][j] - a) * f) }

function Picture({ d, mode }: { d: Look; mode: 'height' | 'residual' }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const c = ref.current, g = c?.getContext('2d')
    if (!c || !g) return
    const [H, W] = d.shape, k = 3
    c.width = H * k; c.height = W * k                                   // the belt runs left to right on screen
    const im = g.createImageData(H, W), data = mode === 'residual' && d.residual ? d.residual : d.image
    for (let r = 0; r < H; r++) for (let col = 0; col < W; col++) {
      const v = data[r * W + col], o = ((W - 1 - col) * H + r) * 4
      let rgb: number[]
      if (mode === 'residual') { const u = Math.max(-1, Math.min(1, v / 150)); rgb = u < 0 ? [240 + 200 * u, 240 + 110 * u, 240 + 10 * u] : [240 - 60 * u, 240 - 180 * u, 240 - 215 * u] }
      else rgb = v === -9999 ? [0, 0, 0] : ramp((v + 60) / 1700)
      im.data.set([...rgb, 255], o)
    }
    const small = document.createElement('canvas')
    small.width = H; small.height = W
    small.getContext('2d')!.putImageData(im, 0, 0)
    g.imageSmoothingEnabled = false
    g.drawImage(small, 0, 0, H * k, W * k)
    const px = (x: number, y: number): [number, number] => [(y / d.px + (H - 1) / 2) * k, (W - 1 - (x / d.px + (W - 1) / 2)) * k]
    if (!d.result || !d.outline) return
    const [x, y, a] = d.result.pose, [hx, hy] = d.outline, cos = Math.cos(a), sin = Math.sin(a), ink = mode === 'residual' ? '#1c1f24' : '#ffffff'
    const at = (u: number, v: number) => px(x + cos * u - sin * v, y + sin * u + cos * v)
    g.strokeStyle = ink; g.lineWidth = 2; g.setLineDash([8, 5]); g.beginPath()
    ;[[-hx, -hy], [hx, -hy], [hx, hy], [-hx, hy]].forEach(([u, v], i) => { const p = at(u, v); if (i) g.lineTo(...p); else g.moveTo(...p) })
    g.closePath(); g.stroke(); g.setLineDash([])
    g.beginPath(); g.moveTo(...at(0, 0)); g.lineTo(...at(0, hy * 0.6)); g.stroke()
    for (const f of d.result.defects) {
      const p = px(f.x, f.y), r = Math.max(16, (Math.sqrt(f.area_mm2) / 1000 / d.px) * k * 0.8)
      g.lineWidth = 5; g.strokeStyle = '#1c1f24'; g.beginPath(); g.arc(...p, r, 0, 7); g.stroke(); g.lineWidth = 2.5; g.strokeStyle = '#ffb27a'; g.stroke()
    }
  }, [d, mode])
  return <canvas ref={ref} role="img" aria-label={mode === 'height' ? 'Height picture from above' : 'Difference between the part and its drawing'} className="w-full rounded-md border border-line" style={{ aspectRatio: `${d.shape[0]} / ${d.shape[1]}` }} />
}

export function CameraPage() {
  const meta = useMeta()
  if (!meta.data) return meta.error ? <ErrorBox error={meta.error} /> : <Spinner />
  return <Inner meta={meta.data} />
}
function Inner({ meta }: { meta: Meta }) {
  const [ask, setAsk] = useState({ seed: 12, kind: 'foot' as string | null, defect: 'short' as string | null, size: null as number | null, noise: 1 })
  const [mode, setMode] = useState<'height' | 'residual'>('height')
  const settled = useSettled(ask, 200)
  const q = useQuery({ queryKey: ['look', settled], queryFn: () => api.look(settled), placeholderData: keepPreviousData })
  const d = q.data, e = meta.vision, kinds = Object.keys(meta.kinds) as Kind[]
  const name = (id: string) => meta.parts.find((p) => p.id === id)?.name ?? id
  const [spot, setSpot] = useState<Kind>('short')
  const good = e.table.good, goods = kinds.reduce((a, k) => a + good[k], 0) + good.refused
  return (
    <>
      <PageHead title="Find the part and check it">A 3D camera looks down at the belt. The program compares what it sees with the drawing, finds where the part lies, and treats whatever still differs as a defect. There is no training, so a new product needs only its drawing.</PageHead>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Section title="What the camera sees" action={<div className="flex gap-1" role="group" aria-label="Picture">{(['height', 'residual'] as const).map((m) => <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)} className={mode === m ? 'btn-primary' : 'btn-ghost'}>{m === 'height' ? 'Height' : 'Difference'}</button>)}</div>}>
          <ErrorBox error={q.error} />
          {d ? <Picture d={d} mode={mode} /> : <Spinner />}
          <p className="text-xs text-ink-soft mt-2">{mode === 'height' ? 'Lighter is higher. Black dots are places the camera could not measure. The dashed box is where the program thinks the part is.' : 'Blue is lower than the drawing, orange is higher. A ring marks each defect found.'} The picture is simulated.</p>
        </Section>
        <div className="space-y-5">
          <Section title="Answer">
            {d && (d.result ? (
              <div aria-live="polite">
                <p className="flex flex-wrap gap-2 items-center"><Chip tone={d.result.verdict === 'good' ? 'good' : 'danger'}>{d.result.verdict === 'good' ? 'Send to paint' : d.result.verdict === 'stem' && d.cut?.ok ? 'Cut the stem, then look again' : `Reject: ${meta.kinds[d.result.verdict].toLowerCase()}`}</Chip><span className="font-medium">{name(d.result.part)}</span></p>
                <dl className="grid grid-cols-2 gap-3 mt-3">
                  <Stat label="Along the belt" value={`${(1000 * d.result.pose[1]).toFixed(1)} mm`} /><Stat label="Across the belt" value={`${(1000 * d.result.pose[0]).toFixed(1)} mm`} />
                  {d.error && <><Stat label="Error in place" value={`${d.error.place_mm.toFixed(2)} mm`} /><Stat label="Error in angle" value={`${d.error.turn_deg.toFixed(2)}°`} /></>}
                </dl>
                {d.result.defects.map((f, i) => <p key={i} className="text-sm mt-2">{meta.kinds[f.kind]}: {f.area_mm2.toFixed(0)} mm², {Math.abs(f.height_mm).toFixed(0)} mm {f.height_mm > 0 ? 'above' : 'below'} the drawing.</p>)}
                {d.cut && <p className="text-sm mt-2 rounded-md bg-panel px-3 py-2">{d.cut.ok ? <>The arm can cut this stem off in about <strong>{d.cut.seconds!.toFixed(1)} s</strong> and leave {d.cut.stub_mm} mm standing. It can reach it from {d.cut.sides} of 8 directions.</> : d.cut.why}</p>}
                <p className="text-sm text-ink-soft mt-3">Truth: {name(d.truth.part).toLowerCase()}, {meta.kinds[d.truth.defect].toLowerCase()}{d.truth.size ? `, ${d.truth.size.toFixed(0)} mm` : ''}. {d.result.verdict === d.truth.defect && d.result.part === d.truth.part ? 'The program is right.' : 'The program is wrong here.'}</p>
              </div>
            ) : <p className="text-sm">Not sure, so a person must look. {d.why}</p>)}
          </Section>
          <Section title="Try another">
            <div className="space-y-3">
              <button className="btn-primary w-full" onClick={() => setAsk((a) => ({ ...a, seed: Math.floor(Math.random() * 1e9), kind: null, defect: null, size: null }))}><Shuffle size={15} aria-hidden /> Random part and defect</button>
              <label className="block text-sm">Part<select className="input mt-1" value={ask.kind ?? ''} onChange={(e) => setAsk((a) => ({ ...a, kind: e.target.value || null }))}><option value="">Any</option>{meta.parts.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
              <label className="block text-sm">Defect<select className="input mt-1" value={ask.defect ?? ''} onChange={(e) => setAsk((a) => ({ ...a, defect: e.target.value || null, size: null }))}><option value="">Any</option>{kinds.map((k) => <option key={k} value={k}>{meta.kinds[k]}</option>)}</select></label>
              {ask.defect && ask.defect !== 'good' && <Slider label="Defect size" value={ask.size ?? Math.round(d?.truth.size ?? 20)} min={2} max={ask.defect === 'dent' ? 20 : 70} unit=" mm" onChange={(v) => setAsk((a) => ({ ...a, size: v }))} />}
              <Slider label="Camera noise" value={ask.noise} min={0} max={5} step={0.5} unit=" mm" onChange={(v) => setAsk((a) => ({ ...a, noise: v }))} hint="1 mm was used in the test below." />
            </div>
          </Section>
        </div>
      </div>
      <div className="grid gap-5 lg:grid-cols-2 mt-5">
        <Section title={`Test on ${e.scenes.toLocaleString()} new pictures`} note={`Limits were set on other pictures. The right product was named in ${(e.scenes - e.wrong_part).toLocaleString()} of ${e.scenes.toLocaleString()}. Place was within ${e.place[1]} mm in 95% of them, and ${e.place[2]} mm at worst.`}>
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Test results">
            <table className="w-full min-w-[480px]">
              <thead><tr className="border-b border-line"><th className="th" scope="col">Truth</th>{kinds.map((k) => <th key={k} className="th text-right" scope="col">{meta.kinds[k]}</th>)}</tr></thead>
              <tbody>{kinds.map((k) => <tr key={k} className="border-b border-line/60"><th scope="row" className="td text-left font-medium">{meta.kinds[k]}</th>{kinds.map((j) => <td key={j} className={`td text-right ${j === k ? 'bg-good-soft font-semibold' : e.table[k][j] ? 'bg-warn-soft' : 'text-ink-soft'}`}>{e.table[k][j]}</td>)}</tr>)}</tbody>
            </table>
          </div>
          <p className="text-sm mt-3">{goods - good.good} of {goods} good parts were rejected. Missed defects were nearly all small ones, as the chart shows.</p>
        </Section>
        <Section title="Share of defects caught, by size" action={<select aria-label="Defect in the chart" className="input w-auto" value={spot} onChange={(x) => setSpot(x.target.value as Kind)}>{Object.keys(e.curve).map((k) => <option key={k} value={k}>{meta.kinds[k as Kind]}</option>)}</select>}>
          <div className="h-64" role="img" aria-label={`Share of ${meta.kinds[spot]} defects caught by size`}>
            <ResponsiveContainer><LineChart data={e.curve[spot].map((b) => ({ ...b, mid: (b.low + b.high) / 2, share: 100 * b.caught }))} margin={{ left: 0, right: 16, top: 8, bottom: 16 }}>
              <CartesianGrid vertical={false} stroke="#e8eaec" /><XAxis dataKey="mid" type="number" domain={[0, 'dataMax + 2']} {...axis} tickFormatter={(v) => Number(v).toFixed(0)} label={{ value: 'Defect size, mm', position: 'insideBottom', offset: -8, fontSize: 11 }} /><YAxis {...axis} width={44} unit="%" domain={[0, 100]} />
              <Tooltip {...tip} labelFormatter={(_, p) => (p[0] ? `${p[0].payload.low} to ${p[0].payload.high} mm, ${p[0].payload.n} parts` : '')} formatter={(v) => [pct(Number(v) / 100), 'Caught']} />
              <Line dataKey="share" stroke="#a93c0c" strokeWidth={2} dot={{ r: 4, fill: '#a93c0c', stroke: '#fff', strokeWidth: 1.5 }} isAnimationActive={false} />
            </LineChart></ResponsiveContainer>
          </div>
        </Section>
      </div>
    </>
  )
}
