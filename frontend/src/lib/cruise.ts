// 巡航（规格 05 §6）：检索阶段的追尾视角。飞船一直向前飞（实际是世界往镜头这边移动），
// 两侧掠过大行星，四周是高速星流。每检索一个时间片，前方迎来那个年份的行星；每读到一个回答，
// 一颗光点从前方飞来被飞船收下。检索结束后速度降到零、全部淡出，镜头回到星云图。
import * as THREE from 'three'
import { rand } from './rng'
import { pal, bakesTheme } from './theme'

// 亮色（星图集）：发光的东西在米白纸上看不见。星流改用相乘混合、颜色取反（越亮的线越暗），光点改墨色普通混合
const LIGHT = pal().light
import { FRAG, VERT } from './starScene'
bakesTheme()   // 本模块把主题色算成了常量，换主题要刷新（见 lib/theme.ts）

const STREAKS = 420
const MOTES = 48
const FAR = -190
const NEAR = 34

// 行星配色：底色、条带色、高光色。按时间片轮换，早年偏冷、近年偏暖
const PALETTES: [string, string, string][] = [
  ['#13202e', '#5b6f8a', '#cfe0f5'],
  ['#0d3a42', '#3fa7b0', '#b8f1f4'],
  ['#1c1a3a', '#6f6bd8', '#d6d3ff'],
  ['#2e2a22', '#b9a27a', '#f2e6c8'],
  ['#3a1a0e', '#c4642a', '#ffd2a8'],
  ['#2a0f14', '#d0485a', '#ffc2c8'],
]

const PLANET_VERT = `
varying vec3 vN; varying vec3 vP;
void main() {
  vN = normalize(normalMatrix * normal); vP = position;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}`
const PLANET_FRAG = `
uniform vec3 cA; uniform vec3 cB; uniform vec3 cC; uniform float seed; uniform float bands; uniform vec3 sun; uniform float fade;
varying vec3 vN; varying vec3 vP;
float hash(vec3 p) { return fract(sin(dot(p, vec3(12.9898, 78.233, 37.719)) + seed) * 43758.5453); }
float noise(vec3 p) {
  vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z);
}
float fbm(vec3 p) { float v = 0.0, a = 0.5; for (int i = 0; i < 5; i++) { v += a * noise(p); p *= 2.03; a *= 0.5; } return v; }
void main() {
  vec3 p = normalize(vP);
  float n = fbm(p * 3.0 + seed);
  float b = 0.5 + 0.5 * sin((p.y * bands + n * 1.8) * 3.1);
  vec3 col = mix(cA, cB, b);
  col = mix(col, cC, smoothstep(0.58, 0.85, fbm(p * 6.0 - seed)) * 0.7);
  vec3 N = normalize(vN);
  float lit = smoothstep(-0.08, 0.7, dot(N, normalize(sun)));
  float rim = pow(1.0 - max(dot(N, vec3(0.0, 0.0, 1.0)), 0.0), 3.0);
  col = col * (0.04 + 1.15 * lit) + rim * cC * 0.55 * lit + rim * cB * 0.12;
  gl_FragColor = vec4(col, fade);
}`
const ATMO_FRAG = `
uniform vec3 cC; uniform float fade; varying vec3 vN; varying vec3 vP;
void main() {
  float i = pow(clamp(-dot(normalize(vN), vec3(0.0, 0.0, 1.0)), 0.0, 1.0), 1.6) * 1.3;
  gl_FragColor = vec4(cC * i * 0.9, i * fade);
}`
const RING_VERT = `varying float vR; void main() { vR = length(position.xy); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`
const RING_FRAG = `
uniform vec3 cB; uniform vec3 cC; uniform float r0; uniform float r1; uniform float fade; varying float vR;
void main() {
  float u = (vR - r0) / (r1 - r0);
  float a = (0.35 + 0.3 * sin(u * 46.0) + 0.2 * sin(u * 13.0)) * smoothstep(0.0, 0.08, u) * smoothstep(1.0, 0.85, u);
  gl_FragColor = vec4(mix(cB, cC, u), a * 0.55 * fade);
}`

interface Planet { g: THREE.Group; r: number; band: string; mats: THREE.ShaderMaterial[]; spin: number }
interface Mote { id: string; p: THREE.Vector3; v: THREE.Vector3; live: boolean; age: number }

export class Cruise {
  group = new THREE.Group()
  speed = 0
  target = 0
  visible = 1
  onCollect: (id: string) => void = () => {}
  flash = 0
  private planets: Planet[] = []
  private nextPlanet = 0
  private bandIdx = 0
  private sun = new THREE.Vector3(-0.7, 0.45, 0.55)
  private streakPos = new Float32Array(STREAKS * 6)
  private streakCol = new Float32Array(STREAKS * 6)
  private streakSeed: { x: number; y: number; z: number; b: number }[] = []
  private streaks: THREE.LineSegments
  private motes: Mote[] = []
  private pending: string[] = []
  private pendT = 0
  private mPos = new Float32Array(MOTES * 3)
  private mCol = new Float32Array(MOTES * 3)
  private mAlpha = new Float32Array(MOTES)
  private mSize = new Float32Array(MOTES)
  private moteGeo = new THREE.BufferGeometry()
  private moteMat: THREE.ShaderMaterial
  private r = rand('cruise')

  constructor() {
    // 星流：绕着航线的一圈细线，越快越长
    for (let i = 0; i < STREAKS; i++) {
      const a = this.r() * Math.PI * 2, d = 2.5 + this.r() ** 0.6 * 26
      this.streakSeed.push({ x: Math.cos(a) * d, y: Math.sin(a) * d * 0.7, z: FAR + this.r() * (NEAR - FAR), b: 0.3 + this.r() * 0.7 })
    }
    const sg = new THREE.BufferGeometry()
    sg.setAttribute('position', new THREE.BufferAttribute(this.streakPos, 3))
    sg.setAttribute('color', new THREE.BufferAttribute(this.streakCol, 3))
    this.streaks = new THREE.LineSegments(sg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false,
      blending: LIGHT ? THREE.MultiplyBlending : THREE.AdditiveBlending, premultipliedAlpha: LIGHT }))
    this.streaks.frustumCulled = false
    this.group.add(this.streaks)

    // 迎面飞来的回答光点
    this.moteGeo.setAttribute('position', new THREE.BufferAttribute(this.mPos, 3))
    this.moteGeo.setAttribute('tint', new THREE.BufferAttribute(this.mCol, 3))
    this.moteGeo.setAttribute('alpha', new THREE.BufferAttribute(this.mAlpha, 1))
    this.moteGeo.setAttribute('size', new THREE.BufferAttribute(this.mSize, 1))
    this.moteMat = new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: FRAG, transparent: true, depthWrite: false,
      blending: pal().blend, uniforms: { uScale: { value: 1 } } })
    const mp = new THREE.Points(this.moteGeo, this.moteMat)
    mp.frustumCulled = false
    this.group.add(mp)
    for (let i = 0; i < MOTES; i++) this.motes.push({ id: '', p: new THREE.Vector3(), v: new THREE.Vector3(), live: false, age: 0 })
    // 开场先放一颗在中远处，画面不空
    this.spawnPlanet('', -90)
  }

  /** 检索到一个新的时间片：前方迎来那个年份的行星 */
  enterBand(band: string) {
    this.spawnPlanet(band)
    this.nextPlanet = 7
  }

  /** 读到一个回答：排队，由前方飞来一颗光点 */
  addAnswer(id: string) { this.pending.push(id) }

  private spawnPlanet(band: string, z = FAR) {
    const r = this.r
    const idx = band ? this.bandIdx++ : Math.floor(r() * PALETTES.length)
    const [a, b, c] = PALETTES[idx % PALETTES.length].map(h => new THREE.Color(h))
    const rad = band ? 6 + r() * 4 : 3 + r() * 6
    const side = this.planets.length && this.planets[this.planets.length - 1].g.position.x > 0 ? -1 : 1
    const g = new THREE.Group()
    const lastZ = this.planets.length ? Math.min(...this.planets.map(q => q.g.position.z)) : 0
    if (lastZ < z + 55) z = lastZ - 55
    g.position.set(side * (rad + 4.5 + r() * 5), (r() - 0.35) * 9, z)
    const uni = { cA: { value: a }, cB: { value: b }, cC: { value: c }, seed: { value: r() * 40 }, bands: { value: 2 + r() * 5 },
      sun: { value: this.sun }, fade: { value: 0 } }
    const body = new THREE.ShaderMaterial({ vertexShader: PLANET_VERT, fragmentShader: PLANET_FRAG, uniforms: uni, transparent: true })
    const atmo = new THREE.ShaderMaterial({ vertexShader: PLANET_VERT, fragmentShader: ATMO_FRAG, uniforms: { cC: uni.cC, fade: uni.fade },
      transparent: true, side: THREE.BackSide, blending: THREE.AdditiveBlending, depthWrite: false })
    const ball = new THREE.Mesh(new THREE.SphereGeometry(rad, 64, 40), body)
    g.add(ball)
    const glow = new THREE.Mesh(new THREE.SphereGeometry(rad * 1.14, 48, 32), atmo)
    glow.renderOrder = 1
    g.add(glow)
    const mats = [body, atmo]
    if (band ? r() < 0.75 : r() < 0.4) {
      const r0 = rad * 1.35, r1 = rad * 2.2
      const ring = new THREE.ShaderMaterial({ vertexShader: RING_VERT, fragmentShader: RING_FRAG, transparent: true, side: THREE.DoubleSide,
        depthWrite: false, uniforms: { cB: uni.cB, cC: uni.cC, r0: { value: r0 }, r1: { value: r1 }, fade: uni.fade } })
      const m = new THREE.Mesh(new THREE.RingGeometry(r0, r1, 128, 1), ring)
      m.rotation.set(-1.2 + r() * 0.3, 0, (r() - 0.5) * 0.6)
      m.renderOrder = 2
      g.add(m)
      mats.push(ring)
    }
    this.group.add(g)
    this.planets.push({ g, r: rad, band, mats, spin: (r() - 0.5) * 0.12 })
  }

  /** 最近一颗带年份的行星在画布上的位置，给年份标签用 */
  bandPlanetScreen(camera: THREE.Camera, w: number, h: number) {
    for (let i = this.planets.length - 1; i >= 0; i--) {
      const p = this.planets[i]
      if (!p.band) continue
      if (p.g.position.z > camera.position.z - 4 || this.visible < 0.5) return null
      const v = p.g.position.clone().add(new THREE.Vector3(0, p.r * 1.05, 0)).project(camera)
      if (v.z > 1 || Math.abs(v.x) > 1.1 || Math.abs(v.y) > 1.1) return null
      return { x: (v.x + 1) / 2 * w, y: (1 - v.y) / 2 * h, band: p.band, near: Math.max(0.55, Math.min(1, (p.g.position.z - FAR) / (NEAR - FAR) * 1.6)) }
    }
    return null
  }

  setScale(s: number) { this.moteMat.uniforms.uScale.value = s }

  update(dt: number, t: number, ship: THREE.Vector3) {
    this.speed += (this.target - this.speed) * Math.min(1, dt * 1.2)
    const dz = this.speed * dt
    const vis = this.visible

    // 行星：随世界一起往镜头移，自转；离开后丢掉
    this.nextPlanet -= dt * (this.speed > 5 ? 1 : 0)
    if (this.nextPlanet <= 0 && this.target > 0) { this.spawnPlanet(''); this.nextPlanet = 5 + this.r() * 4 }
    for (let i = this.planets.length - 1; i >= 0; i--) {
      const p = this.planets[i]
      p.g.position.z += dz * 0.85
      p.g.rotation.y += p.spin * dt
      const born = Math.max(0, Math.min(1, (p.g.position.z - FAR) / 30))
      // 亮色下行星淡一些：纸上一大块灰盘会压住标题
      for (const m of p.mats) m.uniforms.fade.value = born * vis * (LIGHT ? 0.55 : 1)
      if (p.g.position.z - p.r > NEAR + 10 || vis < 0.02) {
        this.group.remove(p.g)
        p.g.traverse(o => { const m = o as THREE.Mesh; if (m.geometry) m.geometry.dispose() })
        for (const m of p.mats) m.dispose()
        this.planets.splice(i, 1)
      }
    }

    // 星流
    const len = Math.min(9, this.speed * 0.11) + 0.02
    for (let i = 0; i < STREAKS; i++) {
      const s = this.streakSeed[i]
      s.z += dz * (0.8 + s.b * 0.5)
      if (s.z > NEAR) s.z = FAR + this.r() * 20
      const k = i * 6, a = s.b * vis * Math.min(1, (s.z - FAR) / 40) * Math.min(1, 0.25 + this.speed / 40)
      this.streakPos[k] = s.x; this.streakPos[k + 1] = s.y; this.streakPos[k + 2] = s.z
      this.streakPos[k + 3] = s.x; this.streakPos[k + 4] = s.y; this.streakPos[k + 5] = s.z - len * s.b
      if (LIGHT) {
        this.streakCol[k] = 1 - a * 0.8; this.streakCol[k + 1] = 1 - a * 0.75; this.streakCol[k + 2] = 1 - a * 0.7
        this.streakCol[k + 3] = 1; this.streakCol[k + 4] = 1; this.streakCol[k + 5] = 1
      } else {
        this.streakCol[k] = a * 0.85; this.streakCol[k + 1] = a * 0.92; this.streakCol[k + 2] = a
        this.streakCol[k + 3] = 0; this.streakCol[k + 4] = 0; this.streakCol[k + 5] = 0
      }
    }
    this.streaks.geometry.getAttribute('position').needsUpdate = true
    this.streaks.geometry.getAttribute('color').needsUpdate = true

    // 光点：排队的回答每 0.22 秒放出一颗，从前方远处飞来，最后被飞船吸进去
    this.pendT -= dt
    if (this.pending.length && this.pendT <= 0) {
      const m = this.motes.find(x => !x.live)
      if (m) {
        const id = this.pending.shift()!
        const r = rand(id)
        m.id = id; m.live = true; m.age = 0
        m.p.set(ship.x + (r() - 0.5) * 16, ship.y + (r() - 0.5) * 9, ship.z - 70 - r() * 20)
        m.v.set(0, 0, 0)
        this.pendT = this.pending.length > 12 ? 0.08 : 0.22
      }
    }
    for (let i = 0; i < MOTES; i++) {
      const m = this.motes[i]
      if (!m.live) { this.mAlpha[i] = 0; continue }
      m.age += dt
      const to = ship.clone().sub(m.p)
      const d = to.length()
      // 远处随世界漂来，近了被飞船吸住
      const pull = Math.min(1, m.age / 1.4)
      m.v.lerp(to.normalize().multiplyScalar(Math.max(this.speed * 1.1, 30) * pull), Math.min(1, dt * 3))
      m.p.z += dz * (1 - pull)
      m.p.addScaledVector(m.v, dt)
      if (d < 0.6 || m.age > 6) {
        m.live = false
        this.flash = 1
        this.onCollect(m.id)
      }
      m.p.toArray(this.mPos, i * 3)
      if (LIGHT) { this.mCol[i * 3] = 0.11; this.mCol[i * 3 + 1] = 0.16; this.mCol[i * 3 + 2] = 0.24 }
      else { this.mCol[i * 3] = 0.85; this.mCol[i * 3 + 1] = 0.97; this.mCol[i * 3 + 2] = 1 }
      this.mAlpha[i] = Math.min(1, m.age * 2) * vis
      this.mSize[i] = 300 + Math.sin(t * 9 + i) * 40
    }
    for (const n of ['position', 'tint', 'alpha', 'size']) this.moteGeo.getAttribute(n).needsUpdate = true
    this.flash *= 0.9
    this.group.visible = vis > 0.01
  }
}
