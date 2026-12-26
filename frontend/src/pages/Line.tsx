import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'
import type { LineAsk, Station } from '../api/types'
import { axis, Bars, ErrorBox, Key, PageHead, Section, Slider, Spinner, Stat, tip } from '../components/ui'
import { pct, useSettled } from '../lib/hooks'

const s = (name: string, count: number, seconds: number, spread = 0.15, buffer = 1000, up = 0, down = 0): Station => ({ name, count, seconds, spread, buffer, up, down })
const REST = { moulds: [150, 180, 200, 240], wall: 50, air: 20, goal: 40, h: 10, hours: 8 }
export const CASES: Record<string, { says: string; ask: LineAsk }> = {
  'By hand': { says: 'Two people take off the stem, two spray and one stacks.', ask: { ...REST, stations: [s('Take off stem', 2, 45), s('Paint', 2, 110, 0.25), s('Dry', 60, 1200, 0), s('Stack', 1, 30)] } },
  'Robot, one speed': { says: 'One paint robot at one gun speed, 31 s plus 11 s of belt and camera.', ask: { ...REST, stations: [s('Take off stem', 2, 45), s('Paint robot', 1, 42, 0.02, 20, 240, 8), s('Dry', 60, 1200, 0), s('Stack', 1, 30)] } },
  'Robot, planned speed': { says: 'The same robot with planned gun speeds, 21 s plus 11 s.', ask: { ...REST, stations: [s('Take off stem', 2, 45), s('Paint robot', 1, 32, 0.02, 20, 240, 8), s('Dry', 60, 1200, 0), s('Stack', 1, 30)] } },
  'Two more machines': { says: 'Six moulding machines feeding the planned robot.', ask: { ...REST, moulds: [150, 150, 180, 180, 200, 240], stations: [s('Take off stem', 2, 45), s('Paint robot', 1, 32, 0.02, 20, 240, 8), s('Dry', 60, 1200, 0), s('Stack', 1, 30)] } },
}
export function LinePage() {
  const [name, setName] = useState('Robot, planned speed')
  const [ask, setAsk] = useState(CASES[name].ask)
  const settled = useSettled(ask, 350)
  const q = useQuery({ queryKey: ['line', settled], queryFn: () => api.line(settled), placeholderData: keepPreviousData })
  const d = q.isError ? undefined : q.data
  const put = (i: number, k: 'count' | 'seconds') => (v: number) => { if (Number.isFinite(v)) setAsk((a) => ({ ...a, stations: a.stations.map((x, j) => (j === i ? { ...x, [k]: v } : x)) })) }
  return (
    <>
      <PageHead title="What the whole line makes in a shift">One fast station does not make a fast line. This model plays eight shifts with varying work times and robot stops, and shows where parts wait. The times are my own guesses, to be replaced with measured ones.</PageHead>
      <div className="flex flex-wrap gap-2 mb-2" role="group" aria-label="Case">{Object.keys(CASES).map((k) => <button key={k} aria-pressed={name === k} className={name === k ? 'btn-primary' : 'btn-ghost'} onClick={() => { setName(k); setAsk((a) => ({ ...CASES[k].ask, wall: a.wall, air: a.air, goal: a.goal, h: a.h })) }}>{k}</button>)}</div>
      <p className="text-sm text-ink-soft mb-5">{CASES[name].says}</p>
      <ErrorBox error={q.error} />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-5 min-w-0">
          <Section title="One shift">{d ? <>
            <dl className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-5"><Stat label="Parts made" value={d.made.toFixed(0)} note={`${d.low.toFixed(0)} to ${d.high.toFixed(0)} in most shifts`} /><Stat label="Parts moulded" value={d.supply.toFixed(0)} /><Stat label="Held back by" value={d.slowest} /><Stat label="Parts cooling at once" value={d.racks.toFixed(0)} note="That is the rack space needed" /></dl>
            <h3 className="text-sm font-medium mb-2">Share of time each station is busy</h3>
            <Bars max={1} rows={d.stations.map((x) => ({ label: `${x.name} (${x.count})`, value: x.busy, text: pct(x.busy), note: x.waiting < 0.5 ? '' : `${x.waiting.toFixed(0)} waiting` }))} />
          </> : !q.isError && <Spinner />}</Section>
          <Section title="Cooling after the mould" note="Temperature in the middle and at the surface of a thick PVC part. Paint needs a surface that is no longer hot, and heat from the middle keeps coming.">{d && <>
            <Key items={[{ colour: '#a93c0c', label: 'Middle' }, { colour: '#2f6fb0', label: 'Surface' }]} />
            <div className="h-60" role="img" aria-label="Cooling curve"><ResponsiveContainer><LineChart data={d.curve} margin={{ left: 0, right: 12, top: 8, bottom: 16 }}>
              <CartesianGrid vertical={false} stroke="#e8eaec" /><XAxis dataKey="min" type="number" domain={[0, 'dataMax']} {...axis} tickFormatter={(v) => Number(v).toFixed(0)} label={{ value: 'Minutes out of the mould', position: 'insideBottom', offset: -8, fontSize: 11 }} /><YAxis {...axis} width={44} unit="°C" />
              <Tooltip {...tip} labelFormatter={(v) => `${Number(v).toFixed(0)} min`} formatter={(v, n) => [`${Number(v).toFixed(0)} °C`, n === 'middle' ? 'Middle' : 'Surface']} /><ReferenceLine y={ask.goal} stroke="#1c1f24" strokeDasharray="4 3" />
              <Line dataKey="middle" stroke="#a93c0c" strokeWidth={2} dot={false} isAnimationActive={false} /><Line dataKey="surface" stroke="#2f6fb0" strokeWidth={2} dot={false} isAnimationActive={false} />
            </LineChart></ResponsiveContainer></div>
            <p className="text-sm mt-2">{d.cooled ? <>Cool enough after <strong>{d.cool_min.toFixed(0)} minutes</strong>. </> : 'Still too hot after eight hours. '}{ask.h < 30 ? 'Fans blowing on the racks cut this a good deal. Try moving the air slider.' : 'With this much air, the plastic itself is what slows the cooling.'}</p></>}
          </Section>
        </div>
        <div className="space-y-5">
          <Section title="Stations"><div className="space-y-4">{ask.stations.map((x, i) => (
            <fieldset key={x.name}><legend className="text-sm font-medium">{x.name}</legend><div className="grid grid-cols-2 gap-2 mt-1">
              <label className="text-xs text-ink-soft">Side by side<input type="number" min={1} max={60} className="input" value={x.count} onChange={(e) => put(i, 'count')(Math.min(60, Math.max(1, Math.round(+e.target.value))))} /></label>
              <label className="text-xs text-ink-soft">Seconds a part<input type="number" min={1} max={3600} className="input" value={x.seconds} onChange={(e) => put(i, 'seconds')(Math.min(3600, Math.max(1, +e.target.value)))} /></label></div></fieldset>))}</div></Section>
          <Section title="Cooling"><div className="space-y-3">
            <Slider label="Thickest section" value={ask.wall} min={5} max={100} step={5} unit=" mm" onChange={(v) => setAsk((a) => ({ ...a, wall: v }))} /><Slider label="Air movement" value={ask.h} min={5} max={80} step={5} unit=" W/m²K" onChange={(v) => setAsk((a) => ({ ...a, h: v }))} hint="About 10 in still air, 40 with fans." />
            <Slider label="Cool enough to paint" value={ask.goal} min={30} max={80} step={5} unit=" °C" onChange={(v) => setAsk((a) => ({ ...a, goal: v }))} /></div></Section>
        </div>
      </div>
    </>
  )
}
