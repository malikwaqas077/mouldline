import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'
import type { Meta, MethodId, PaintAsk, Uploaded } from '../api/types'
import { PaintView } from '../components/PaintView'
import { axis, Chip, ErrorBox, Key, PageHead, Section, Slider, Spinner, Stat, tip } from '../components/ui'
import { pct, useMeta, useSettled } from '../lib/hooks'

export const TONE: Record<MethodId, string> = { one: '#6b7480', pass: '#2f6fb0', best: '#a93c0c' }
const START: PaintAsk = { part: 'foot', flow: 4, angle: 32, low: 40, high: 120, fastest: 0.6, spacing: 55, turn: 0, shift: 0 }

export function PaintPage() {
  const meta = useMeta()
  if (!meta.data) return meta.error ? <ErrorBox error={meta.error} /> : <Spinner />
  return <Inner meta={meta.data} />
}
function Inner({ meta }: { meta: Meta }) {
  const [ask, setAsk] = useState(START)
  const [method, setMethod] = useState<MethodId>('best')
  const [mine, setMine] = useState<Uploaded | null>(null)
  const file = useRef<HTMLInputElement>(null)
  const settled = useSettled(ask)
  const run = useQuery({ queryKey: ['paint', settled], queryFn: () => api.paint(settled), placeholderData: keepPreviousData, staleTime: Infinity })
  const sweep = useQuery({ queryKey: ['sweep', settled], queryFn: () => api.sweep(settled), enabled: run.isSuccess && !run.isPlaceholderData, placeholderData: keepPreviousData, staleTime: Infinity })
  const upload = useMutation({ mutationFn: api.upload, onSuccess: (u) => { setMine(u); setAsk((a) => ({ ...a, part: u.id })) } })
  const set = (k: keyof PaintAsk) => (v: number) => setAsk((a) => ({ ...a, [k]: v }))
  const d = run.isError ? undefined : run.data
  const m = d?.methods.find((x) => x.id === method), base = d?.methods[0], pass = d?.methods[1], best = d?.methods[2]
  const less = (a: number, b: number) => Math.round(100 * (1 - a / b))
  const parts = [...meta.parts.map((p) => ({ id: p.id, name: p.name, box: p.box })), ...(mine ? [{ id: mine.id, name: 'Your part', box: mine.box }] : [])]
  return (
    <>
      <PageHead title="Paint a part with less paint">
        A robot sprays each part to a set film thickness. The program works out how fast the gun should move at every point, then plays the job on a simulated arm with real speed and torque limits and measures the film it leaves.
      </PageHead>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Section title="Paint cell" action={run.isFetching ? <Chip tone="brand">Working it out</Chip> : undefined}>
          <div className="flex flex-wrap gap-2 mb-3" role="group" aria-label="Part">
            {parts.map((p) => <button key={p.id} aria-pressed={ask.part === p.id} onClick={() => setAsk((a) => ({ ...a, part: p.id }))} className={ask.part === p.id ? 'btn-primary' : 'btn-ghost'}>{p.name}</button>)}
            <button className="btn-ghost" onClick={() => file.current?.click()} disabled={upload.isPending}><Upload size={15} aria-hidden /> {upload.isPending ? 'Loading' : 'Load an STL'}</button>
            <input ref={file} type="file" accept=".stl" className="hidden" aria-label="STL file" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = '' }} />
          </div>
          <ErrorBox error={upload.error} /><ErrorBox error={run.error} />
          {d && m ? <PaintView data={d} method={m} meta={meta} /> : run.isError ? null : <Spinner label="Planning the job. A new part takes about ten seconds." />}
        </Section>
        <div className="space-y-5">
          <Section title="How the gun speed is set">
            <div className="space-y-2" role="group" aria-label="Method">
              {d?.methods.map((x) => (
                <button key={x.id} aria-pressed={method === x.id} onClick={() => setMethod(x.id)} className={`w-full text-left rounded-md border px-3 py-2 cursor-pointer focus-visible:outline-2 focus-visible:outline-brand ${method === x.id ? 'border-brand bg-brand-soft' : 'border-line hover:bg-panel'}`}>
                  <span className="flex items-baseline gap-2 text-sm"><span className="h-2.5 w-2.5 rounded-sm shrink-0" style={{ background: TONE[x.id] }} aria-hidden />{x.name}<span className="ml-auto font-semibold whitespace-nowrap">{x.paint_ml.toFixed(0)} ml</span></span>
                </button>
              ))}
            </div>
            {best && base && pass && (
              <p className="text-sm mt-3">
                Planning the speed uses <strong>{less(best.paint_ml, base.paint_ml)}% less paint</strong> than one speed{less(best.paint_ml, pass.paint_ml) >= 4
                  ? `, and ${less(best.paint_ml, pass.paint_ml)}% less than one speed per pass.`
                  : '. One speed per pass does about as well on this part, and it is simpler to teach.'}
              </p>
            )}
          </Section>
          <Section title="Settings">
            <div className="space-y-3">
              <Slider label="Paint flow" value={ask.flow} min={1} max={10} step={0.5} unit=" ml/s" onChange={set('flow')} />
              <Slider label="Thinnest film allowed" value={ask.low} min={20} max={80} step={5} unit=" µm" onChange={set('low')} hint="Dry film. Your paint's data sheet gives the figure." />
              <Slider label="Thickest film allowed" value={ask.high} min={100} max={250} step={5} unit=" µm" onChange={set('high')} />
              <Slider label="Gap between passes" value={ask.spacing} min={30} max={90} step={5} unit=" mm" onChange={set('spacing')} />
              <Slider label="Part turned on the belt" value={ask.turn} min={-15} max={15} unit="°" onChange={set('turn')} />
              <Slider label="Part shifted along the belt" value={ask.shift} min={-40} max={40} step={5} unit=" mm" onChange={set('shift')} />
              <button className="btn-ghost w-full" onClick={() => setAsk({ ...START, part: ask.part })}>Back to the start settings</button>
            </div>
          </Section>
        </div>
      </div>
      {d?.blind && best && (
        <Section title="Why the camera matters" className="mt-5">
          <p className="text-sm max-w-prose">The part lies {d.turn}° turned and {d.shift} mm along. With the camera, the robot moves its path to match and {pct(best.simulated.covered)} of the surface gets enough paint. Without it, the robot paints where it was taught and only <strong>{pct(d.blind.covered)}</strong> does.</p>
        </Section>
      )}
      {d && m && (
        <>
          <Section title="Results from the simulated arm" className="mt-5" note="The film is worked out again from where the nozzle really went, not from the plan.">
            <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Results table">
              <table className="w-full min-w-[760px]">
                <thead><tr className="border-b border-line">{['Method', 'Paint used', 'Cycle time', 'Thick enough', 'Too thick', 'Average film', 'Lands on the part', 'Largest path error'].map((h) => <th key={h} className="th" scope="col">{h}</th>)}</tr></thead>
                <tbody>{d.methods.map((x) => (
                  <tr key={x.id} className={`border-b border-line/60 ${x.id === method ? 'bg-brand-soft/60' : ''}`}>
                    <th scope="row" className="td text-left font-medium">{x.name}</th><td className="td">{x.paint_ml.toFixed(0)} ml</td><td className="td">{x.cycle.toFixed(1)} s</td><td className="td">{pct(x.simulated.covered, 1)}</td>
                    <td className="td">{pct(x.simulated.over, 1)}</td><td className="td">{x.simulated.mean.toFixed(0)} µm</td><td className="td">{pct(x.on_part)}</td><td className="td">{x.error_mm.toFixed(1)} mm</td>
                  </tr>))}</tbody>
              </table>
            </div>
            {m.simulated.over > 0.05 && <p className="text-sm text-ink-soft mt-3 max-w-prose">{pct(m.simulated.over)} of the surface is above the thickest film. A lower paint flow or a wider gap between passes usually brings that down.</p>}
          </Section>
          <div className="grid gap-5 md:grid-cols-2 mt-5">
            <Section title="Film thickness over the surface" note="Share of the visible surface at each thickness, for all three methods.">
              <Key items={d.methods.map((x) => ({ colour: TONE[x.id], label: x.name }))} />
              <div className="h-64" role="img" aria-label="Film thickness distribution for the three methods">
                <ResponsiveContainer><LineChart data={m.hist.map((_, i) => ({ um: i * 10 + 5, ...Object.fromEntries(d.methods.map((x) => [x.id, (100 * x.hist[i]) / x.hist.reduce((a, b) => a + b, 0)])) }))} margin={{ left: 0, right: 12, top: 18, bottom: 16 }}>
                  <CartesianGrid vertical={false} stroke="#e8eaec" /><XAxis dataKey="um" type="number" domain={[0, 250]} {...axis} label={{ value: 'Dry film, µm', position: 'insideBottom', offset: -8, fontSize: 11 }} /><YAxis {...axis} width={38} unit="%" />
                  <Tooltip {...tip} labelFormatter={(v) => `${Number(v) - 5} to ${Number(v) + 5} µm`} formatter={(v, n) => [`${Number(v).toFixed(1)}%`, meta.methods[n as MethodId]]} />
                  <ReferenceLine x={d.limits.low} stroke="#1c1f24" strokeDasharray="4 3" label={{ value: 'least', position: 'top', fontSize: 11 }} /><ReferenceLine x={d.limits.high} stroke="#1c1f24" strokeDasharray="4 3" label={{ value: 'most', position: 'top', fontSize: 11 }} />
                  {d.methods.map((x) => <Line key={x.id} dataKey={x.id} stroke={TONE[x.id]} strokeWidth={2} dot={false} isAnimationActive={false} />)}
                </LineChart></ResponsiveContainer>
              </div>
            </Section>
            <Section title="Paint used, in ml, against time" note="Each point is one paint flow, from 2 to 8 ml/s. A higher flow is faster, but the arm cannot always move quickly enough to use it well.">
              {sweep.data ? <>
                <Key items={d.methods.map((x) => ({ colour: TONE[x.id], label: x.name }))} />
                <div className="h-64" role="img" aria-label="Paint used against cycle time at several flows">
                  <ResponsiveContainer><LineChart margin={{ left: 0, right: 12, top: 8, bottom: 16 }}>
                    <CartesianGrid stroke="#e8eaec" /><XAxis dataKey="cycle" type="number" allowDuplicatedCategory={false} domain={['dataMin - 2', 'dataMax + 2']} {...axis} tickFormatter={(v) => Number(v).toFixed(0)} label={{ value: 'Cycle time, seconds', position: 'insideBottom', offset: -8, fontSize: 11 }} />
                    <YAxis {...axis} width={40} domain={[0, 'auto']} />
                    <Tooltip {...tip} labelFormatter={(v) => `${Number(v).toFixed(1)} s`} formatter={(v, n, p) => [`${Number(v).toFixed(0)} ml at ${p.payload.flow} ml/s`, n]} />
                    {d.methods.map((x) => <Line key={x.id} name={x.name} data={sweep.data!.rows.filter((r) => r.method === x.id)} dataKey="paint_ml" stroke={TONE[x.id]} strokeWidth={2} dot={{ r: 4, fill: TONE[x.id], stroke: '#fff', strokeWidth: 1.5 }} isAnimationActive={false} />)}
                  </LineChart></ResponsiveContainer>
                </div></> : <Spinner label="Trying other flows" />}
            </Section>
            <Section title="Gun speed along the path, in m/s" note="Slow where the shape turns away from the gun, quick where passes overlap.">
              <div className="h-56" role="img" aria-label="Gun speed along the path for the chosen method">
                <ResponsiveContainer><LineChart data={m.speed.map((v, i) => ({ at: i * 0.02, v }))} margin={{ left: 0, right: 12, top: 8, bottom: 16 }}>
                  <CartesianGrid vertical={false} stroke="#e8eaec" /><XAxis dataKey="at" type="number" domain={[0, 'dataMax']} {...axis} tickFormatter={(v) => Number(v).toFixed(0)} label={{ value: 'Metres along the path', position: 'insideBottom', offset: -8, fontSize: 11 }} /><YAxis {...axis} width={40} domain={[0, 'auto']} />
                  <Tooltip {...tip} labelFormatter={(v) => `${Number(v).toFixed(2)} m along`} formatter={(v) => [`${Number(v).toFixed(2)} m/s`, 'Speed']} /><Line dataKey="v" stroke={TONE[m.id]} strokeWidth={2} dot={false} isAnimationActive={false} />
                </LineChart></ResponsiveContainer>
              </div>
            </Section>
            <Section title="How hard the arm works" note="Highest torque and speed at each joint in the simulation, as a share of the UR10e's limits.">
              <Key items={[{ colour: '#a93c0c', label: 'Torque', kind: 'box' }, { colour: '#8fa0b1', label: 'Speed', kind: 'box' }]} />
              <div className="h-52" role="img" aria-label="Joint torque and speed as a share of the limits">
                <ResponsiveContainer><BarChart data={m.torque.map((t, i) => ({ j: ['Base', 'Shoulder', 'Elbow', 'Wrist 1', 'Wrist 2', 'Wrist 3'][i], t: 100 * t, s: 100 * m.joint_speed[i] }))} margin={{ left: 0, right: 8, top: 8, bottom: 0 }} barGap={2}>
                  <CartesianGrid vertical={false} stroke="#e8eaec" /><XAxis dataKey="j" {...axis} interval={0} /><YAxis {...axis} width={42} unit="%" domain={[0, 100]} />
                  <Tooltip {...tip} formatter={(v, n) => [`${Number(v).toFixed(0)}%`, n === 't' ? 'Torque' : 'Speed']} /><Bar dataKey="t" fill="#a93c0c" radius={[4, 4, 0, 0]} isAnimationActive={false} /><Bar dataKey="s" fill="#8fa0b1" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                </BarChart></ResponsiveContainer>
              </div>
              <dl className="grid grid-cols-2 gap-3 mt-3"><Stat label="Gun open" value={`${m.gun_time.toFixed(1)} s`} /><Stat label="Clear of the part and belt" value={m.touch ? 'No' : 'Yes'} note={m.touch?.[0]} /></dl>
            </Section>
          </div>
        </>
      )}
    </>
  )
}
