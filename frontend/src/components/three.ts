import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'

export type Stage = { scene: THREE.Scene; camera: THREE.PerspectiveCamera; controls: OrbitControls; stop: () => void }

/** A lit scene with z up that follows the size of its box and draws only while it can be seen. */
export function stage(el: HTMLElement, from: [number, number, number], at: [number, number, number], tick?: (dt: number) => void): Stage {
  const renderer = new THREE.WebGLRenderer({ antialias: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.shadowMap.enabled = true
  renderer.domElement.style.display = 'block'
  el.appendChild(renderer.domElement)
  const scene = new THREE.Scene()
  scene.background = new THREE.Color('#dde1e5')
  const camera = new THREE.PerspectiveCamera(38, 1, 0.05, 40)
  camera.up.set(0, 0, 1)
  camera.position.set(...from)
  const controls = new OrbitControls(camera, renderer.domElement)
  controls.target.set(...at)
  controls.enableDamping = true
  controls.enableZoom = false
  controls.enablePan = false
  controls.maxPolarAngle = Math.PI / 2
  scene.add(new THREE.HemisphereLight('#ffffff', '#9aa2ab', 2.0))
  const sun = new THREE.DirectionalLight('#ffffff', 2.2)
  sun.position.set(1.5, -2, 4)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  Object.assign(sun.shadow.camera, { left: -2.5, right: 2.5, top: 2.5, bottom: -2.5, near: 0.5, far: 9 })
  sun.shadow.normalBias = 0.01
  scene.add(sun)
  const fit = () => {
    const w = el.clientWidth || 1, h = el.clientHeight || 1
    renderer.setSize(w, h)
    camera.aspect = w / h
    camera.fov = w / h < 1 ? 55 : 38
    camera.updateProjectionMatrix()
  }
  const watch = new ResizeObserver(fit)
  watch.observe(el)
  fit()
  let id = 0, last = performance.now(), seen = true
  const eye = new IntersectionObserver(([e]) => { seen = e.isIntersecting })
  eye.observe(el)
  const loop = (now: number) => {
    const dt = Math.min(0.1, (now - last) / 1000)
    last = now
    if (seen) { tick?.(dt); controls.update(); renderer.render(scene, camera) }
    id = requestAnimationFrame(loop)
  }
  id = requestAnimationFrame(loop)
  return {
    scene, camera, controls,
    stop: () => {
      cancelAnimationFrame(id); watch.disconnect(); eye.disconnect(); controls.dispose()
      scene.traverse((o) => { if (o instanceof THREE.Mesh) { o.geometry.dispose(); for (const m of [o.material].flat()) m.dispose() } })
      renderer.dispose(); renderer.domElement.remove()
    },
  }
}
export function box(w: number, d: number, h: number, colour: string, x: number, y: number, z: number, more: THREE.MeshStandardMaterialParameters = {}) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, d, h), new THREE.MeshStandardMaterial({ color: colour, roughness: 0.8, ...more }))
  m.position.set(x, y, z)
  m.castShadow = m.receiveShadow = true
  return m
}

type Body = { name: string; parent: number; pos: number[]; quat: number[]; axis: number[] | null; meshes: { at: number; count: number; color: number[] }[] }
let loaded: Promise<{ unit: number; bodies: Body[]; data: Int16Array }> | null = null
/** The UR10e as nested groups. Returns a function that sets the six joint angles. */
export async function robot(plinth: number, tilt: number) {
  loaded ??= Promise.all([fetch('robot.json').then((r) => r.json()), fetch('robot.bin').then((r) => r.arrayBuffer())]).then(([j, b]) => ({ ...j, data: new Int16Array(b) })).catch((e) => { loaded = null; throw e })
  const { unit, bodies, data } = await loaded
  const rest: THREE.Quaternion[] = [], group: THREE.Group[] = [], root = new THREE.Group()
  bodies.forEach((b, i) => {
    const g = new THREE.Group()
    g.position.set(b.pos[0], b.pos[1], b.pos[2] + (i === 0 ? plinth : 0))
    const [w, x, y, z] = b.quat
    rest.push(new THREE.Quaternion(x, y, z, w).normalize())
    g.quaternion.copy(rest[i])
    for (const m of b.meshes) {
      const geo = new THREE.BufferGeometry()
      geo.setAttribute('position', new THREE.BufferAttribute(Float32Array.from(data.subarray(m.at * 3, (m.at + m.count) * 3), (v) => v * unit), 3))
      geo.computeVertexNormals()
      const mesh = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: new THREE.Color().setRGB(m.color[0], m.color[1], m.color[2], THREE.SRGBColorSpace), roughness: 0.55, metalness: 0.15 }))
      mesh.castShadow = true
      g.add(mesh)
    }
    ;(b.parent < 0 ? root : group[b.parent]).add(g)
    group.push(g)
  })
  const tool = new THREE.Group()
  tool.position.set(0, 0.1, 0)
  tool.quaternion.set(1, 0, 0, -1).normalize()
  const gun = new THREE.Group()
  gun.position.z = 0.06
  gun.quaternion.setFromAxisAngle(new THREE.Vector3(0, 1, 0), tilt)
  const tube = (r1: number, r2: number, l: number, z: number, c: string) => {
    const t = new THREE.Mesh(new THREE.CylinderGeometry(r1, r2, l, 24), new THREE.MeshStandardMaterial({ color: c, roughness: 0.4, metalness: 0.5 }))
    t.rotation.x = Math.PI / 2; t.position.z = z; t.castShadow = true
    return t
  }
  gun.add(tube(0.026, 0.03, 0.11, 0.04, '#3c4148'), tube(0.012, 0.022, 0.035, 0.112, '#f0762b'))
  const arm = tube(0.03, 0.03, 0.07, 0.03, '#565c64')
  tool.add(arm, gun)
  group[group.length - 1].add(tool)
  const joints = bodies.map((b, i) => ({ b, i })).filter((x) => x.b.axis)
  const v = new THREE.Vector3(), q = new THREE.Quaternion()
  return { root, pose: (a: ArrayLike<number>, at = 0, by = 1) => joints.forEach(({ b, i }, k) => group[i].quaternion.copy(rest[i]).multiply(q.setFromAxisAngle(v.fromArray(b.axis!), a[at + k] * by))) }
}
