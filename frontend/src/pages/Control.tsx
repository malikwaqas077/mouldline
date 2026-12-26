import { useMutation } from '@tanstack/react-query'
import clsx from 'clsx'
import { CheckCircle2, Pause, Play as PlayIcon, X, XCircle } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api/client'
import type { CellRun, FaultAsk, Meta } from '../api/types'
import { Chip, ErrorBox, Good, PageHead, Section, Slider, Spinner } from '../components/ui'
import { useMeta } from '../lib/hooks'

const LAMP = ['#c3c8ce', '#1f8a55', '#e0a100', '#c62f25'], LAMPS = ['Off', 'Green', 'Amber', 'Red']
/** Ready-made edits. Each breaks a rule, so a visitor can see the checker find it. */
export const EDITS: { name: string; says: string; swap: [string, string][] }[] = [
  { name: 'Drop one guard check', says: 'The alarm no longer looks at the guard door. Two other lines still do, so no rule breaks.', swap: [['ELSIF NOT GuardOk THEN Alarm := 2;', '(* guard check removed *)']] },
  { name: 'Drop every guard check', says: 'Now nothing in the program looks at the guard door.', swap: [['ELSIF NOT GuardOk THEN Alarm := 2;', '(* guard check removed *)'], ['OR NOT GuardOk;', ';'], ['AND EStopOk AND GuardOk;', 'AND EStopOk;']] },
  { name: 'Ignore the camera', says: 'Every part is treated as good.', swap: [['PartOk := VisionGood;', 'PartOk := TRUE;']] },
  { name: 'Reset by itself', says: 'The alarm clears without anyone pressing reset.', swap: [['IF ResetEdge.Q AND EStopOk', 'IF EStopOk']] },
]

function Cell({ run, k, meta }: { run: CellRun; k: number; meta: Meta }) {
  const f = run.frames[k], out = Object.fromEntries(run.outputs.map((n, i) => [n, f.out[i]])), io = Object.fromEntries(run.inputs.map((n, i) => [n, f.io[i]]))
  const x = (m: number) => 60 + m * 130, painted = f.part?.[2] ?? 0, a = out.RobotGo ? Math.sin(f.robot * 40) * 26 : 0
  return (
    <svg viewBox="0 0 780 300" className="w-full rounded-md border border-line bg-white" role="img" aria-label={`Cell at ${f.t.toFixed(0)} seconds: ${meta.states[out.State] ?? out.State}`}>
      <rect x="290" y="26" width="320" height="214" rx="6" fill={io.EStopOk && io.GuardOk ? '#f0f4f1' : '#fde9e7'} stroke={io.GuardOk ? '#7f8a95' : '#c62f25'} strokeWidth="2.5" strokeDasharray={io.GuardOk ? undefined : '10 8'} />
      <text x="302" y="46" fontSize="13" fill="#525962">Guarded booth{io.GuardOk ? '' : ', door open'}</text>
      <rect x="40" y="176" width="700" height="44" rx="5" fill="#4a5058" />
      {Array.from({ length: 24 }, (_, i) => { const s = out.Belt ? (f.t * 65) % 29 : 0; return <line key={i} x1={48 + i * 29 + s} x2={48 + i * 29 + s} y1="180" y2="216" stroke="#5f666f" strokeWidth="2" /> })}
      <g><rect x={x(1) - 20} y="96" width="40" height="24" rx="4" fill="#23262b" /><circle cx={x(1)} cy="120" r="7" fill={out.Camera ? '#5fb4e8' : '#7f8a95'} />{!!out.Camera && <path d={`M${x(1)} 124 L${x(1) - 40} 182 h80 Z`} fill="#5fb4e8" opacity=".3" />}<text x={x(1)} y="88" fontSize="13" textAnchor="middle" fill="#525962">Camera</text></g>
      <g><circle cx={x(3)} cy="84" r="20" fill="#565c64" /><line x1={x(3)} y1="84" x2={x(3) + a} y2="146" stroke="#8b929b" strokeWidth="13" strokeLinecap="round" /><circle cx={x(3) + a} cy="146" r="8" fill="#f0762b" />{!!out.GunPower && <path d={`M${x(3) + a} 152 l-14 30 h28 Z`} fill="#f0762b" opacity=".55" />}<text x={x(3) + 30} y="80" fontSize="13" fill="#525962">Robot{io.RobotFault ? ', fault' : ''}</text></g>
      <g><circle cx="575" cy="70" r="16" fill="none" stroke="#7f8a95" strokeWidth="2" /><g transform={`rotate(${out.Fan ? f.t * 400 : 0} 575 70)`}><path d="M575 70 l0 -13 M575 70 l11 7 M575 70 l-11 7" stroke={io.ExtractOk ? '#1f8a55' : '#c62f25'} strokeWidth="5" strokeLinecap="round" /></g><text x="575" y="104" fontSize="13" textAnchor="middle" fill="#525962">Booth fan</text></g>
      {[1, 3, 5].map((p, i) => <g key={p}><circle cx={x(p)} cy="232" r="6" fill={io[['PartAtCamera', 'PartAtGun', 'PartAtExit'][i]] ? '#f0762b' : '#c3c8ce'} /><text x={x(p)} y="256" fontSize="13" textAnchor="middle" fill="#525962">{['Camera sensor', 'Gun sensor', 'Exit sensor'][i]}</text></g>)}
      {f.part && <g transform={`translate(${x(f.part[1])} 198)`}><rect x="-30" y="-14" width="60" height="28" rx="4" fill="#9aa2ab" /><rect x="-30" y="-14" width={60 * Math.min(1, painted)} height="28" rx="4" fill="#f0762b" /><text y="5" fontSize="13" textAnchor="middle" fill="#1c1f24" fontWeight="600">{f.part[0]}</text></g>}
      <g><rect x="700" y="96" width="14" height="80" fill="#8b929b" /><circle cx="707" cy="84" r="15" fill={LAMP[out.Lamp] ?? '#c3c8ce'} stroke="#23262b" strokeWidth="1.5" /><text x="707" y="58" fontSize="13" textAnchor="middle" fill="#525962">{LAMPS[out.Lamp] ?? '?'}</text></g>
      <text x="40" y="286" fontSize="14" fill="#1c1f24" fontWeight="600">{meta.states[out.State] ?? `State ${out.State}`}{out.Alarm ? `: ${meta.alarms[out.Alarm] ?? out.Alarm}` : ''}</text>
      <text x="740" y="286" fontSize="14" textAnchor="end" fill="#1c1f24">Painted {out.Good}, rejected {out.Bad}</text>
    </svg>
  )
}

export function ControlPage() {
  const meta = useMeta()
  if (!meta.data) return meta.error ? <ErrorBox error={meta.error} /> : <Spinner />
  return <Inner meta={meta.data} />
}
function Inner({ meta }: { meta: Meta }) {
  const [faults, setFaults] = useState<FaultAsk[]>([{ at: 45, length: 10, what: 'guard' }])
  const [next, setNext] = useState('estop')
  const [when, setWhen] = useState(80)
  const [bad, setBad] = useState(0.3)
  const [source, setSource] = useState(meta.source)
  const [at, setAt] = useState(0)
  const [going, setGoing] = useState(false)
  const run = useMutation({ mutationFn: () => api.cell({ seconds: 180, kind: 'foot', paint_time: 21, bad_share: bad, seed: 8, faults, source: source === meta.source ? null : source }), onSuccess: () => { setAt(0); setGoing(!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) } })
  const check = useMutation({ mutationFn: api.check })
  const started = useRef(false)
  useEffect(() => { if (!started.current) { started.current = true; run.mutate() } }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const d = run.data, end = d?.frames.at(-1)?.t ?? 0
  useEffect(() => {
    if (!going || !d) return
    let id = 0, last = performance.now()
    const loop = (now: number) => { const dt = Math.min(0.1, (now - last) / 1000); last = now; setAt((t) => Math.min(end, t + dt * 4)); id = requestAnimationFrame(loop) }
    id = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(id)
  }, [going, d, end])
  useEffect(() => { if (d && at >= end) setGoing(false) }, [at, end, d])
  const k = useMemo(() => { if (!d) return 0; let lo = 0, hi = d.frames.length - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (d.frames[m].t <= at) lo = m; else hi = m - 1 } return lo }, [d, at])
  const log = useRef<HTMLOListElement>(null)
  const current = d ? d.events.reduce((a, e, i) => (e.t <= at ? i : a), -1) : -1
  useEffect(() => { const o = log.current, li = o?.children[current] as HTMLElement | undefined; if (o && li) o.scrollTop = li.offsetTop - o.clientHeight / 2 }, [current])
  const edit = (swap: [string, string][]) => { setSource(swap.reduce((s, [a, b]) => s.replace(a, b), meta.source)); check.reset() }
  return (
    <>
      <PageHead title="Run the cell from a PLC program">The cell is driven by a program in Structured Text, one of the standard PLC languages. It runs scan by scan every 50 ms against a simulated belt, sensors, camera and robot. Break something and watch it stop and recover, or change the program itself.</PageHead>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Section title="Cell">
          <ErrorBox error={run.error} />
          {d ? <>
            <Cell run={d} k={k} meta={meta} />
            <div className="flex flex-wrap items-center gap-3 mt-2 text-sm">
              <button className="btn-ghost" onClick={() => { if (at >= end) setAt(0); setGoing(!going) }}>{going ? <Pause size={15} aria-hidden /> : <PlayIcon size={15} aria-hidden />} {going ? 'Pause' : 'Play'}</button>
              <input type="range" aria-label="Time in the run" className="flex-1 min-w-32 accent-brand" min={0} max={end} step={0.1} value={at} onChange={(e) => setAt(+e.target.value)} /><span className="w-24 text-right text-ink-soft">{at.toFixed(0)} of {end.toFixed(0)} s</span>
            </div>
            <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2 mt-4">
              {([['Inputs', d.inputs, d.frames[k].io], ['Outputs', d.outputs, d.frames[k].out]] as const).map(([t, names, values]) => (
                <div key={t}><h3 className="text-sm font-medium mb-1.5">{t}</h3><ul className="flex flex-wrap gap-1.5">{names.map((n, i) => <li key={n} className={clsx('rounded px-1.5 py-0.5 text-xs font-mono border', values[i] ? 'bg-brand-soft border-brand/40 text-brand' : 'bg-white border-line text-ink-soft')}>{n} {values[i]}</li>)}</ul></div>
              ))}
            </div>
          </> : run.isPending && <Spinner label="Running three minutes of cell time" />}
        </Section>
        <div className="space-y-5">
          <Section title="Cause trouble">
            <ul className="space-y-1.5 mb-3">{faults.map((f, i) => <li key={i} className="flex items-center gap-2 text-sm"><span>{meta.faults[f.what]} at {f.at} s</span><button aria-label={`Remove ${meta.faults[f.what]}`} className="ml-auto text-ink-soft hover:text-danger cursor-pointer" onClick={() => setFaults(faults.filter((_, j) => j !== i))}><X size={15} /></button></li>)}{!faults.length && <li className="text-sm text-ink-soft">No faults. A normal shift.</li>}</ul>
            <label className="block text-sm">Fault<select className="input mt-1" value={next} onChange={(e) => setNext(e.target.value)}>{Object.entries(meta.faults).map(([a, b]) => <option key={a} value={a}>{b}</option>)}</select></label>
            <div className="mt-2"><Slider label="At" value={when} min={0} max={170} step={5} unit=" s" onChange={setWhen} /></div>
            <button className="btn-ghost w-full mt-2" disabled={faults.length >= 8} onClick={() => setFaults([...faults, { at: when, length: 10, what: next }].sort((a, b) => a.at - b.at))}>Add this fault</button>
            <div className="mt-4"><Slider label="Parts with a defect" value={Math.round(bad * 100)} min={0} max={100} step={10} unit="%" onChange={(v) => setBad(v / 100)} /></div>
            <button className="btn-primary w-full mt-3" disabled={run.isPending} onClick={() => run.mutate()}>{run.isPending ? 'Running' : 'Run the cell'}</button>
          </Section>
          <Section title="What happened">
            <ol ref={log} className="relative max-h-72 overflow-y-auto text-sm space-y-1" tabIndex={0} aria-label="Event log">{d?.events.map((e, i) => <li key={i} className={clsx('flex gap-2 rounded px-1.5 py-0.5', i === current && 'bg-brand-soft', e.t > at && 'text-ink-soft')}><span className="w-12 shrink-0 text-right">{e.t.toFixed(1)}</span><span className={e.state === 9 ? 'text-danger font-medium' : ''}>{e.text}</span></li>)}</ol>
          </Section>
        </div>
      </div>
      <div className="grid gap-5 lg:grid-cols-2 mt-5">
        <Section title="The program" note="Edit it, then run the cell above or check the rules. It also compiles with MATIEC, a separate PLC compiler, and gave the same outputs there on 200,000 scans." action={source !== meta.source ? <button className="btn-ghost" onClick={() => { setSource(meta.source); check.reset() }}>Undo all changes</button> : undefined}>
          <textarea aria-label="Structured Text program" spellCheck={false} className="w-full h-[520px] font-mono text-[12.5px] leading-5 rounded-md border border-line bg-[#fbfbfc] p-3 whitespace-pre overflow-auto focus-visible:outline-2 focus-visible:outline-brand" value={source} onChange={(e) => { setSource(e.target.value); check.reset() }} />
        </Section>
        <Section title="Does it keep the rules?" note="Eight rules the program must never break, tried against 17 minutes of random inputs. This can find a mistake. It cannot prove there is none.">
          <div className="flex flex-wrap gap-2 mb-3">{EDITS.map((e) => <button key={e.name} className="btn-ghost" title={e.says} onClick={() => { edit(e.swap); check.mutate(e.swap.reduce((s, [a, b]) => s.replace(a, b), meta.source)) }}>{e.name}</button>)}</div>
          <button className="btn-primary mb-3" disabled={check.isPending} onClick={() => check.mutate(source)}>{check.isPending ? 'Checking' : 'Check the program as it stands'}</button>
          <ErrorBox error={check.error} />
          {EDITS.map((e) => source === e.swap.reduce((s, [a, b]) => s.replace(a, b), meta.source) && <p key={e.name} className="text-sm mb-3">{e.says}</p>)}
          {check.data && !check.data.rules.some((r) => r.broken) && <Good>No rule was broken in {check.data.scans.toLocaleString()} scans.</Good>}
          <ul className="mt-3 space-y-2 text-sm">
            {(check.data?.rules ?? Object.entries(meta.rules).map(([id, text]) => ({ id, text, broken: null }))).map((r) => (
              <li key={r.id} className="flex gap-2 items-start">
                {check.data ? (r.broken ? <XCircle size={17} className="text-danger mt-0.5 shrink-0" aria-label="Broken" /> : <CheckCircle2 size={17} className="text-good mt-0.5 shrink-0" aria-label="Kept" />) : <span className="h-[17px] w-[17px] rounded-full border border-line mt-0.5 shrink-0" aria-hidden />}
                <div><span>{r.text}</span>{r.broken && <div className="text-xs text-danger mt-0.5">Broken after {r.broken.t.toFixed(1)} s, with {Object.entries(r.broken.outputs).filter(([n, v]) => v === true && n !== 'Fan').map(([n]) => n).join(' and ') || 'the state'} {Object.values(r.broken.outputs).some((v) => v === true) ? 'on' : 'changed'}.</div>}</div>
              </li>
            ))}
          </ul>
          <p className="text-sm mt-4"><Chip tone="warn">Not a safety system</Chip> <span className="text-ink-soft">On a real cell the emergency stop and guard doors go to a safety-rated controller that removes power by itself. This program only reports their state and restarts in order.</span></p>
        </Section>
      </div>
    </>
  )
}
