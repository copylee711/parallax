// 3D 刘看山（05 §5）：照官方三视图用基本几何体拼出来，不加载模型文件。
// 身体是圆角柱，两只耳朵，大黑鼻子，两个小黑眼，细胳膊短腿，背后一个白尾巴。
import * as THREE from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { buildSaucer } from './ship'

export type Mood = 'idle' | 'wave' | 'point' | 'look' | 'sleep'
  // 首页互动（规格 05 §5.1）
  | 'hop' | 'spin' | 'shy' | 'grumpy' | 'cheer' | 'peek' | 'dangle' | 'balance' | 'land'
  | 'stretch' | 'scan' | 'lookaround' | 'ride'

/** 做完一遍自动回到 idle 的动作及其时长（秒） */
const ONESHOT: Partial<Record<Mood, number>> = {
  wave: 1.8, point: 2.4, hop: 0.6, spin: 0.9, shy: 1.6, grumpy: 2.2, cheer: 1.5, land: 0.45,
  stretch: 2.2, scan: 3.6, lookaround: 2.6,
}
/** 闲着时随机做的小动作 */
const FIDGETS: Mood[] = ['scan', 'stretch', 'hop', 'lookaround']
const lerp = THREE.MathUtils.lerp
const ease = (k: number) => (k < 0 ? 0 : k > 1 ? 1 : k * k * (3 - 2 * k))
const arc = (k: number) => Math.max(0, Math.sin(Math.min(Math.max(k, 0), 1) * Math.PI))

export class Kanshan {
  private renderer: THREE.WebGLRenderer
  private scene = new THREE.Scene()
  private camera = new THREE.PerspectiveCamera(28, 1, 0.1, 50)
  private root = new THREE.Group()     // 整体：跟随鼠标转向
  private body = new THREE.Group()     // 身体：浮动、点头
  private armL = new THREE.Group()
  private armR = new THREE.Group()
  private legs: THREE.Group[] = []
  private eyes: THREE.Mesh[] = []
  private scope = new THREE.Group()   // 望远镜：只在 look / scan 时展开
  private target = new THREE.Vector2()
  private look = new THREE.Vector2()
  private gaze: THREE.Vector2 | null = null   // 外部指定的注视方向（打字时看输入框），优先于鼠标
  private mood: Mood = 'idle'
  private moodAt = 0
  private nextBlink = 2
  private nextFidget = 14
  private timer = new THREE.Timer()
  private now = 0
  private ro: ResizeObserver
  private io: IntersectionObserver | null = null
  private onScreen = true
  private running = false
  private onVisibility = () => this.schedule()
  private baseY = 0.25
  private yaw = 0          // 动作附加的转身角
  private sway = 0         // 外部给的晃动量（拖动、滚动、游戏里跑动的速度），-1..1
  private swayS = 0
  private hovered = false
  private saucer: THREE.Group | null = null   // 被扔下去后坐飞船回家（规格 05 §5.1）
  private riding = false
  private reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
  private onMove = (e: PointerEvent) => {
    const r = this.canvas.getBoundingClientRect()
    // 以小助手自己的位置为原点，算鼠标的方向
    this.target.set(
      THREE.MathUtils.clamp((e.clientX - (r.left + r.width / 2)) / 600, -1, 1),
      THREE.MathUtils.clamp((e.clientY - (r.top + r.height / 2)) / 600, -1, 1),
    )
    if (this.mood === 'sleep') this.setMood('idle')
    this.idleSince = this.now
  }
  private idleSince = 0

  private canvas: HTMLCanvasElement

  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true })
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5))
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    const pmrem = new THREE.PMREMGenerator(this.renderer)
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture
    const key = new THREE.DirectionalLight(0xffffff, 1.4)
    key.position.set(2, 3, 4)
    this.scene.add(key)

    this.camera.position.set(0, 0.2, 7.2)
    this.camera.lookAt(0, -0.1, 0)
    this.build()
    this.scene.add(this.root)

    this.ro = new ResizeObserver(() => this.resize())
    this.ro.observe(canvas)
    this.resize()
    window.addEventListener('pointermove', this.onMove)
    // 滚出视口或标签页隐藏时停止渲染（规格 05 §8）
    if ('IntersectionObserver' in window) {
      this.io = new IntersectionObserver(([e]) => { this.onScreen = e.isIntersecting; this.schedule() })
      this.io.observe(canvas)
    }
    document.addEventListener('visibilitychange', this.onVisibility)
    this.schedule()
  }

  private schedule() {
    const want = this.onScreen && !document.hidden
    if (want === this.running) return
    this.running = want
    if (want) this.timer.reset()   // 暂停期间不算时间，回来时不跳帧
    this.renderer.setAnimationLoop(want ? () => this.tick() : null)
  }

  private build() {
    const k = buildKanshan()
    this.root = k.root; this.body = k.body; this.armL = k.armL; this.armR = k.armR; this.eyes = k.eyes; this.scope = k.scope; this.legs = k.legs
    this.baseY = this.root.position.y
  }

  get current(): Mood { return this.mood }

  setMood(m: Mood) {
    // 被拎着时不被别的动作打断（松手时外部切到 land）
    if (this.mood === 'dangle' && !['land', 'idle', 'dangle', 'ride'].includes(m)) return
    this.mood = m
    this.moodAt = this.now
    this.idleSince = this.now
  }
  /** 打字时看向输入框：给一个注视方向（-1..1），null 恢复跟随鼠标 */
  setGaze(x: number | null, y = 0) { this.gaze = x == null ? null : new THREE.Vector2(x, y) }
  /** 拖动、滚动或跑动的速度，用来让身体摆 */
  setSway(v: number) { this.sway = THREE.MathUtils.clamp(v, -1, 1) }
  setHover(h: boolean) { this.hovered = h; if (h) this.idleSince = this.now }
  /** 叫飞船：脚下飞来一只飞碟，站上去；false 时飞碟收走 */
  ride(on: boolean) {
    if (on && !this.saucer) {
      const { group, pilot } = buildSaucer()
      group.remove(pilot.root)   // 飞船自带的小驾驶员不要，刘看山本人站上去
      group.scale.setScalar(0.001)
      group.position.y = -1.32
      this.saucer = group
      this.scene.add(group)
    }
    this.riding = on
    if (on) this.setMood('ride')
  }

  private resize() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight
    if (!w || !h) return
    this.renderer.setSize(w, h, false)
    this.camera.aspect = w / h
    this.camera.updateProjectionMatrix()
  }

  private tick() {
    this.timer.update()
    const t = this.now = this.timer.getElapsed()
    const dur = ONESHOT[this.mood]
    if (dur && t - this.moodAt > dur) this.setMood('idle')
    // 一分钟没动静就打瞌睡；闲着 10–20 秒随机做个小动作（减少动效时不做）
    if (this.mood === 'idle' && t - this.idleSince > 60) this.setMood('sleep')
    else if (this.mood === 'idle' && !this.hovered && !this.reduced && t > this.nextFidget && t - this.idleSince > 8) {
      this.setMood(FIDGETS[Math.floor(Math.random() * FIDGETS.length)])
    }
    if (this.mood !== 'idle' && this.mood !== 'sleep') this.nextFidget = Math.max(this.nextFidget, t + 10 + Math.random() * 10)
    const m = this.mood
    const since = t - this.moodAt
    this.swayS = lerp(this.swayS, this.sway, 0.12)
    const sw = this.reduced ? 0 : this.swayS

    // 视线：睡觉低头；打字看输入框；张望、扫视、转圈有自己的转身
    const sleeping = m === 'sleep'
    const want = sleeping ? new THREE.Vector2(0, 0.6) : this.gaze ?? this.target
    this.look.lerp(want, 0.06)
    let yaw = 0
    if (m === 'lookaround') yaw = Math.sin(ease(since / 2.4) * Math.PI * 2) * 0.8
    else if (m === 'scan') yaw = Math.sin(since * 1.4) * 0.6
    else if (m === 'grumpy') yaw = Math.sin(since * 11) * 0.28 * Math.max(0, 1 - since / 1.2)
    this.yaw = m === 'spin' ? ease(since / 0.8) * Math.PI * 2 : lerp(this.yaw % (Math.PI * 2), yaw, 0.12)
    this.root.rotation.y = this.look.x * 0.7 + this.yaw

    // 跳：hop、cheer 起跳，land 落地蹲一下；被拎着时随拖动方向摆
    let roll = 0, lift = 0, squash = 1, nod = 0
    if (m === 'hop') lift = arc(since / 0.5) * 0.45
    if (m === 'cheer') lift = arc(since / 0.55) * 0.35
    if (m === 'land') squash = 1 - arc(since / 0.45) * 0.14
    if (m === 'dangle') { roll = -sw * 0.5 + Math.sin(t * 3) * 0.05; lift = 0.1 }
    else if (m === 'balance') roll = Math.sin(t * 7) * 0.12 * Math.min(1, Math.abs(sw) * 2) + sw * 0.15
    else if (this.hovered && m === 'idle') roll = Math.sin(t * 3.2) * 0.06
    else if (sw) roll = -sw * 0.25   // 游戏里跑动：身体朝前倾
    if (m === 'peek') nod = Math.max(0, Math.sin(since * 9)) * 0.12
    this.root.rotation.z = lerp(this.root.rotation.z, roll, 0.15)
    if (this.riding) lift += 0.18
    this.root.position.y = this.baseY + lift
    if (this.saucer) {
      const k2 = lerp(this.saucer.scale.x, this.riding ? 1.05 : 0.001, 0.12)
      this.saucer.scale.setScalar(k2)
      this.saucer.visible = k2 > 0.02
      this.saucer.rotation.y += 0.05
      this.saucer.rotation.z = lerp(this.saucer.rotation.z, -sw * 0.35, 0.1)
      this.saucer.position.y = -1.32 + lift - 0.18 + Math.sin(t * 5) * 0.03
    }
    this.root.scale.set(1 + (1 - squash) * 0.6, squash, 1 + (1 - squash) * 0.6)
    this.body.rotation.x = this.look.y * 0.22 + nod + (m === 'shy' ? 0.18 : 0)
    this.body.position.y = Math.sin(t * 1.6) * (sleeping ? 0.01 : 0.035)

    // 眼睛：眨眼；睡着、伸懒腰时闭眼；被摸（悬停）、欢呼时眯成一条缝
    let eyeY = 1
    if (sleeping || (m === 'stretch' && since > 0.5 && since < 1.7)) eyeY = 0.15
    else if ((this.hovered && m === 'idle') || m === 'cheer') eyeY = 0.3
    else if (t > this.nextBlink) {
      const k = (t - this.nextBlink) / 0.14
      eyeY = k < 1 ? Math.abs(1 - 2 * k) * 0.9 + 0.1 : 1
      if (k >= 1) this.nextBlink = t + 3 + Math.random() * 3
    }
    for (const e of this.eyes) e.scale.y = lerp(e.scale.y, eyeY, 0.4)

    // 胳膊：右手 rz 正值往外上抬（左手取反）；rx 负值往前抬
    let rz = 0.08, rx = 0, lz = -0.08, lx = 0, k = 0.15
    const breathe = Math.sin(t * 1.6) * 0.03
    const wob = Math.sin(t * 7) * 0.15 * Math.min(1, Math.abs(sw) * 2)
    switch (m) {
      case 'wave': rz = 2.5 + Math.sin(since * 12) * 0.35; break
      case 'point': rz = 1.7; rx = -0.6; break
      case 'look': case 'scan': rz = -0.35; rx = -2.2; lz = 0.5; lx = -1.9; break   // 右手托镜筒到右眼前，左手从下面托着
      case 'shy': rz = -0.45; rx = -2.35; lz = 0.45; lx = -2.35; break   // 双手捂眼
      case 'grumpy': rz = 0.32; rx = 0.55; lz = -0.32; lx = 0.55; break   // 双手背到身后（胳膊是直管弯不了肘，抱臂会穿进身体）
      case 'cheer': rz = 2.7 + Math.sin(since * 14) * 0.2; lz = -rz; break
      case 'dangle': rz = 2.75 + sw * 0.2; lz = -2.75 + sw * 0.2; k = 0.25; break   // 被拎着：双手举过头
      case 'balance': rz = 1.45 + wob; lz = -1.45 + wob; break
      case 'stretch': { const a = arc(since / 2); rz = 0.08 + a * 2.7; lz = -rz; k = 0.2; break }
      case 'hop': rz = 0.5; lz = -0.5; break
      case 'peek': rz = 0.2; rx = -0.4; break
      case 'ride': rz = 1.2 + wob; lz = -1.2 + wob; break   // 站在飞碟上张开手保持平衡
      default: rz += breathe; lz -= breathe
    }
    this.armR.rotation.z = lerp(this.armR.rotation.z, rz, k)
    this.armR.rotation.x = lerp(this.armR.rotation.x, rx, k)
    this.armL.rotation.z = lerp(this.armL.rotation.z, lz, k)
    this.armL.rotation.x = lerp(this.armL.rotation.x, lx, k)
    // 腿：被拎着时前后晃荡；跳起、游戏里跑动时交替迈步
    const running = Math.abs(sw) > 0.15 && m !== 'dangle' && m !== 'balance'
    this.legs.forEach((g, i) => {
      const ph = i * Math.PI
      const want = m === 'dangle' ? Math.sin(t * 7 + ph) * (0.35 + Math.abs(sw) * 0.4)
        : running ? Math.sin(t * 16 + ph) * 0.45
        : m === 'grumpy' && i === 1 ? -0.55 * Math.max(0, Math.sin(since * 12))   // 不耐烦：右脚跺地
        : lift > 0.05 ? -0.3 : 0
      g.rotation.x = lerp(g.rotation.x, want, 0.25)
    })
    // 望远镜：举起时从手里展开，放下时收起来
    const scoped = m === 'look' || m === 'scan'
    const sc = lerp(this.scope.scale.x, scoped ? 1.35 : 0.001, 0.14)
    this.scope.scale.setScalar(sc)
    this.scope.visible = sc > 0.02
    this.renderer.render(this.scene, this.camera)
  }

  dispose() {
    this.renderer.setAnimationLoop(null)
    this.running = false
    this.io?.disconnect()
    document.removeEventListener('visibilitychange', this.onVisibility)
    window.removeEventListener('pointermove', this.onMove)
    this.ro.disconnect()
    this.renderer.dispose()
  }
}

export interface KanshanParts { root: THREE.Group; body: THREE.Group; armL: THREE.Group; armR: THREE.Group; eyes: THREE.Mesh[]; scope: THREE.Group; legs: THREE.Group[] }

/** 拼出刘看山模型；飞船驾驶舱里也用这一份 */
export function buildKanshan(): KanshanParts {
  const root = new THREE.Group(), bodyG = new THREE.Group(), armL = new THREE.Group(), armR = new THREE.Group()
  const eyes: THREE.Mesh[] = []
  const white = new THREE.MeshPhysicalMaterial({ color: 0xf4f4f2, roughness: 0.55, clearcoat: 0.15, clearcoatRoughness: 0.6 })
  const black = new THREE.MeshStandardMaterial({ color: 0x141414, roughness: 0.62, metalness: 0, envMapIntensity: 0.35 })

  // 身体：上窄下宽、顶部平的圆角柱，用旋转体画轮廓
  const pts: THREE.Vector2[] = []
  const prof: [number, number][] = [[0, -0.86], [0.38, -0.84], [0.56, -0.74], [0.63, -0.5], [0.62, -0.1],
    [0.58, 0.35], [0.54, 0.62], [0.46, 0.8], [0.3, 0.88], [0, 0.9]]
  for (const [x, y] of prof) pts.push(new THREE.Vector2(x, y))
  const spline = new THREE.SplineCurve(pts)
  const trunk = new THREE.Mesh(new THREE.LatheGeometry(spline.getPoints(40), 48), white)
  trunk.scale.set(1, 1, 0.82)
  bodyG.add(trunk)

  // 耳朵：三视图里是从头顶两角长出的圆钝三角，底宽、尖圆、比较扁，和头连成一体。
  // 用球体往上收窄做成水滴形，下半截埋进头里，只露出上面一截。
  const earGeo = new THREE.SphereGeometry(1, 32, 24)
  const pos = earGeo.attributes.position
  for (let i = 0; i < pos.count; i++) {
    const k = 1 - 0.5 * (pos.getY(i) + 1) / 2   // 底部 1，顶部 0.5
    pos.setX(i, pos.getX(i) * k)
    pos.setZ(i, pos.getZ(i) * k)
  }
  earGeo.computeVertexNormals()
  for (const s of [-1, 1]) {
    const ear = new THREE.Mesh(earGeo, white)
    ear.scale.set(0.2, 0.3, 0.12)
    ear.position.set(0.33 * s, 0.86, -0.04)
    ear.rotation.z = -0.22 * s
    bodyG.add(ear)
  }
  // 鼻子与眼睛
  const nose = new THREE.Mesh(new THREE.SphereGeometry(0.27, 40, 24), black)
  nose.scale.set(1, 0.92, 1)
  nose.position.set(0, 0.28, 0.5)
  bodyG.add(nose)
  for (const s of [-1, 1]) {
    const eye = new THREE.Mesh(new THREE.SphereGeometry(0.045, 16, 12), black)
    eye.position.set(0.33 * s, 0.4, 0.42)
    bodyG.add(eye)
    eyes.push(eye)
  }
  // 胳膊：从肩膀垂下的细管，手腕微微外翻；放在一个以肩为轴的组里，方便挥手
  for (const [arm, s] of [[armL, -1], [armR, 1]] as const) {
    const curve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(0, 0, 0), new THREE.Vector3(0.06 * s, -0.25, 0.02), new THREE.Vector3(0.1 * s, -0.55, 0.04),
      new THREE.Vector3(0.14 * s, -0.68, 0.06),
    ])
    const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, 24, 0.055, 10, false), black)
    arm.add(tube)
    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.075, 16, 12), black)
    hand.scale.set(0.8, 1.1, 0.8)
    hand.position.set(0.14 * s, -0.7, 0.06)
    arm.add(hand)
    arm.position.set(0.6 * s, 0.05, 0.02)
    bodyG.add(arm)
  }
  // 望远镜：凑在右眼前、朝前看的一截镜筒（深色筒身、浅色镜圈、泛蓝镜片），平时缩成看不见
  const scope = new THREE.Group()
  const metal = new THREE.MeshStandardMaterial({ color: 0x2b3038, roughness: 0.35, metalness: 0.7 })
  const trim = new THREE.MeshStandardMaterial({ color: 0xd0d7de, roughness: 0.3, metalness: 0.6 })
  const tube = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.06, 0.34, 24), metal)
  tube.position.y = 0.17
  const tube2 = new THREE.Mesh(new THREE.CylinderGeometry(0.095, 0.08, 0.26, 24), metal)
  tube2.position.y = 0.45
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.096, 0.016, 8, 28), trim)
  ring.rotation.x = Math.PI / 2; ring.position.y = 0.58
  const ring2 = new THREE.Mesh(new THREE.TorusGeometry(0.078, 0.012, 8, 24), trim)
  ring2.rotation.x = Math.PI / 2; ring2.position.y = 0.33
  const lens = new THREE.Mesh(new THREE.CircleGeometry(0.085, 24), new THREE.MeshPhysicalMaterial({ color: 0x9fd8ff, roughness: 0.05, metalness: 0.2, emissive: 0x16304a, emissiveIntensity: 0.6 }))
  lens.rotation.x = -Math.PI / 2; lens.position.y = 0.585
  scope.add(tube, tube2, ring, ring2, lens)
  scope.rotation.x = Math.PI / 2 - 0.12   // 筒轴朝前（+z），略微上扬
  scope.rotation.z = -0.08
  scope.position.set(0.31, 0.43, 0.43)
  scope.scale.setScalar(0.001)
  scope.visible = false
  bodyG.add(scope)

  // 尾巴
  const tail = new THREE.Mesh(new THREE.SphereGeometry(0.17, 24, 16), white)
  tail.position.set(0, -0.55, -0.5)
  bodyG.add(tail)
  root.add(bodyG)

  // 腿和脚（不随身体浮动，站在地上）；以胯为轴放进一个组，被拎起来、跑动时能摆
  const legs: THREE.Group[] = []
  for (const s of [-1, 1]) {
    const hip = new THREE.Group()
    hip.position.set(0.24 * s, -0.9, 0)
    const leg = new THREE.Mesh(new THREE.CapsuleGeometry(0.1, 0.32, 6, 14), black)
    leg.position.y = -0.18
    const foot = new THREE.Mesh(new THREE.SphereGeometry(0.15, 20, 14), black)
    foot.scale.set(1, 0.6, 1.4)
    foot.position.set(0, -0.43, 0.07)
    hip.add(leg, foot)
    root.add(hip)
    legs.push(hip)
  }
  root.position.y = 0.25
  return { root, body: bodyG, armL, armR, eyes, scope, legs }
}
