import type * as T from './types'

async function send<R>(path: string, body?: unknown): Promise<R> {
  const form = body instanceof FormData
  const r = await fetch(`api/${path}`, body === undefined ? {} : { method: 'POST', headers: form ? {} : { 'Content-Type': 'application/json' }, body: form ? body : JSON.stringify(body) })
  if (!r.ok) {
    const d = (await r.json().catch(() => null))?.detail
    throw new Error(typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => `${x.loc?.at(-1)}: ${x.msg}`).join('. ') : `Request failed (${r.status})`)
  }
  return r.json()
}

export const api = {
  meta: () => send<T.Meta>('meta'),
  paint: (a: T.PaintAsk) => send<T.Paint>('paint', a),
  sweep: (a: T.PaintAsk) => send<T.Sweep>('sweep', a),
  upload: (f: File) => { const d = new FormData(); d.append('file', f); return send<T.Uploaded>('upload', d) },
  look: (a: { seed: number; kind: string | null; defect: string | null; size: number | null; noise: number }) => send<T.Look>('vision', a),
  cell: (a: { seconds: number; kind: string; paint_time: number; bad_share: number; seed: number; faults: T.FaultAsk[]; source: string | null }) => send<T.CellRun>('cell', a),
  check: (source: string) => send<T.Check>('check', { source }),
  pallet: (a: { length: number; width: number; height: number; mass: number; max_height: number; max_mass: number }) => send<T.Pallet>('pallet', a),
  line: (a: T.LineAsk) => send<T.LineOut>('line', a),
}
