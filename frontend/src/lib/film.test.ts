import { describe, expect, it } from 'vitest'
import type { Trace } from '../api/types'
import { BARE, Film, shade, THICK } from './film'

const spray = { flow: 4, solids: 0.45, angle: 32, beta: 2.3, cling: 0.7 }
const n = 80, side = 0.3, faces: number[] = []
for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
  const [a, b] = [i, j].map((k) => (k / n - 0.5) * side * 1e4), s = (side / n) * 1e4
  faces.push(a, b, 0, a + s, b, 0, a + s, b + s, 0, a, b, 0, a + s, b + s, 0, a, b + s, 0)
}
const trace: Trace = { dt: 0.02, q: [], on: [1, 1, 0, 1], nozzle: [8000, 0, 2000, 8000, 0, 2000, 8000, 0, 2000, 8000, 0, 2000], axis: [0, 0, -10000, 0, 0, -10000, 0, 0, -10000, 0, 0, -10000] }

describe('film on screen', () => {
  it('lands as much paint as the server equation says', () => {
    const f = new Film(faces, spray, [0.8, 0, 0], 0, 0).to(trace, 4), ml = f.reduce((a, b) => a + b, 0) * 1e-6 * (side ** 2 / f.length) * 1e6
    expect(ml).toBeCloseTo(3 * 0.02 * 4 * 0.45 * 0.7, 3)
  })
  it('gives the same film after going back in time', () => {
    const film = new Film(faces, spray, [0.8, 0, 0], 0, 0), once = Float32Array.from(film.to(trace, 2))
    film.to(trace, 4)
    expect(Array.from(film.to(trace, 2))).toEqual(Array.from(once))
  })
  it('colours by the limits', () => { expect(shade(0, 40, 120)).toEqual(BARE); expect(shade(200, 40, 120)).toEqual(THICK) })
})
