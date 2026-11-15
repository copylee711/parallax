// 3D 刘看山（05 §5）：照官方三视图用基本几何体拼出来，不加载模型文件。
// 身体是圆角柱，两只耳朵，大黑鼻子，两个小黑眼，细胳膊短腿，背后一个白尾巴。
import * as THREE from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'

export type Mood = 'idle' | 'wave' | 'point' | 'look' | 'sleep'

export class Kanshan {
  private renderer: THREE.WebGLRenderer
  private scene = new THREE.Scene()
  private camera = new THREE.PerspectiveCamera(28, 1, 0.1, 50)
  private root = new THREE.Group()     // 整体：跟随鼠标转向
  private body = new THREE.Group()     // 身体：浮动、点头
  private armL = new THREE.Group()
  private armR = new THREE.Group()
  private eyes: THREE.Mesh[] = []
  private scope = new THREE.Group()   // 望远镜：只在 look 时展开
  private target = new THREE.Vector2()
  private look = new THREE.Vector2()
  private mood: Mood = 'idle'
  private moodAt = 0
  private nextBlink = 2
  private timer = new THREE.Timer()
  private now = 0
  private ro: ResizeObserver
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
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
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
    this.renderer.setAnimationLoop(() => this.tick())
  }

  private build() {
    const k = buildKanshan()
    this.root = k.root; this.body = k.body; this.armL = k.armL; this.armR = k.armR; this.eyes = k.eyes; this.scope = k.scope
  }

  setMood(m: Mood) {
    this.mood = m
    this.moodAt = this.now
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
    const since = t - this.moodAt
    // 一分钟没动静就打瞌睡
    if (this.mood === 'idle' && t - this.idleSince > 60) this.setMood('sleep')

    const sleeping = this.mood === 'sleep'
    this.look.lerp(sleeping ? new THREE.Vector2(0, 0.6) : this.target, 0.06)
    this.root.rotation.y = this.look.x * 0.7
    this.body.rotation.x = this.look.y * 0.22
    this.body.position.y = Math.sin(t * 1.6) * (sleeping ? 0.01 : 0.035)

    // 眨眼；睡着时闭眼
    let eyeY = 1
    if (sleeping) eyeY = 0.15
    else if (t > this.nextBlink) {
      const k = (t - this.nextBlink) / 0.14
      eyeY = k < 1 ? Math.abs(1 - 2 * k) * 0.9 + 0.1 : 1
      if (k >= 1) this.nextBlink = t + 3 + Math.random() * 3
    }
    for (const e of this.eyes) e.scale.y = eyeY

    // 胳膊
    let rz = 0.08, rx = 0, lz = -0.08
    if (this.mood === 'wave') {
      rz = 2.5 + Math.sin(since * 12) * 0.35
      if (since > 1.8) this.setMood('idle')
    } else if (this.mood === 'point') {
      rz = 1.7; rx = -0.6
      if (since > 2.4) this.setMood('idle')
    } else if (this.mood === 'look') {
      rz = -0.35; rx = -2.2; lz = 0.5   // 右手往前上方抬到右眼前握住镜筒，左手从下面托着（角度按镜筒位置算过）
    } else {
      rz += Math.sin(t * 1.6) * 0.03
      lz -= Math.sin(t * 1.6) * 0.03
    }
    this.armR.rotation.z = THREE.MathUtils.lerp(this.armR.rotation.z, rz, 0.15)
    this.armR.rotation.x = THREE.MathUtils.lerp(this.armR.rotation.x, rx, 0.15)
    this.armL.rotation.z = THREE.MathUtils.lerp(this.armL.rotation.z, lz, 0.15)
    this.armL.rotation.x = THREE.MathUtils.lerp(this.armL.rotation.x, this.mood === 'look' ? -1.9 : 0, 0.15)
    // 望远镜：举起时从手里展开，放下时收起来
    const sc = THREE.MathUtils.lerp(this.scope.scale.x, this.mood === 'look' ? 1.35 : 0.001, 0.14)
    this.scope.scale.setScalar(sc)
    this.scope.visible = sc > 0.02
    this.renderer.render(this.scene, this.camera)
  }

  dispose() {
    this.renderer.setAnimationLoop(null)
    window.removeEventListener('pointermove', this.onMove)
    this.ro.disconnect()
    this.renderer.dispose()
  }
}

export interface KanshanParts { root: THREE.Group; body: THREE.Group; armL: THREE.Group; armR: THREE.Group; eyes: THREE.Mesh[]; scope: THREE.Group }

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

  // 腿和脚（不随身体浮动，站在地上）
  for (const s of [-1, 1]) {
    const leg = new THREE.Mesh(new THREE.CapsuleGeometry(0.1, 0.32, 6, 14), black)
    leg.position.set(0.24 * s, -1.08, 0)
    root.add(leg)
    const foot = new THREE.Mesh(new THREE.SphereGeometry(0.15, 20, 14), black)
    foot.scale.set(1, 0.6, 1.4)
    foot.position.set(0.24 * s, -1.33, 0.07)
    root.add(foot)
  }
  root.position.y = 0.25
  return { root, body: bodyG, armL, armR, eyes, scope }
}
