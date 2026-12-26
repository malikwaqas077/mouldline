import type { Paint, Trace } from '../api/types'

/** The spray equation from backend/mouldline/paint.py, so that the film can grow on screen while the robot moves. */
export class Film {
  readonly value: Float32Array
  private readonly mid: Float32Array
  private readonly nor: Float32Array
  private done = 0
  constructor(faces: number[], private readonly spray: Paint['spray'], private readonly station: number[], private readonly turn: number, private readonly shift: number) {
    const n = faces.length / 9
    this.value = new Float32Array(n)
    this.mid = new Float32Array(n * 3)
    this.nor = new Float32Array(n * 3)
    for (let i = 0; i < n; i++) {
      const [ax, ay, az, bx, by, bz, cx, cy, cz] = faces.slice(i * 9, i * 9 + 9).map((v) => v * 1e-4)
      this.mid.set([(ax + bx + cx) / 3, (ay + by + cy) / 3, (az + bz + cz) / 3], i * 3)
      const u = [bx - ax, by - ay, bz - az], w = [cx - ax, cy - ay, cz - az]
      const x = u[1] * w[2] - u[2] * w[1], y = u[2] * w[0] - u[0] * w[2], z = u[0] * w[1] - u[1] * w[0], l = Math.hypot(x, y, z) || 1
      this.nor.set([x / l, y / l, z / l], i * 3)
    }
  }
  /** Bring the film to time step `k`. Going back starts again from bare plastic. */
  to(trace: Trace, k: number) {
    if (k < this.done) { this.value.fill(0); this.done = 0 }
    const { flow, solids, angle, beta, cling } = this.spray, spread = Math.tan((angle * Math.PI) / 360), c = Math.cos(this.turn), s = Math.sin(this.turn)
    for (; this.done < k; this.done++) {
      if (!trace.on[this.done]) continue
      const j = this.done * 3
      const wx = trace.nozzle[j] * 1e-4 - this.station[0], wy = trace.nozzle[j + 1] * 1e-4 - this.station[1] - this.shift, gz = trace.nozzle[j + 2] * 1e-4 - this.station[2]
      const gx = c * wx + s * wy, gy = -s * wx + c * wy
      const vx = trace.axis[j] * 1e-4, vy = trace.axis[j + 1] * 1e-4, az = trace.axis[j + 2] * 1e-4, ax = c * vx + s * vy, ay = -s * vx + c * vy
      for (let i = 0; i < this.value.length; i++) {
        const p = i * 3, dx = this.mid[p] - gx, dy = this.mid[p + 1] - gy, dz = this.mid[p + 2] - gz, h = dx * ax + dy * ay + dz * az
        if (h < 0.03 || h > 0.6) continue
        const d2 = dx * dx + dy * dy + dz * dz, R = h * spread, x2 = (d2 - h * h) / (R * R)
        if (x2 >= 1) continue
        const d = Math.sqrt(d2), faces = -(dx * this.nor[p] + dy * this.nor[p + 1] + dz * this.nor[p + 2]) / d
        if (faces <= 0.05) continue
        this.value[i] += ((beta / Math.PI / (R * R)) * (1 - x2) ** (beta - 1) * faces * d) / h * flow * solids * cling * trace.dt
      }
    }
    return this.value
  }
}

type Rgb = [number, number, number]
const mix = (a: Rgb, b: Rgb, u: number): Rgb => [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u]
export const BARE: Rgb = [62, 66, 72], THIN: Rgb = [96, 160, 214], OK_LOW: Rgb = [255, 196, 140], OK_HIGH: Rgb = [214, 92, 22], THICK: Rgb = [110, 16, 48]
/** Bare plastic is grey, too thin is blue, inside the limits runs from pale to full orange, too thick is dark red. */
export function shade(film: number, low: number, high: number): Rgb {
  if (film < 1) return BARE
  if (film < low * 0.97) return mix(BARE, THIN, Math.min(1, 0.35 + (0.65 * film) / low))
  if (film <= high * 1.02) return mix(OK_LOW, OK_HIGH, Math.max(0, (film - low) / (high - low)))
  return THICK
}
export const css = ([r, g, b]: Rgb) => `rgb(${r} ${g} ${b})`
