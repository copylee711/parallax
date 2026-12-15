// 星图场景（05 §1、§4）：每个回答一颗星；同阵营的星聚成行星；没归入阵营的是星尘。
// 场景只认"幕"（stage），每一幕给出星的位置、颜色、亮度与镜头，帧循环里缓动过去。
// 幕里还可以再"聚焦"（focus）：镜头推近某颗行星、光桥、断层或某段年份，其余的星暗下去（规格 05 §4）。
// 探索模式（setExplore）：滚轮朝鼠标所指处缩放，拖动旋转，点星飞过去；peek() 报告镜头已经靠近了哪颗行星、哪颗星。
import { pal, tc, tcHex, bakesTheme } from './theme'
import * as THREE from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import type { Answer, Topic } from '../api'
import type { KanshanParts } from './kanshan'
import { gauss, planetRadii, rand, voyageCluster } from './rng'
import { buildSaucer } from './ship'
bakesTheme()   // 本模块把主题色算成了常量，换主题要刷新（见 lib/theme.ts）

export type Stage =
  | { kind: 'verdict' }
  | { kind: 'planets' }
  | { kind: 'consensus'; prop: string }
  | { kind: 'crux'; prop: string }
  | { kind: 'time' }
  | { kind: 'explore' }

export type Focus =
  | { kind: 'camp'; i: number }
  | { kind: 'bridge' }
  | { kind: 'fault' }
  | { kind: 'hub' }
  | { kind: 'years'; x: number }
  | null

export const CAMP_COLORS = [tc('#56d4dd'), tc('#f0883e'), tc('#a371f7'), tc('#e3b341')]
/** 透镜视图（lenses/）可以给场景加一个中心天体：口碑透镜里它是被评价的对象，方面像卫星绕着它。
 *  有 hub 时不画光桥和断层；laneProp 给定时，"星光的年份"一幕按回答对这条陈述的立场分上下两行并染色。 */
export interface SceneHub { color: string; r: number; laneProp?: string }
/** 星座（攻略透镜）：节点位置由透镜给，节点之间按回答里说出的关系连线；route 是主航道，dashed 是只有一两个回答说过的关系 */
export interface SceneConstellation {
  centers: [number, number, number][]
  links: { a: number; b: number; w: number; dashed: boolean; route: boolean }[]
  radiusScale?: number
}
const SUP = new THREE.Color(tc('#3fb950'))
const OPP = new THREE.Color(tc('#f85149'))
const DUST = new THREE.Color(tc('#8b949e'))
const WHITE = new THREE.Color(tc('#f0f6fc'))

export { gauss, rand } from './rng'

export const VERT = `
attribute float size; attribute float alpha; attribute vec3 tint;
varying vec3 vTint; varying float vAlpha;
uniform float uScale;
void main() {
  vTint = tint; vAlpha = alpha;
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  gl_PointSize = min(size * uScale / -mv.z, 34.0 * uScale);   // 靠得很近时不让星糊成一大团
  gl_Position = projectionMatrix * mv;
}`
export const FRAG = `
varying vec3 vTint; varying float vAlpha;
void main() {
  float d = length(gl_PointCoord - 0.5);
  float core = smoothstep(0.2, 0.12, d);
  float halo = exp(-d * d * 30.0) * 0.45;
  float a = (core + halo) * vAlpha;
  if (a < 0.01) discard;
  gl_FragColor = vec4(vTint, a);
}`

export interface Hover { index: number; answer: Answer; x: number; y: number }

export class StarScene {
  readonly answers: Answer[]
  readonly campIndex: Map<string, number>
  private colors: string[] = []
  private hub: SceneHub | null = null
  private hubParts: THREE.Object3D[] = []
  private cons: SceneConstellation | null = null
  private links: THREE.Line[] = []
  readonly centers: THREE.Vector3[] = []
  readonly years: number[] = []
  private renderer: THREE.WebGLRenderer
  private scene = new THREE.Scene()
  private camera = new THREE.PerspectiveCamera(42, 1, 0.1, 200)
  private n: number
  private pos: Float32Array
  private planetPos: Float32Array
  private timePos: Float32Array
  private col: Float32Array
  private colT: Float32Array
  private alpha: Float32Array
  private alphaT: Float32Array
  private size: Float32Array
  private sizeT: Float32Array
  private geo = new THREE.BufferGeometry()
  private mat: THREE.ShaderMaterial
  private points: THREE.Points
  private orbits: THREE.Line[] = []
  private bridge: THREE.Line | null = null
  private bridgeDot: THREE.Mesh | null = null
  private bridgeCurve: THREE.QuadraticBezierCurve3 | null = null
  private fault: THREE.LineSegments
  private layout: 'planet' | 'time' = 'planet'
  private cam = { theta: 0.2, phi: 1.2, dist: 13, tx: 0, ty: 0, tz: 0 }
  private stageCam = { ...this.cam }
  private stageAlpha: Float32Array
  private stageSize: Float32Array
  private radius: number[] = []
  private focusNow: Focus = null
  private inset = -1
  private insetT = 0
  private lift = 0
  private liftT = 0
  private exploring = false
  private pinned = -1
  onWheelIdle: (dy: number) => void = () => {}
  // 探索时刘看山的飞船：平时停在镜头焦点旁边，点星时先飞过去
  private ship = new THREE.Group()
  private pilot!: KanshanParts
  private shipVel = new THREE.Vector3()
  private arrive = false
  onShipArrive: () => void = () => {}
  private shipAt = -1
  private camT = { ...this.cam }
  private fade = { orbit: 0, bridge: 0, fault: 0 }
  private fadeT = { ...this.fade }
  private stage: Stage = { kind: 'verdict' }
  private timer = new THREE.Timer()
  private glows: THREE.Sprite[] = []
  private ro: ResizeObserver
  private raycaster = new THREE.Raycaster()
  private pointer = new THREE.Vector2(9, 9)
  private drag: { x: number; y: number; theta: number; phi: number } | null = null
  readonly yearRange: [number, number]
  onHover: (h: Hover | null) => void = () => {}
  onPick: (a: Answer, index: number) => void = () => {}

  private canvas: HTMLCanvasElement

  /** arrive：刚从分析中切过来。镜头和星的位置接着巡星最后一帧，然后星再按真实阵营重新聚团 */
  constructor(canvas: HTMLCanvasElement, topic: Topic, arrive = false) {
    this.canvas = canvas
    this.answers = topic.answers
    this.n = this.answers.length
    this.campIndex = new Map(topic.camps.map((c, i) => [c.id, i]))
    this.colors = topic.camps.map((c, i) => c.color ?? CAMP_COLORS[i % 4])
    this.hub = (topic as { hub?: SceneHub }).hub ?? null
    this.cons = (topic as { constellation?: SceneConstellation }).constellation ?? null
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true })
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
    this.arrive = arrive
    const pmrem = new THREE.PMREMGenerator(this.renderer)
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture
    const key = new THREE.DirectionalLight(0xffffff, 1.2)
    key.position.set(3, 5, 6)
    this.scene.add(key)

    // 行星中心：两个阵营左右各一，多于两个绕成一圈
    const k = topic.camps.length
    topic.camps.forEach((_, i) => {
      // 有中心天体时，行星（方面）一律绕成一圈
      if (this.cons?.centers[i]) { this.centers.push(new THREE.Vector3(...this.cons.centers[i])); return }
      if (this.hub) { const a = (i / k) * Math.PI * 2 - Math.PI / 2; this.centers.push(new THREE.Vector3(Math.cos(a) * 3.8, 0, Math.sin(a) * 3.8 * 0.75)); return }
      if (k <= 2) this.centers.push(new THREE.Vector3(k === 1 ? 0 : i === 0 ? -2.8 : 2.8, 0, 0))
      else { const a = (i / k) * Math.PI * 2; this.centers.push(new THREE.Vector3(Math.cos(a) * 3.6, 0, Math.sin(a) * 3.6)) }
    })
    // 星球的大小反映声量：这一方回答获得的赞同总数
    const radius = planetRadii(topic.camps, topic.answers).map(r => r * (this.cons?.radiusScale ?? 1))
    this.radius = radius

    for (const a of this.answers) this.years.push(new Date(a.created_at * 1000).getFullYear())
    const y0 = Math.min(...this.years), y1 = Math.max(...this.years)
    this.yearRange = [y0, y1]

    const n = this.n
    this.pos = new Float32Array(n * 3); this.planetPos = new Float32Array(n * 3); this.timePos = new Float32Array(n * 3)
    this.col = new Float32Array(n * 3); this.colT = new Float32Array(n * 3)
    this.alpha = new Float32Array(n); this.alphaT = new Float32Array(n)
    this.size = new Float32Array(n); this.sizeT = new Float32Array(n)
    this.stageAlpha = new Float32Array(n); this.stageSize = new Float32Array(n)
    this.answers.forEach((a, i) => {
      const r = rand(a.id)
      const ci = a.camp != null ? this.campIndex.get(a.camp) : undefined
      let p: THREE.Vector3
      if (ci !== undefined) {
        const c = this.centers[ci], R = radius[ci] * 0.4
        p = new THREE.Vector3(c.x + gauss(r) * R, c.y + gauss(r) * R * 0.8, c.z + gauss(r) * R)
      } else {
        // 星尘：散在行星之间的一条宽带里
        const ang = r() * Math.PI * 2, rad = 1.5 + r() * 5
        p = new THREE.Vector3(Math.cos(ang) * rad, gauss(r) * 0.5, Math.sin(ang) * rad * 0.6)
      }
      p.toArray(this.planetPos, i * 3)
      // 光年：越早越靠左，按阵营分上下
      const tx = y1 === y0 ? 0 : -5 + ((this.years[i] - y0) / (y1 - y0)) * 10
      const lp = this.hub?.laneProp
      const lane = lp ? (a.stances[lp] === 1 ? 1.4 : a.stances[lp] === -1 ? -1.4 : 0)
        : ci === undefined ? 0 : (ci === 0 ? 1.4 : ci === 1 ? -1.4 : (ci - 1.5) * 1.4)
      new THREE.Vector3(tx + (r() - 0.5) * 0.5, lane + gauss(r) * 0.32, gauss(r) * 0.5).toArray(this.timePos, i * 3)
      this.size[i] = this.sizeT[i] = this.baseSize(a)
    })
    this.pos.set(this.planetPos)
    if (arrive) this.answers.forEach((a, i) => { this.pos.set(voyageCluster(a.id), i * 3) })
    this.geo.setAttribute('position', new THREE.BufferAttribute(this.pos, 3))
    this.geo.setAttribute('tint', new THREE.BufferAttribute(this.col, 3))
    this.geo.setAttribute('alpha', new THREE.BufferAttribute(this.alpha, 1))
    this.geo.setAttribute('size', new THREE.BufferAttribute(this.size, 1))
    this.mat = new THREE.ShaderMaterial({
      vertexShader: VERT, fragmentShader: FRAG, transparent: true, depthWrite: false,
      blending: pal().blend, uniforms: { uScale: { value: 1 } },
    })
    this.points = new THREE.Points(this.geo, this.mat)
    this.scene.add(this.points)
    this.raycaster.params.Points = { threshold: 0.14 }

    this.addBackdrop()
    this.centers.forEach((c, i) => {
      const curve = new THREE.EllipseCurve(0, 0, radius[i] * 1.5, radius[i] * 1.5)
      const g = new THREE.BufferGeometry().setFromPoints(curve.getPoints(96).map(p => new THREE.Vector3(p.x, 0, p.y)))
      const line = new THREE.Line(g, new THREE.LineBasicMaterial({ color: this.colors[i], transparent: true, opacity: 0 }))
      line.position.copy(c)
      line.rotation.x = 0.25
      this.orbits.push(line)
      this.scene.add(line)
      const glow = this.glow(this.colors[i], radius[i])
      glow.position.copy(c)
      this.glows.push(glow)
      this.scene.add(glow)
    })
    if (this.hub) {
      // 中心天体：一团光晕加一个实心小球，颜色是整体口碑
      const g = this.glow(this.hub.color, this.hub.r)
      this.scene.add(g)
      this.hubParts.push(g)
      const core = new THREE.Mesh(new THREE.SphereGeometry(this.hub.r * 0.32, 32, 24),
        new THREE.MeshStandardMaterial({ color: this.hub.color, emissive: this.hub.color, emissiveIntensity: 0.35, roughness: 0.5 }))
      this.scene.add(core)
      this.hubParts.push(core)
    }
    if (this.cons) {
      for (const l of this.cons.links) {
        const a = this.centers[l.a], b = this.centers[l.b]
        if (!a || !b) continue
        const mid = a.clone().add(b).multiplyScalar(0.5).add(new THREE.Vector3(0, l.route ? 0.25 : 0.12, 0))
        const pts = new THREE.QuadraticBezierCurve3(a, mid, b).getPoints(40)
        const mat = l.dashed
          ? new THREE.LineDashedMaterial({ color: l.route ? tcHex(0x56d4dd) : tcHex(0xc9d1d9), dashSize: 0.12, gapSize: 0.1, transparent: true, opacity: 0 })
          : new THREE.LineBasicMaterial({ color: l.route ? tcHex(0x56d4dd) : tcHex(0xc9d1d9), transparent: true, opacity: 0 })
        const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat)
        if (l.dashed) line.computeLineDistances()
        line.userData = { route: l.route, w: l.w }
        this.links.push(line)
        this.scene.add(line)
      }
    }
    if (this.centers.length >= 2 && !this.hub && !this.cons) {
      const a = this.centers[0], b = this.centers[1]
      this.bridgeCurve = new THREE.QuadraticBezierCurve3(a, new THREE.Vector3((a.x + b.x) / 2, 2.6, (a.z + b.z) / 2), b)
      this.bridge = new THREE.Line(new THREE.BufferGeometry().setFromPoints(this.bridgeCurve.getPoints(80)),
        new THREE.LineBasicMaterial({ color: tcHex(0xf0f6fc), transparent: true, opacity: 0 }))
      this.scene.add(this.bridge)
      this.bridgeDot = new THREE.Mesh(new THREE.SphereGeometry(0.06, 12, 8), new THREE.MeshBasicMaterial({ color: tcHex(0xffffff), transparent: true }))
      this.scene.add(this.bridgeDot)
    }
    // 断层：两颗行星之间一道竖直的折线
    const fp: THREE.Vector3[] = []
    const fr = rand('fault')
    for (let y = -2.2; y < 2.2; y += 0.22) {
      fp.push(new THREE.Vector3((fr() - 0.5) * 0.12, y, 0), new THREE.Vector3((fr() - 0.5) * 0.12, y + 0.22, 0))
    }
    this.fault = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(fp),
      new THREE.LineBasicMaterial({ color: tcHex(0xf0f6fc), transparent: true, opacity: 0 }))
    this.scene.add(this.fault)

    const s0 = buildSaucer()
    this.pilot = s0.pilot
    this.ship.add(s0.group)
    this.ship.scale.setScalar(0.13)
    this.ship.visible = false
    this.scene.add(this.ship)

    this.setStage({ kind: 'verdict' })
    this.alpha.set(this.alphaT); this.col.set(this.colT); this.cam = { ...this.camT }
    if (arrive) {
      // 巡星分阵营时的机位：(0, 2.6, 15.5) 看向 (0, 0.6, 0)，星是白色、偏大
      this.cam = { theta: 0, phi: Math.acos(2 / Math.hypot(2, 15.5)), dist: Math.hypot(2, 15.5), tx: 0, ty: 0.6, tz: 0 }
      this.camera.fov = 40
      this.col.fill(0.9); this.alpha.fill(1)
      for (let i = 0; i < this.n; i++) this.size[i] = 330
    }

    this.ro = new ResizeObserver(() => this.resize())
    this.ro.observe(canvas)
    this.resize()
    canvas.addEventListener('pointermove', this.move)
    canvas.addEventListener('pointerdown', this.down)
    window.addEventListener('pointerup', this.up)
    canvas.addEventListener('pointerleave', this.leave)
    canvas.addEventListener('wheel', this.wheel, { passive: false })
    this.renderer.setAnimationLoop(() => this.tick())
  }

  private addBackdrop() {
    // 远处的背景星：很暗、很小，只是让画面有纵深
    const r = rand('sky'), m = 900, p = new Float32Array(m * 3)
    for (let i = 0; i < m; i++) {
      const th = r() * Math.PI * 2, ph = Math.acos(2 * r() - 1), d = 40 + r() * 40
      p[i * 3] = d * Math.sin(ph) * Math.cos(th); p[i * 3 + 1] = d * Math.cos(ph); p[i * 3 + 2] = d * Math.sin(ph) * Math.sin(th)
    }
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.BufferAttribute(p, 3))
    this.scene.add(new THREE.Points(g, new THREE.PointsMaterial({ color: tcHex(0x8b949e), size: 1.2, sizeAttenuation: false, transparent: true, opacity: 0.5 })))
  }

  private baseSize(a: Answer) { return 120 + 40 * Math.log10(1 + a.votes) }

  /** 行星的大气：一团很淡的阵营色光晕，让一簇星读起来像一颗星球 */
  private glow(color: string, r: number) {
    const c = document.createElement('canvas')
    c.width = c.height = 128
    const g = c.getContext('2d')!
    const grad = g.createRadialGradient(64, 64, 0, 64, 64, 64)
    // 亮色下光晕是一层淡色水彩，不是发光
    const [c0, c1] = pal().light ? ['55', '22'] : ['', '66']
    grad.addColorStop(0, color + c0); grad.addColorStop(0.35, color + c1); grad.addColorStop(1, color + '00')
    g.fillStyle = grad
    g.fillRect(0, 0, 128, 128)
    const s = new THREE.Sprite(new THREE.SpriteMaterial({
      map: new THREE.CanvasTexture(c), transparent: true, opacity: 0, depthWrite: false, blending: pal().blend,
    }))
    s.scale.setScalar(r * 3)
    return s
  }

  private campColor(i: number) {
    const ci = this.answers[i].camp != null ? this.campIndex.get(this.answers[i].camp!) : undefined
    return ci === undefined ? DUST : new THREE.Color(this.colors[ci])
  }

  /** moveCam 为 false 时只换配色和布局（探索时切换"视角"用），镜头留在原处 */
  setStage(s: Stage, moveCam = true) {
    this.stage = s
    const free = (i: number) => this.answers[i].camp == null || !this.campIndex.has(this.answers[i].camp!)
    for (let i = 0; i < this.n; i++) {
      let c = this.campColor(i), a = 1, sz = this.baseSize(this.answers[i])
      const st = 'prop' in s ? this.answers[i].stances[s.prop] : undefined
      switch (s.kind) {
        case 'verdict': a = free(i) ? 0.18 : 0.4; break
        case 'planets': case 'explore': a = free(i) ? 0.35 : 1; break
        case 'time': {
          a = free(i) ? 0.35 : 1
          const lp = this.hub?.laneProp
          if (lp) { const v = this.answers[i].stances[lp]; c = v === 1 ? SUP.clone() : v === -1 ? OPP.clone() : DUST.clone(); a = v ? 1 : 0.3 }
          break
        }
        case 'consensus':
          if (st === 1) { c = WHITE; sz *= 1.35 } else a = 0.16
          break
        case 'crux':
          if (st === 1) { c = SUP; sz *= 1.35 } else if (st === -1) { c = OPP; sz *= 1.35 } else a = 0.12
          break
      }
      c.toArray(this.colT, i * 3)
      this.stageAlpha[i] = a
      this.stageSize[i] = sz
    }
    this.layout = s.kind === 'time' ? 'time' : 'planet'
    // 星按年份排开时，中心天体让开
    for (const o of this.hubParts) o.visible = s.kind !== 'time'
    // 星座连线：主航道亮、其余按关系被说出的次数定亮度；按年份排开时隐去
    for (const ln of this.links) {
      const { route, w } = ln.userData as { route: boolean; w: number }
      ;(ln.material as THREE.LineBasicMaterial).opacity = s.kind === 'time' ? 0 : route ? 0.85 : Math.min(0.6, 0.18 + w * 0.08)
    }
    const two = this.centers.length >= 2 && !this.hub && !this.cons
    this.fadeT = {
      orbit: s.kind === 'planets' || s.kind === 'explore' ? 0.28 : s.kind === 'verdict' ? 0.1 : s.kind === 'time' ? 0 : 0.08,
      bridge: s.kind === 'consensus' && two ? 0.7 : 0,
      fault: s.kind === 'crux' && two ? 0.35 : 0,
    }
    const cams: Record<Stage['kind'], typeof this.cam> = {
      verdict: { theta: 0.5, phi: 1.05, dist: 15, tx: 0, ty: 0, tz: 0 },
      planets: { theta: 0.15, phi: 1.2, dist: 11.5, tx: 0, ty: 0, tz: 0 },
      consensus: { theta: -0.1, phi: 1.3, dist: 11, tx: 0, ty: 0.6, tz: 0 },
      crux: { theta: 0, phi: 1.45, dist: 10.5, tx: 0, ty: 0, tz: 0 },
      time: { theta: 0, phi: 1.5, dist: 14, tx: 0, ty: 0, tz: 0 },
      explore: { theta: 0.35, phi: 1.15, dist: 12, tx: 0, ty: 0, tz: 0 },
    }
    if (moveCam) { this.stageCam = { ...cams[s.kind] }; this.focus(null) }
    else this.focus(null, false)
  }

  private campOf(i: number) {
    const c = this.answers[i].camp
    return c == null ? -1 : this.campIndex.get(c) ?? -1
  }

  /** 幕内聚焦：镜头推近，焦点以外的星暗下去。null 回到这一幕的全景 */
  focus(f: Focus, moveCam = true) {
    this.focusNow = f
    const b = this.stageCam
    let cam = { ...b }
    let mul = (_i: number) => 1
    if (f?.kind === 'camp' && this.centers[f.i]) {
      const c = this.centers[f.i]
      cam = { ...b, tx: c.x, ty: c.y + 0.1, tz: c.z, dist: 4.2 + this.radius[f.i] * 2.2, theta: b.theta + (c.x > 0 ? -0.3 : c.x < 0 ? 0.3 : 0) }
      mul = i => (this.campOf(i) === f.i ? 1 : 0.22)
    } else if (f?.kind === 'bridge') {
      cam = { ...b, ty: 1.1, dist: b.dist * 0.78, phi: b.phi - 0.08 }
    } else if (f?.kind === 'fault' || f?.kind === 'hub') {
      cam = { ...b, dist: b.dist * 0.66 }
    } else if (f?.kind === 'years') {
      cam = { ...b, tx: f.x, dist: b.dist * 0.62 }
      const [y0, y1] = this.yearRange
      mul = i => {
        const x = y1 === y0 ? 0 : -5 + ((this.years[i] - y0) / (y1 - y0)) * 10
        return Math.abs(x - f.x) < 3 ? 1 : 0.3
      }
    }
    for (let i = 0; i < this.n; i++) {
      const m = mul(i)
      this.alphaT[i] = this.stageAlpha[i] * m
      this.sizeT[i] = this.stageSize[i] * (m >= 1 && f ? 1.12 : 1) * (i === this.pinned ? 1.8 : 1)
    }
    if (moveCam) this.camT = cam
  }

  // ---- 探索模式 ----
  setExplore(on: boolean) {
    this.exploring = on
    this.pinned = -1
    if (on && !this.ship.visible) { this.ship.visible = true; this.ship.position.set(this.camT.tx + 2, this.camT.ty + 1.2, this.camT.tz + 1.5) }
    if (!on) this.ship.visible = false
    if (!on) this.canvas.style.cursor = ''
  }

  private target() { return new THREE.Vector3(this.camT.tx, this.camT.ty, this.camT.tz) }

  /** 朝屏幕上某一点缩放：那一点在缩放前后保持在鼠标下面 */
  zoomAt(clientX: number, clientY: number, factor: number) {
    const r = this.canvas.getBoundingClientRect()
    const ndc = new THREE.Vector2(((clientX - r.left) / r.width) * 2 - 1, -((clientY - r.top) / r.height) * 2 + 1)
    const t = this.target()
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(this.camera.getWorldDirection(new THREE.Vector3()), t)
    this.raycaster.setFromCamera(ndc, this.camera)
    const hit = this.raycaster.ray.intersectPlane(plane, new THREE.Vector3())
    const nd = THREE.MathUtils.clamp(this.camT.dist * factor, 2.2, 20)
    const k = 1 - nd / this.camT.dist
    if (hit) {
      this.camT.tx = THREE.MathUtils.clamp(this.camT.tx + (hit.x - t.x) * k, -8, 8)
      this.camT.ty = THREE.MathUtils.clamp(this.camT.ty + (hit.y - t.y) * k, -5, 5)
      this.camT.tz = THREE.MathUtils.clamp(this.camT.tz + (hit.z - t.z) * k, -8, 8)
    }
    this.camT.dist = nd
  }

  /** 以画面中央（视觉中心）为准缩放，给 +/- 按钮用 */
  zoomBy(factor: number) {
    const c = this.project(this.target())
    const r = this.canvas.getBoundingClientRect()
    this.zoomAt(r.left + c.x, r.top + c.y, factor)
  }

  /** 飞到某颗行星、某颗星，或回到全景 */
  flyTo(to: { camp: number } | { star: number } | 'overview') {
    if (to === 'overview') { this.pinned = -1; this.camT = { ...this.stageCam }; this.focus(null, false); return }
    if ('camp' in to) {
      const c = this.centers[to.camp]
      if (!c) return
      this.pinned = -1
      this.camT = { ...this.camT, tx: c.x, ty: c.y, tz: c.z, dist: 4.4 + this.radius[to.camp] * 1.6 }
    } else {
      const p = new THREE.Vector3().fromArray(this.pos, to.star * 3).applyMatrix4(this.points.matrixWorld)
      this.pinned = to.star
      this.camT = { ...this.camT, tx: p.x, ty: p.y, tz: p.z, dist: Math.min(this.camT.dist, 2.4) }
    }
    this.focus(null, false)
  }

  /** 某颗星在画布上的位置 */
  starScreen(i: number) {
    const p = this.project(new THREE.Vector3().fromArray(this.pos, i * 3).applyMatrix4(this.points.matrixWorld))
    return p.behind ? null : { x: p.x, y: p.y }
  }

  /** 左侧被文字栏/侧栏占去的宽度（窄屏传 0 和下移比例）；视图偏移在帧循环里缓动过去 */
  setInset(px: number, lift = 0) { this.insetT = px; this.liftT = lift }

  /** 不再盯着被点的那颗星（点空白处关掉星卡时用） */
  unpin() { this.pinned = -1; this.focus(null, false) }

  /** 0（最远）到 1（最近） */
  get zoom() { return 1 - (this.cam.dist - 2.2) / (20 - 2.2) }

  /** 镜头已经靠近的行星和星：近到一定程度，不用悬停也直接出信息卡 */
  peek() {
    const center = this.project(this.target())
    const h = this.canvas.clientHeight
    let camp: { i: number; x: number; y: number; r: number } | null = null
    let star: { i: number; x: number; y: number } | null = null
    if (this.cam.dist < 7.2) {
      let best = Infinity
      const right = new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 0)
      for (let i = 0; i < this.centers.length; i++) {
        const c = this.centers[i].clone().applyMatrix4(this.points.matrixWorld)
        const p = this.project(c)
        const d = Math.hypot(p.x - center.x, p.y - center.y)
        if (d < h * 0.32 && d < best && !p.behind) {
          const q = this.project(c.clone().addScaledVector(right, this.radius[i]))
          best = d; camp = { i, x: p.x, y: p.y, r: Math.hypot(q.x - p.x, q.y - p.y) }
        }
      }
    }
    if (this.cam.dist < 3.6 && this.layout === 'planet') {
      let best = 150
      const v = new THREE.Vector3()
      if (this.pinned >= 0) {
        const p = this.project(v.fromArray(this.pos, this.pinned * 3).applyMatrix4(this.points.matrixWorld))
        if (Math.hypot(p.x - center.x, p.y - center.y) < 160) star = { i: this.pinned, x: p.x, y: p.y }
      }
      if (!star) for (let i = 0; i < this.n; i++) {
        if (this.alphaT[i] < 0.3) continue
        const p = this.project(v.fromArray(this.pos, i * 3).applyMatrix4(this.points.matrixWorld))
        const d = Math.hypot(p.x - center.x, p.y - center.y)
        if (d < best && !p.behind) { best = d; star = { i, x: p.x, y: p.y } }
      }
    }
    return { camp, star, zoom: this.zoom }
  }

  private wheel = (e: WheelEvent) => {
    e.preventDefault()
    if (!this.exploring) { this.onWheelIdle(e.deltaY); return }
    const dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY
    this.zoomAt(e.clientX, e.clientY, Math.exp(THREE.MathUtils.clamp(dy, -120, 120) * 0.0022))
  }

  /** 焦点在画布上的位置和大小，给 HUD 准星定位 */
  focusScreen() {
    const f = this.focusNow
    if (!f) return null
    let c: THREE.Vector3, r: number
    if (f.kind === 'years') {
      c = new THREE.Vector3(f.x, 0, 0); r = 1.9
      const right = new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 0)
      const p = this.project(c), q = this.project(c.clone().addScaledVector(right, r))
      return { x: p.x, y: p.y, r: Math.hypot(q.x - p.x, q.y - p.y), kind: f.kind, i: -1 }
    }
    if (f.kind === 'camp') { if (!this.centers[f.i]) return null; c = this.centers[f.i].clone().applyMatrix4(this.points.matrixWorld); r = this.radius[f.i] * 0.95 }
    else if (f.kind === 'bridge') { if (!this.bridgeCurve) return null; c = this.bridgeCurve.getPoint(0.5); r = 0.45 }
    else { c = new THREE.Vector3(0, 0, 0); r = 1.2 }
    const right = new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 0)
    const p = this.project(c), q = this.project(c.clone().addScaledVector(right, r))
    return { x: p.x, y: p.y, r: Math.min(this.canvas.clientHeight * 0.36, Math.max(24, Math.hypot(q.x - p.x, q.y - p.y))), kind: f.kind, i: f.kind === 'camp' ? f.i : -1 }
  }

  /** 标签跟随行星一起转动，以星群中心为基准向上或向下偏移。 */
  campLabel(i: number, below: boolean) {
    const center = this.centers[i].clone().applyMatrix4(this.points.matrixWorld)
    center.y += below ? -1.9 : 1.9
    return this.project(center)
  }

  /** 世界坐标 → 画布像素，给 HTML 标签定位 */
  project(v: THREE.Vector3) {
    const p = v.clone().project(this.camera)
    return { x: (p.x + 1) / 2 * this.canvas.clientWidth, y: (1 - p.y) / 2 * this.canvas.clientHeight, behind: p.z > 1 }
  }

  /** 时间轴刻度的世界坐标 */
  yearAnchor(year: number) {
    const [y0, y1] = this.yearRange
    return new THREE.Vector3(y1 === y0 ? 0 : -5 + ((year - y0) / (y1 - y0)) * 10, -2.6, 0)
  }

  // 演示中：鼠标在哪颗星球上（时间幕里星按年份排开，没有星球，不算）
  private deckHover = -1
  private press: { x: number; y: number } | null = null
  onCampHover: (i: number, x: number, y: number) => void = () => {}
  onCampPick: (i: number) => void = () => {}
  onEmptyClick: () => void = () => {}
  private campAt(x: number, y: number) {
    if (this.layout !== 'planet') return -1
    const right = new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 0)
    let hit = -1, best = Infinity
    for (let i = 0; i < this.centers.length; i++) {
      const c = this.centers[i].clone().applyMatrix4(this.points.matrixWorld)
      const p = this.project(c), q = this.project(c.clone().addScaledVector(right, this.radius[i] * 1.15))
      const d = Math.hypot(p.x - x, p.y - y)
      if (!p.behind && d < Math.max(28, Math.hypot(q.x - p.x, q.y - p.y)) && d < best) { best = d; hit = i }
    }
    return hit
  }

  private move = (e: PointerEvent) => {
    const r = this.canvas.getBoundingClientRect()
    this.pointer.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1)
    if (!this.exploring) {
      const i = this.campAt(e.clientX - r.left, e.clientY - r.top)
      if (i !== this.deckHover || i >= 0) this.onCampHover(i, e.clientX - r.left, e.clientY - r.top)
      this.deckHover = i
      this.canvas.style.cursor = i >= 0 ? 'pointer' : ''
    }
    if (this.drag) {
      this.camT.theta = this.drag.theta - (e.clientX - this.drag.x) * 0.006
      this.camT.phi = THREE.MathUtils.clamp(this.drag.phi - (e.clientY - this.drag.y) * 0.004, 0.5, 1.6)
    }
  }
  // 触屏没有悬停态，按抬手位置寻找屏幕上最近的可见星，避免选中上一次悬停的回答。
  private starAt(e: PointerEvent) {
    const r = this.canvas.getBoundingClientRect()
    let nearest = -1, distance = e.pointerType === 'touch' ? 16 : 8
    for (let i = 0; i < this.answers.length; i++) {
      if (this.alpha[i] < 0.3) continue
      const p = this.starScreen(i)
      if (!p) continue
      const d = Math.hypot(p.x + r.left - e.clientX, p.y + r.top - e.clientY)
      if (d < distance) { nearest = i; distance = d }
    }
    return nearest
  }
  private down = (e: PointerEvent) => {
    if (!this.exploring) { this.press = { x: e.clientX, y: e.clientY }; return }
    this.drag = { x: e.clientX, y: e.clientY, theta: this.camT.theta, phi: this.camT.phi }
  }
  private up = (e: PointerEvent) => {
    // 演示中：按下和抬起都在同一颗星球上、几乎没移动，才算点了它（防误触）
    const pr = this.press
    this.press = null
    if (pr && !this.exploring && Math.hypot(e.clientX - pr.x, e.clientY - pr.y) < 5 && e.target === this.canvas) {
      const r = this.canvas.getBoundingClientRect()
      const i = this.campAt(e.clientX - r.left, e.clientY - r.top)
      const star = this.starAt(e)
      if (star >= 0) { this.onPick(this.answers[star], star); return }
      if (i >= 0) { this.deckHover = -1; this.canvas.style.cursor = ''; this.onCampHover(-1, 0, 0); this.onCampPick(i) }
      return
    }
    const d = this.drag
    this.drag = null
    if (d && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 4) {
      const star = e.pointerType === 'touch' ? this.starAt(e) : this.hovered
      if (star >= 0) this.onPick(this.answers[star], star)
      else if (e.target === this.canvas) this.onEmptyClick()
    }
  }
  private leave = () => { this.pointer.set(9, 9); if (this.deckHover >= 0) { this.deckHover = -1; this.onCampHover(-1, 0, 0) } }
  private hovered = -1

  private resize() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight
    if (!w || !h) return
    this.renderer.setSize(w, h, false)
    this.camera.aspect = w / h
    this.applyOffset()
    this.mat.uniforms.uScale.value = h * this.renderer.getPixelRatio() / 900
  }

  /** 宽屏：左边文字栏/侧栏占的宽度让出来；窄屏：文字在下半屏，画面往上挪 */
  private applyOffset() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight
    if (!w || !h) return
    this.camera.setViewOffset(w, h, -this.inset / 2, h * this.lift, w, h)
    this.camera.updateProjectionMatrix()
  }

  private tick() {
    this.timer.update()
    const t = this.timer.getElapsed()
    const target = this.layout === 'time' ? this.timePos : this.planetPos
    const k = 0.06
    for (let i = 0; i < this.n * 3; i++) {
      this.pos[i] += (target[i] - this.pos[i]) * k
      this.col[i] += (this.colT[i] - this.col[i]) * 0.08
    }
    for (let i = 0; i < this.n; i++) {
      this.alpha[i] += (this.alphaT[i] - this.alpha[i]) * 0.08
      this.size[i] += (this.sizeT[i] - this.size[i]) * 0.08
    }
    for (const name of ['position', 'tint', 'alpha', 'size']) this.geo.getAttribute(name).needsUpdate = true
    this.geo.computeBoundingSphere()

    // 行星缓慢自转（时间幕不转）
    if (this.layout === 'planet' && !this.drag && !this.exploring) this.points.rotation.y = Math.sin(t * 0.08) * 0.12
    else this.points.rotation.y *= 0.95

    for (const key of ['orbit', 'bridge', 'fault'] as const) this.fade[key] += (this.fadeT[key] - this.fade[key]) * 0.06
    for (const o of this.orbits) (o.material as THREE.LineBasicMaterial).opacity = this.fade.orbit
    for (const g of this.glows) g.material.opacity = this.fade.orbit * 0.55
    if (this.bridge && this.bridgeDot && this.bridgeCurve) {
      (this.bridge.material as THREE.LineBasicMaterial).opacity = this.fade.bridge
      this.bridgeCurve.getPoint((t * 0.25) % 1, this.bridgeDot.position)
      ;(this.bridgeDot.material as THREE.MeshBasicMaterial).opacity = this.fade.bridge
    }
    ;(this.fault.material as THREE.LineBasicMaterial).opacity = this.fade.fault * (0.75 + 0.25 * Math.sin(t * 3))

    if (this.inset < 0) { this.inset = this.arrive ? 0 : this.insetT; this.lift = this.liftT; this.applyOffset() }
    else if (Math.abs(this.insetT - this.inset) > 0.5 || Math.abs(this.liftT - this.lift) > 0.001) {
      this.inset += (this.insetT - this.inset) * 0.1; this.lift += (this.liftT - this.lift) * 0.1; this.applyOffset()
    }
    if (this.camera.fov !== 42) { this.camera.fov += (42 - this.camera.fov) * 0.03; if (Math.abs(42 - this.camera.fov) < 0.01) this.camera.fov = 42; this.camera.updateProjectionMatrix() }
    if (this.ship.visible) this.flyShip(t)
    for (const key of ['theta', 'phi', 'dist', 'tx', 'ty', 'tz'] as const) this.cam[key] += (this.camT[key] - this.cam[key]) * 0.045
    if (this.stage.kind === 'verdict' && !this.focusNow) this.camT.theta += 0.0012
    const { theta, phi, tx, ty, tz } = this.cam
    // 竖屏时画面窄，镜头拉远一些，两颗行星及其标签才放得下
    const dist = this.cam.dist * Math.max(1, (this.camera.aspect < 1 ? 1.18 : 0.9) / this.camera.aspect)
    this.camera.position.set(tx + dist * Math.sin(phi) * Math.sin(theta), ty + dist * Math.cos(phi), tz + dist * Math.sin(phi) * Math.cos(theta))
    this.camera.lookAt(tx, ty, tz)

    // 悬停：只在自由探索和时间幕里开
    if (this.exploring) {
      this.raycaster.setFromCamera(this.pointer, this.camera)
      const hit = this.raycaster.intersectObject(this.points)[0]
      const idx = hit?.index ?? -1
      if (idx !== this.hovered) {
        this.hovered = idx
        if (idx < 0) this.onHover(null)
        else {
          const v = new THREE.Vector3().fromArray(this.pos, idx * 3).applyMatrix4(this.points.matrixWorld)
          const p = this.project(v)
          this.onHover({ index: idx, answer: this.answers[idx], x: p.x, y: p.y })
        }
      }
      this.canvas.style.cursor = this.drag ? 'grabbing' : idx >= 0 ? 'pointer' : 'grab'
    } else if (this.hovered >= 0) {
      this.hovered = -1
      this.onHover(null)
      this.canvas.style.cursor = ''
    }
    this.renderer.render(this.scene, this.camera)
  }

  /** 飞船：平时停在镜头焦点右上方一点；有被点的星时飞过去，停在星的上方，刘看山挥手 */
  private flyShip(t: number) {
    const dt = 1 / 60
    let goal: THREE.Vector3
    if (this.pinned >= 0) goal = new THREE.Vector3().fromArray(this.pos, this.pinned * 3).applyMatrix4(this.points.matrixWorld).add(new THREE.Vector3(0, 0.2, 0))
    else { const k = this.cam.dist / 7; goal = new THREE.Vector3(this.cam.tx + 0.9 * k, this.cam.ty + 0.55 * k, this.cam.tz + 0.6 * k) }
    const d = goal.clone().sub(this.ship.position)
    const dist = d.length()
    const desired = d.normalize().multiplyScalar(Math.min(6, dist * 3))
    this.shipVel.lerp(desired, dist < 0.6 ? 0.25 : 0.08)
    this.ship.position.addScaledVector(this.shipVel, dt)
    this.ship.position.y += Math.sin(t * 2.2) * 0.0008
    const yaw = Math.atan2(this.shipVel.x, this.shipVel.z)
    if (this.shipVel.lengthSq() > 0.01) { let dy = yaw - this.ship.rotation.y; dy = Math.atan2(Math.sin(dy), Math.cos(dy)); this.ship.rotation.y += dy * 0.08 }
    this.ship.rotation.z += (-this.shipVel.x * 0.08 - this.ship.rotation.z) * 0.1
    const arrived = this.pinned >= 0 && dist < 0.05
    if (arrived && this.shipAt !== this.pinned) { this.shipAt = this.pinned; this.onShipArrive() }
    if (this.pinned < 0) this.shipAt = -1
    const k = this.pilot
    k.armR.rotation.z += ((arrived ? 2.3 + Math.sin(t * 14) * 0.3 : 0.1) - k.armR.rotation.z) * 0.2
    k.body.position.y = Math.sin(t * 3) * 0.02
  }

  /** 飞船是否已经停在被点的那颗星旁边 */
  get shipDocked() { return this.pinned >= 0 && this.shipAt === this.pinned }

  dispose() {
    this.renderer.setAnimationLoop(null)
    this.ro.disconnect()
    window.removeEventListener('pointerup', this.up)
    this.canvas.removeEventListener('wheel', this.wheel)
    this.renderer.dispose()
  }
}
