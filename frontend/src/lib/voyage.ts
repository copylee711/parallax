// 巡星（规格 05 §6）：分析过程画成刘看山开着飞船，一颗颗拜访读到的回答。
// 画面里每个动作都对应真实事件：想怎么搜、检索 → 追尾视角向前巡航（见 cruise.ts），每个时间片迎来一颗行星，
// 每读到一个回答收下一颗光点；检索结束后减速、镜头拉高退远，变回星云图；读完一个回答的观点 → 那颗星吐出光点；
// 归纳命题 → 光点汇向命题锚点；判立场 → 星与锚点连线；分阵营 → 星被拉成左右两团，飞船退到远处。
import * as THREE from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { Cruise } from './cruise'
import { buildKanshan } from './kanshan'
import { FRAG, gauss, rand, VERT } from './starScene'

export const BAND_KEYS = ['2012-2015', '2016-2018', '2019-2020', '2021-2022', '2023-2024', 'recent']
export type Phase = 'rewrite' | 'retrieve' | 'claims' | 'props' | 'stance' | 'camps' | 'failed'

const MAX_STARS = 160
const MAX_SPARKS = 700
const TRAIL = 60
const LINKS = 96
const HOVER = new THREE.Vector3(0, 0.45, 0)   // 飞船停在星的上方一点

type Stop = { kind: 'star'; i: number; spark: boolean } | { kind: 'anchor'; i: number } | { kind: 'point'; p: THREE.Vector3 }

/** 锚点用的贴图：一个细圆环加中心亮点，代替 PointsMaterial 默认的方块 */
function ringTexture() {
  const c = document.createElement('canvas')
  c.width = c.height = 64
  const g = c.getContext('2d')!
  g.strokeStyle = '#fff'; g.lineWidth = 3
  g.beginPath(); g.arc(32, 32, 22, 0, Math.PI * 2); g.stroke()
  const glow = g.createRadialGradient(32, 32, 0, 32, 32, 12)
  glow.addColorStop(0, 'rgba(255,255,255,1)'); glow.addColorStop(1, 'rgba(255,255,255,0)')
  g.fillStyle = glow; g.fillRect(0, 0, 64, 64)
  const t = new THREE.CanvasTexture(c)
  t.colorSpace = THREE.SRGBColorSpace
  return t
}

export class Voyage {
  private renderer: THREE.WebGLRenderer
  private scene = new THREE.Scene()
  private camera = new THREE.PerspectiveCamera(54, 1, 0.1, 420)
  private canvas: HTMLCanvasElement
  private ro: ResizeObserver
  private timer = new THREE.Timer()

  // 星
  private ids: string[] = []
  private index = new Map<string, number>()
  private home: THREE.Vector3[] = []      // 按年份排开的位置
  private cluster: THREE.Vector3[] = []   // 分阵营时被拉过去的位置
  private sPos = new Float32Array(MAX_STARS * 3)
  private sCol = new Float32Array(MAX_STARS * 3)
  private sAlpha = new Float32Array(MAX_STARS)
  private sSize = new Float32Array(MAX_STARS)
  private sAlphaT = new Float32Array(MAX_STARS)
  private sSizeT = new Float32Array(MAX_STARS)
  private starGeo = new THREE.BufferGeometry()

  // 观点光点
  private kPos = new Float32Array(MAX_SPARKS * 3)
  private kCol = new Float32Array(MAX_SPARKS * 3)
  private kAlpha = new Float32Array(MAX_SPARKS)
  private kSize = new Float32Array(MAX_SPARKS)
  private kVel: THREE.Vector3[] = []
  private kAnchor = new Int16Array(MAX_SPARKS).fill(-1)
  private kN = 0
  private sparkGeo = new THREE.BufferGeometry()

  // 命题锚点与立场连线
  private anchors: THREE.Vector3[] = []
  private anchorPts: THREE.Points
  private links: THREE.LineSegments
  private linkN = 0

  // 飞船、航迹、航线
  private ship = new THREE.Group()
  private pilot = buildKanshan()
  private trail: THREE.Line
  private trailPos = new Float32Array(TRAIL * 3)
  private trailCol = new Float32Array(TRAIL * 3)
  private queue: Stop[] = []
  private target: THREE.Vector3 | null = null
  private current: Stop | null = null
  private dwell = 0
  private vel = new THREE.Vector3()
  private revisit = 0
  private phase: Phase = 'rewrite'
  private cruise = new Cruise()
  private camPos = new THREE.Vector3(1, 0.6, 21)
  private camLook = new THREE.Vector3(0, -0.4, 2)
  private cruiseAmt = 1
  private stance = 0
  onVisit: (id: string) => void = () => {}

  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true })
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    const pmrem = new THREE.PMREMGenerator(this.renderer)
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture
    const key = new THREE.DirectionalLight(0xffffff, 1.2)
    key.position.set(3, 5, 6)
    this.scene.add(key)

    const pointsMat = () => new THREE.ShaderMaterial({
      vertexShader: VERT, fragmentShader: FRAG, transparent: true, depthWrite: false,
      blending: THREE.AdditiveBlending, uniforms: { uScale: { value: 1 } },
    })
    for (const [geo, pos, col, alpha, size] of [
      [this.starGeo, this.sPos, this.sCol, this.sAlpha, this.sSize],
      [this.sparkGeo, this.kPos, this.kCol, this.kAlpha, this.kSize],
    ] as const) {
      geo.setAttribute('position', new THREE.BufferAttribute(pos, 3))
      geo.setAttribute('tint', new THREE.BufferAttribute(col, 3))
      geo.setAttribute('alpha', new THREE.BufferAttribute(alpha, 1))
      geo.setAttribute('size', new THREE.BufferAttribute(size, 1))
      geo.setDrawRange(0, 0)
      const pts = new THREE.Points(geo, pointsMat())
      pts.frustumCulled = false
      this.scene.add(pts)
    }
    for (let i = 0; i < MAX_SPARKS; i++) this.kVel.push(new THREE.Vector3())

    // 背景星
    const r = rand('voyage-sky'), m = 700, bp = new Float32Array(m * 3)
    for (let i = 0; i < m; i++) {
      const th = r() * Math.PI * 2, ph = Math.acos(2 * r() - 1), d = 40 + r() * 40
      bp[i * 3] = d * Math.sin(ph) * Math.cos(th); bp[i * 3 + 1] = d * Math.cos(ph); bp[i * 3 + 2] = d * Math.sin(ph) * Math.sin(th)
    }
    const bg = new THREE.BufferGeometry()
    bg.setAttribute('position', new THREE.BufferAttribute(bp, 3))
    this.scene.add(new THREE.Points(bg, new THREE.PointsMaterial({ color: 0x8b949e, size: 1.2, sizeAttenuation: false, transparent: true, opacity: 0.45 })))

    // 锚点
    const ag = new THREE.BufferGeometry()
    ag.setAttribute('position', new THREE.BufferAttribute(new Float32Array(40 * 3), 3))
    ag.setDrawRange(0, 0)
    this.anchorPts = new THREE.Points(ag, new THREE.PointsMaterial({ color: 0xe6edf3, size: 22, sizeAttenuation: false, map: ringTexture(), transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending }))
    this.scene.add(this.anchorPts)
    const lg = new THREE.BufferGeometry()
    lg.setAttribute('position', new THREE.BufferAttribute(new Float32Array(LINKS * 6), 3))
    lg.setDrawRange(0, 0)
    this.links = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ color: 0xe6edf3, transparent: true, opacity: 0.12, blending: THREE.AdditiveBlending }))
    this.scene.add(this.links)

    // 巡航：收下一个回答 → 星图上对应的那颗星亮起
    this.scene.add(this.cruise.group)
    this.cruise.onCollect = id => {
      const i = this.index.get(id)
      if (i !== undefined) { this.sAlphaT[i] = 1; this.sSize[i] = 620 }
      this.onVisit(id)
    }

    // 航迹
    const tg = new THREE.BufferGeometry()
    tg.setAttribute('position', new THREE.BufferAttribute(this.trailPos, 3))
    tg.setAttribute('color', new THREE.BufferAttribute(this.trailCol, 3))
    this.trail = new THREE.Line(tg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, blending: THREE.AdditiveBlending }))
    this.trail.frustumCulled = false
    this.scene.add(this.trail)

    this.buildShip()
    this.ship.position.set(0, -0.6, 16)
    for (let i = 0; i < TRAIL; i++) this.ship.position.toArray(this.trailPos, i * 3)
    this.scene.add(this.ship)

    this.camera.position.copy(this.camPos)
    this.ro = new ResizeObserver(() => this.resize())
    this.ro.observe(canvas)
    this.resize()
    this.renderer.setAnimationLoop(() => this.tick())
  }

  /** 飞船：一只扁碟，玻璃罩里坐着刘看山；底部一圈舷灯。只用黑白灰 */
  private buildShip() {
    const hullMat = new THREE.MeshStandardMaterial({ color: 0x2a2f36, roughness: 0.45, metalness: 0.6 })
    const rimMat = new THREE.MeshStandardMaterial({ color: 0xd0d7de, roughness: 0.35, metalness: 0.4 })
    const hull = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 16), hullMat)
    hull.scale.set(1, 0.22, 1)
    this.ship.add(hull)
    const rim = new THREE.Mesh(new THREE.TorusGeometry(1, 0.05, 10, 64), rimMat)
    rim.rotation.x = Math.PI / 2
    this.ship.add(rim)
    for (let i = 0; i < 10; i++) {
      const a = (i / 10) * Math.PI * 2
      const light = new THREE.Mesh(new THREE.SphereGeometry(0.045, 8, 6), new THREE.MeshBasicMaterial({ color: 0xf0f6fc }))
      light.position.set(Math.cos(a) * 0.82, -0.12, Math.sin(a) * 0.82)
      this.ship.add(light)
    }
    const dome = new THREE.Mesh(new THREE.SphereGeometry(0.62, 40, 20, 0, Math.PI * 2, 0, Math.PI / 2),
      new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.05, transmission: 0.9, thickness: 0.1, transparent: true, opacity: 0.35 }))
    dome.position.y = 0.12
    this.ship.add(dome)
    const pilot = this.pilot.root
    pilot.scale.setScalar(0.42)
    pilot.position.set(0, 0.36, 0)
    this.ship.add(pilot)
    this.ship.scale.setScalar(0.55)
  }

  private bandCenter(b: number) {
    return new THREE.Vector3(-6 + b * 2.4, 0, -(5 - b) * 0.7)
  }

  /** 读到一个回答：它作为一颗星出现在所属时间片的区域，排进飞船的航线 */
  addStar(id: string, band: string) {
    if (this.index.has(id) || this.ids.length >= MAX_STARS) return
    const i = this.ids.length
    const found = BAND_KEYS.indexOf(band)
    const b = found >= 0 ? found : BAND_KEYS.length - 1   // 不认识的时间片当作近一年
    const r = rand(id)
    const p = this.bandCenter(b).add(new THREE.Vector3((r() - 0.5) * 1.9, gauss(r) * 0.8, gauss(r) * 0.9))
    this.ids.push(id); this.index.set(id, i); this.home.push(p)
    this.cluster.push(new THREE.Vector3((r() < 0.5 ? -3 : 3) + gauss(r) * 0.75, gauss(r) * 0.6, gauss(r) * 0.75))
    p.toArray(this.sPos, i * 3)
    new THREE.Color('#e6edf3').toArray(this.sCol, i * 3)
    this.sAlpha[i] = 0; this.sAlphaT[i] = 0.5
    this.sSize[i] = 0; this.sSizeT[i] = 330
    this.starGeo.setDrawRange(0, this.ids.length)
    if (this.cruising) this.cruise.addAnswer(id)
    else this.queue.push({ kind: 'star', i, spark: false })
  }

  private get cruising() { return this.phase === 'rewrite' || this.phase === 'retrieve' }

  /** 检索进入一个新的时间片 */
  enterBand(band: string) { if (this.cruising) this.cruise.enterBand(band) }

  /** 巡航时当前年份行星的位置，给年份标签用 */
  planetLabel() { return this.cruise.bandPlanetScreen(this.camera, this.canvas.clientWidth, this.canvas.clientHeight) }

  /** 读完 n 个回答的观点：飞船再巡 n 颗星，每颗吐出光点 */
  readClaims(n: number) {
    for (let k = 0; k < n && this.ids.length; k++) {
      this.queue.push({ kind: 'star', i: this.revisit % this.ids.length, spark: true })
      this.revisit++
    }
  }

  setProps(n: number) {
    const count = Math.min(n, 40)
    if (count === this.anchors.length) return
    const attr = this.anchorPts.geometry.getAttribute('position') as THREE.BufferAttribute
    for (let i = this.anchors.length; i < count; i++) {
      const cols = Math.min(count, 8), row = Math.floor(i / 8)
      const p = new THREE.Vector3(-4.2 + ((i % 8) / Math.max(1, cols - 1)) * 8.4, 2.5 + row * 0.85, -1.2)
      this.anchors.push(p)
      attr.setXYZ(i, p.x, p.y, p.z)
    }
    attr.needsUpdate = true
    this.anchorPts.geometry.setDrawRange(0, count)
    // 光点一颗颗被分给锚点
    for (let s = 0; s < this.kN; s++) if (this.kAnchor[s] < 0) this.kAnchor[s] = s % count
    if (this.phase === 'props') this.queue.push({ kind: 'anchor', i: count - 1 })
  }

  setStance(progress: number) {
    this.stance = progress
    if (!this.anchors.length || !this.ids.length) return
    const want = Math.min(LINKS, Math.round(progress * LINKS))
    const attr = this.links.geometry.getAttribute('position') as THREE.BufferAttribute
    for (let k = this.linkN; k < want; k++) {
      const r = rand('l' + k)
      const s = this.home[Math.floor(r() * this.home.length)], a = this.anchors[Math.floor(r() * this.anchors.length)]
      attr.setXYZ(k * 2, s.x, s.y, s.z)
      attr.setXYZ(k * 2 + 1, a.x, a.y, a.z)
    }
    if (want > this.linkN) {
      attr.needsUpdate = true
      this.linkN = want
      this.links.geometry.setDrawRange(0, want * 2)
      // 飞船在锚点之间穿梭
      if (this.queue.length < 2) this.queue.push({ kind: 'anchor', i: Math.floor(rand('a' + want)() * this.anchors.length) })
    }
  }

  setPhase(p: Phase) {
    if (p === this.phase) return
    this.phase = p
    if (p === 'camps') {
      this.queue = [{ kind: 'point', p: new THREE.Vector3(0, -0.4, 4.2) }]
    }
  }

  /** 飞船在画布上的位置，给气泡定位 */
  shipScreen() {
    const v = this.ship.position.clone().add(new THREE.Vector3(0, 0.5, 0)).project(this.camera)
    return { x: (v.x + 1) / 2 * this.canvas.clientWidth, y: (1 - v.y) / 2 * this.canvas.clientHeight }
  }

  anchorScreen(i: number) {
    const a = this.anchors[i]
    if (!a) return null
    const v = a.clone().project(this.camera)
    return { x: (v.x + 1) / 2 * this.canvas.clientWidth, y: (1 - v.y) / 2 * this.canvas.clientHeight }
  }

  /** 正在拜访的锚点编号，给命题标签用 */
  get visitingAnchor() { return this.current?.kind === 'anchor' ? this.current.i : -1 }

  private spawnSparks(i: number) {
    const base = new THREE.Vector3().fromArray(this.sPos, i * 3)
    const r = rand(this.ids[i] + this.kN)
    const n = 2 + Math.floor(r() * 3)
    for (let k = 0; k < n && this.kN < MAX_SPARKS; k++) {
      const s = this.kN++
      base.toArray(this.kPos, s * 3)
      this.kVel[s].set((r() - 0.5) * 0.5, 0.35 + r() * 0.5, (r() - 0.5) * 0.5)
      new THREE.Color('#c9d1d9').toArray(this.kCol, s * 3)
      this.kAlpha[s] = 0.9; this.kSize[s] = 130
      this.kAnchor[s] = this.anchors.length ? s % this.anchors.length : -1
    }
    this.sparkGeo.setDrawRange(0, this.kN)
  }

  private stopPos(s: Stop) {
    if (s.kind === 'star') return new THREE.Vector3().fromArray(this.sPos, s.i * 3).add(HOVER)
    if (s.kind === 'anchor') return this.anchors[s.i].clone().add(new THREE.Vector3(0, 0.5, 0.4))
    return s.p.clone()
  }

  private arrive(s: Stop) {
    if (s.kind !== 'star') return
    this.sAlphaT[s.i] = 1
    this.sSize[s.i] = 620   // 被拜访时闪一下
    if (s.spark) this.spawnSparks(s.i)
    else this.onVisit(this.ids[s.i])
  }

  private resize() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight
    if (!w || !h) return
    this.renderer.setSize(w, h, false)
    this.camera.aspect = w / h
    this.camera.updateProjectionMatrix()
    const scale = h * this.renderer.getPixelRatio() / 900
    this.scene.traverse(o => {
      const m = (o as THREE.Points).material as THREE.ShaderMaterial
      if (m?.uniforms?.uScale) m.uniforms.uScale.value = scale
    })
    this.cruise.setScale(scale)
  }

  private tick() {
    this.timer.update()
    const dt = Math.min(0.05, this.timer.getDelta()), t = this.timer.getElapsed()
    const ph = this.phase

    // 巡航：飞船定在镜头前方，左右轻摆；世界往后流
    const cruising = this.cruising
    this.cruiseAmt += ((cruising ? 1 : 0) - this.cruiseAmt) * Math.min(1, dt * (cruising ? 2 : 1.8))
    this.cruise.target = ph === 'retrieve' ? 52 : ph === 'rewrite' ? 10 : 0
    this.cruise.visible = this.cruiseAmt
    if (cruising) {
      const sway = this.camera.aspect < 1 ? 0.35 : 1.3   // 竖屏左右摆幅小一点，别甩出画面
      const goal = new THREE.Vector3(Math.sin(t * 0.55) * sway, -0.6 + Math.sin(t * 1.2) * 0.3, 16)
      const prev = this.ship.position.clone()
      this.ship.position.lerp(goal, Math.min(1, dt * 3))
      this.vel.copy(this.ship.position).sub(prev).divideScalar(Math.max(dt, 1e-3))
      this.queue = []
      this.target = null
    }
    this.cruise.update(dt, t, this.ship.position)
    this.ship.scale.setScalar(0.55 * (1 + this.cruise.flash * 0.12))

    // 飞船：排队越长飞得越快，跟上真实进度
    if (!cruising && !this.target && this.queue.length) {
      this.current = this.queue.shift()!
      this.target = this.stopPos(this.current)
    }
    if (this.target) {
      const d = this.target.clone().sub(this.ship.position)
      const dist = d.length()
      const speed = 4 + this.queue.length * 1.6
      if (dist < 0.06) {
        if (this.dwell === 0) this.arrive(this.current!)
        this.dwell += dt
        if (this.dwell > (this.queue.length > 4 ? 0.04 : 0.22)) { this.target = null; this.dwell = 0 }
      } else {
        // 越近越慢、转向越快，避免冲过头在星旁边绕圈
        const desired = d.normalize().multiplyScalar(Math.min(speed, dist * 3.2))
        this.vel.lerp(desired, Math.min(1, dt * (dist < 1 ? 16 : 7)))
        this.ship.position.addScaledVector(this.vel, dt)
      }
    } else {
      this.vel.multiplyScalar(0.9)
    }
    // 机身朝向与倾斜；悬停时轻轻上下浮动
    // 巡航时机头朝前（-z），侧过一点让人看见驾驶舱里的刘看山
    const yaw = cruising ? Math.PI - 0.55 : Math.atan2(this.vel.x, this.vel.z)
    if (cruising || this.vel.lengthSq() > 0.01) {
      let d = yaw - this.ship.rotation.y
      d = Math.atan2(Math.sin(d), Math.cos(d))
      this.ship.rotation.y += d * 0.08
    }
    this.ship.rotation.z += (-this.vel.x * (cruising ? 0.18 : 0.05) - this.ship.rotation.z) * 0.1
    this.ship.rotation.x += (this.vel.z * 0.04 - this.ship.rotation.x) * 0.1
    this.ship.position.y += Math.sin(t * 2.2) * 0.0015
    // 驾驶员：看着前方；拜访时挥一下手
    const k = this.pilot
    k.armR.rotation.z += ((this.dwell > 0 ? 2.3 + Math.sin(t * 14) * 0.3 : 0.1) - k.armR.rotation.z) * 0.2
    k.body.position.y = Math.sin(t * 3) * 0.02

    // 航迹；巡航时尾迹随世界一起往后流
    const flow = this.cruise.speed * dt
    if (flow > 0.001) for (let i = 0; i < TRAIL; i++) this.trailPos[i * 3 + 2] += flow
    this.trailPos.copyWithin(3, 0, (TRAIL - 1) * 3)
    this.ship.position.toArray(this.trailPos, 0)
    for (let i = 0; i < TRAIL; i++) {
      const f = (1 - i / TRAIL) * 0.55
      this.trailCol[i * 3] = f; this.trailCol[i * 3 + 1] = f; this.trailCol[i * 3 + 2] = f * 1.05
    }
    this.trail.geometry.getAttribute('position').needsUpdate = true
    this.trail.geometry.getAttribute('color').needsUpdate = true
    ;(this.trail.material as THREE.LineBasicMaterial).opacity = 1 - this.cruiseAmt   // 巡航时世界在流，尾迹会拖到镜头后面，先藏起来

    // 星：被拜访过的保持亮；读观点之后整体淡一些；分阵营时被拉成两团
    const n = this.ids.length
    const dim = ph === 'props' || ph === 'stance' ? 0.4 : 1
    for (let i = 0; i < n; i++) {
      const goal = ph === 'camps' ? this.cluster[i] : this.home[i]
      this.sPos[i * 3] += (goal.x - this.sPos[i * 3]) * 0.03
      this.sPos[i * 3 + 1] += (goal.y - this.sPos[i * 3 + 1]) * 0.03
      this.sPos[i * 3 + 2] += (goal.z - this.sPos[i * 3 + 2]) * 0.03
      const a = this.sAlphaT[i] >= 1 ? (ph === 'camps' ? 1 : 0.85 * dim) : this.sAlphaT[i]
      this.sAlpha[i] += (a - this.sAlpha[i]) * 0.08
      this.sSize[i] += (this.sSizeT[i] - this.sSize[i]) * 0.08
    }
    for (const name of ['position', 'alpha', 'size', 'tint']) this.starGeo.getAttribute(name).needsUpdate = true

    // 光点：先在星的上方飘一会儿；有了命题后飘向各自的锚点并熄灭
    for (let s = 0; s < this.kN; s++) {
      const a = this.kAnchor[s]
      if ((ph === 'props' || ph === 'stance' || ph === 'camps') && a >= 0 && this.anchors[a]) {
        const tgt = this.anchors[a]
        const ix = s * 3
        this.kPos[ix] += (tgt.x - this.kPos[ix]) * 0.035
        this.kPos[ix + 1] += (tgt.y - this.kPos[ix + 1]) * 0.035
        this.kPos[ix + 2] += (tgt.z - this.kPos[ix + 2]) * 0.035
        this.kAlpha[s] *= 0.985
      } else {
        const v = this.kVel[s]
        this.kPos[s * 3] += v.x * dt; this.kPos[s * 3 + 1] += v.y * dt; this.kPos[s * 3 + 2] += v.z * dt
        v.multiplyScalar(0.97)
        this.kAlpha[s] += (0.55 - this.kAlpha[s]) * 0.02
      }
    }
    for (const name of ['position', 'alpha', 'size', 'tint']) this.sparkGeo.getAttribute(name).needsUpdate = true

    // 航线、锚点、连线的显隐
    const fade = (m: THREE.Material & { opacity: number }, v: number) => { m.opacity += (v - m.opacity) * 0.05 }
    fade(this.anchorPts.material as THREE.PointsMaterial, ph === 'props' || ph === 'stance' ? 0.95 : 0)
    fade(this.links.material as THREE.LineBasicMaterial, ph === 'stance' ? 0.05 + this.stance * 0.06 : 0)

    // 镜头：巡航时追在飞船后上方，视野放宽；之后拉高退远到星云图的固定机位，只轻轻跟一下飞船
    const narrow = this.camera.aspect < 1 ? 0.9 / this.camera.aspect : 1
    const sp = this.ship.position
    const wantPos = cruising
      ? new THREE.Vector3(sp.x * 0.55 + (narrow > 1 ? 0.3 : 1.1), sp.y + 1.05, sp.z + 4.4 + (narrow - 1) * 2.5)
      : new THREE.Vector3(sp.x * 0.25, 2.6, (ph === 'camps' ? 15.5 : 13.5) * narrow)
    const wantLook = cruising ? new THREE.Vector3(sp.x * 0.3, sp.y + 0.15, sp.z - 14) : new THREE.Vector3(sp.x * 0.15, 0.6, 0)
    const k2 = cruising ? 0.08 : 0.025
    this.camPos.lerp(wantPos, k2)
    this.camLook.lerp(wantLook, k2)
    this.camera.position.copy(this.camPos)
    this.camera.lookAt(this.camLook)
    const fov = 40 + this.cruiseAmt * (14 + this.cruise.speed * 0.12)
    if (Math.abs(fov - this.camera.fov) > 0.05) { this.camera.fov = fov; this.camera.updateProjectionMatrix() }
    this.renderer.render(this.scene, this.camera)
  }

  dispose() {
    this.renderer.setAnimationLoop(null)
    this.ro.disconnect()
    this.renderer.dispose()
  }
}
