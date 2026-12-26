export type Score = { covered: number; over: number; mean: number; p5: number; p95: number; spread: number }
export type MethodId = 'one' | 'pass' | 'best'
export type Trace = { dt: number; q: number[]; on: number[]; nozzle: number[]; axis: number[] }
export type Method = {
  id: MethodId; name: string; gun_time: number; cycle: number; paint_ml: number; on_part: number; planned: Score; simulated: Score; error_mm: number
  torque: number[]; joint_speed: number[]; touch: string[] | null; speed: number[]; film: number[]; hist: number[]; trace: Trace
}
export type Paint = {
  part: string; box: number[]; area: number; turn: number; shift: number; faces: number[]; methods: Method[]; blind: Score | null; path: { gun: number[]; run: number[] }
  spray: { flow: number; solids: number; angle: number; beta: number; cling: number }; limits: { low: number; high: number }
}
export type PaintAsk = { part: string; flow: number; angle: number; low: number; high: number; fastest: number; spacing: number; turn: number; shift: number }
export type Sweep = { rows: { method: MethodId; flow: number; paint_ml: number; cycle: number; covered: number; over: number }[] }
export type PartInfo = { id: string; name: string; box: number[]; mass: number; wall: number }
export type Uploaded = { id: string; name: string; box: number[]; faces: number; closed: boolean }
export type Kind = 'good' | 'short' | 'flash' | 'stem' | 'dent'
export type VisionEval = { scenes: number; wrong_part: number; table: Record<Kind, Record<Kind | 'refused', number>>; place: number[]; turn: number[]; curve: Record<string, { low: number; high: number; n: number; caught: number }[]> }
export type Meta = {
  version: string; parts: PartInfo[]; faults: Record<string, string>; states: Record<string, string>; alarms: Record<string, string>; kinds: Record<Kind, string>; rules: Record<string, string>
  source: string; methods: Record<MethodId, string>; robot: { speed_deg: number[]; torque: number[]; plinth: number; station: number[]; gun_tilt: number }; vision: VisionEval
}
export type Defect = { kind: Kind; area_mm2: number; height_mm: number; x: number; y: number }
export type Look = {
  truth: { part: string; pose: number[]; defect: Kind; size: number; where: number[] }; shape: number[]; px: number; image: number[]; why?: string; residual?: number[]; outline?: number[]
  cut?: { ok: boolean; why?: string; seconds?: number; sides?: number; stub_mm?: number }
  result: { part: string; pose: number[]; fit_mm: number; defects: Defect[]; verdict: Kind } | null; error?: { place_mm: number; turn_deg: number } | null
}
export type Frame = { t: number; part: [number, number, number, string | null] | null; robot: number; io: number[]; out: number[] }
export type CellRun = {
  frames: Frame[]; events: { t: number; text: string; state?: number; alarm?: number }[]; parts: { id: number; truth: string | null; verdict: string | null; end: string; t: number }[]
  inputs: string[]; outputs: string[]; good: number; bad: number; running: number
}
export type FaultAsk = { at: number; length: number; what: string }
export type Check = { scans: number; hours: number; rules: { id: string; text: string; broken: null | { t: number; inputs: Record<string, boolean>; outputs: Record<string, number | boolean> } }[] }
export type Pallet = {
  per_layer: number; layers: number; total: number; boxes: { layer: number; x: number; y: number; w: number; h: number }[]; how: string; locked: number; support: number; height: number; mass: number
  used: number; offset: number[]; tip_g: number; lift: number; notes: string[]
}
export type Station = { name: string; count: number; seconds: number; spread: number; buffer: number; up: number; down: number }
export type LineAsk = { moulds: number[]; stations: Station[]; wall: number; air: number; goal: number; h: number; hours: number }
export type LineOut = {
  made: number; low: number; high: number; supply: number; racks: number; slowest: string; cool_min: number; cooled: boolean; curve: { min: number; middle: number; surface: number }[]
  stations: { name: string; count: number; busy: number; waiting: number; peak: number }[]
}
