import { Pause, Play as PlayIcon, RotateCcw } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import type { Meta, Method, Paint } from '../api/types'
import { BARE, css, Film, OK_HIGH, OK_LOW, shade, THICK, THIN } from '../lib/film'
import { box, robot, stage } from './three'
import { Key } from './ui'

const still = () => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

export function PaintView({ data, method, meta }: { data: Paint; method: Method; meta: Meta }) {
  const el = useRef<HTMLDivElement>(null)
  const live = useRef({ at: 0, going: !still(), speed: 1, method, dirty: true })
  const [going, setGoing] = useState(live.current.going)
  const [speed, setSpeed] = useState(1)
  const [shown, setShown] = useState(0)
  const [broken, setBroken] = useState('')
  const length = (method.trace.on.length - 1) * method.trace.dt
  const { station, plinth, gun_tilt } = meta.robot
  useEffect(() => { live.current.going = going; live.current.speed = speed }, [going, speed])
  useEffect(() => { const s = live.current; s.method = method; s.at = still() ? (method.trace.on.length - 1) * method.trace.dt : 0; s.dirty = true; setShown(s.at) }, [method])
  useEffect(() => {
    if (!el.current) return
    const turn = (data.turn * Math.PI) / 180, shift = data.shift / 1000
    let gone = false, pose: ((a: ArrayLike<number>, at?: number, by?: number) => void) | null = null, last = -1, told = 0, using: Method | null = null
    let film = new Film(data.faces, data.spray, station, turn, shift)
    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.BufferAttribute(Float32Array.from(data.faces, (v) => v * 1e-4), 3))
    const colour = new THREE.BufferAttribute(new Uint8Array(data.faces.length), 3, true)
    geo.setAttribute('color', colour)
    geo.computeVertexNormals()
    const tone = new THREE.Color()
    const cone = new THREE.Mesh(new THREE.ConeGeometry(0.2 * Math.tan((data.spray.angle * Math.PI) / 360), 0.2, 32, 1, true),
      new THREE.MeshBasicMaterial({ color: '#f0762b', transparent: true, opacity: 0.28, side: THREE.DoubleSide, depthWrite: false }))
    let view: ReturnType<typeof stage>
    try {
      view = stage(el.current, [2.35, -1.75, 1.35], [0.48, 0, 0.18], (dt) => {
        const s = live.current, tr = s.method.trace, n = tr.on.length
        if (using !== s.method || s.dirty) { using = s.method; s.dirty = false; last = -1; film = new Film(data.faces, data.spray, station, turn, shift) }
        if (s.going) s.at = Math.min(s.at + dt * s.speed, (n - 1) * tr.dt)
        const k = Math.min(n - 1, Math.round(s.at / tr.dt))
        if (k === last) return
        last = k
        pose?.(tr.q, k * 6, 1e-4)
        const f = film.to(tr, k), c = colour.array as Uint8Array
        for (let i = 0; i < f.length; i++) {
          const [r, g, b] = shade(f[i], data.limits.low, data.limits.high)
          tone.setRGB(r / 255, g / 255, b / 255, THREE.SRGBColorSpace)
          for (let j = 0; j < 3; j++) { c[i * 9 + j * 3] = tone.r * 255; c[i * 9 + j * 3 + 1] = tone.g * 255; c[i * 9 + j * 3 + 2] = tone.b * 255 }
        }
        colour.needsUpdate = true
        cone.visible = !!tr.on[k]
        const p = new THREE.Vector3(tr.nozzle[k * 3], tr.nozzle[k * 3 + 1], tr.nozzle[k * 3 + 2]).multiplyScalar(1e-4), a = new THREE.Vector3(tr.axis[k * 3], tr.axis[k * 3 + 1], tr.axis[k * 3 + 2]).normalize()
        cone.position.copy(p).addScaledVector(a, 0.1)
        cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), a)
        if (Math.abs(s.at - told) > 0.2 || s.at < told) { told = s.at; setShown(s.at) }
      })
    } catch { setBroken('This browser cannot show 3D. The figures beside and below still work.'); return }
    const part = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.55, flatShading: true }))
    part.position.set(station[0], station[1] + shift, station[2] + 0.001)
    part.rotation.z = turn
    part.castShadow = part.receiveShadow = true
    view.scene.add(part, cone)
    view.scene.add(box(0.72, 3.2, 0.06, '#4a5058', station[0], 0, -0.03), box(0.05, 3.2, 0.12, '#aeb4bb', station[0] - 0.385, 0, -0.04), box(0.05, 3.2, 0.12, '#aeb4bb', station[0] + 0.385, 0, -0.04))
    view.scene.add(box(0.3, 0.3, plinth + 0.75, '#6d747d', 0, 0, (plinth - 0.75) / 2 - 0.003), box(8, 8, 0.02, '#c5cad0', 0.5, 0, -0.76))
    for (const y of [-1.1, 1.1]) view.scene.add(box(0.06, 0.06, 0.65, '#8b929b', station[0] - 0.3, y, -0.42), box(0.06, 0.06, 0.65, '#8b929b', station[0] + 0.3, y, -0.42))
    robot(plinth, gun_tilt).then((r) => { if (!gone) { view.scene.add(r.root); pose = r.pose; last = -1 } }).catch(() => setBroken('The robot model did not load. Please reload the page.'))
    return () => { gone = true; view.stop() }
  }, [data, station, plinth, gun_tilt])
  return (
    <div>
      {broken ? <p className="text-sm text-ink-soft p-6 bg-panel rounded-md">{broken}</p>
        : <div ref={el} role="img" aria-label="3D view of the robot painting the part. Drag to turn it." className="w-full aspect-[4/3] md:aspect-[16/10] rounded-md overflow-hidden border border-line cursor-grab touch-pan-y" />}
      <div className="flex flex-wrap items-center gap-3 mt-2 text-sm">
        <button className="btn-ghost" onClick={() => { if (shown >= length - 0.05) { live.current.at = 0; setShown(0); setGoing(true) } else setGoing(!going) }}>
          {shown >= length - 0.05 ? <><RotateCcw size={15} aria-hidden /> Replay</> : going ? <><Pause size={15} aria-hidden /> Pause</> : <><PlayIcon size={15} aria-hidden /> Play</>}
        </button>
        <input type="range" aria-label="Time in the paint cycle" className="flex-1 min-w-32 accent-brand" min={0} max={length} step={0.1} value={shown} onChange={(e) => { live.current.at = +e.target.value; setShown(+e.target.value) }} />
        <span className="w-24 text-right text-ink-soft">{shown.toFixed(1)} of {length.toFixed(1)} s</span>
        <label className="flex items-center gap-1.5">Speed<select className="input w-auto" value={speed} onChange={(e) => setSpeed(+e.target.value)}>{[0.5, 1, 2, 4].map((x) => <option key={x} value={x}>{x}×</option>)}</select></label>
      </div>
      <div className="mt-2"><Key items={[{ colour: css(BARE), label: 'Bare', kind: 'box' }, { colour: css(THIN), label: `Too thin (under ${data.limits.low} µm)`, kind: 'box' }, { colour: css(OK_LOW), label: 'Thin side of the limits', kind: 'box' }, { colour: css(OK_HIGH), label: 'Thick side of the limits', kind: 'box' }, { colour: css(THICK), label: `Too thick (over ${data.limits.high} µm)`, kind: 'box' }]} /></div>
    </div>
  )
}
