<script setup lang="ts">
// 3D 刘看山小助手（规格 05 §5）：画布 + 气泡。three.js 按需加载，不进首屏主包；不支持 WebGL 时整块不显示。
// playful（首页用，规格 05 §5.1）：能拎起来拖、悬停眯眼、连戳有不同反应，第 5 下发出 game 事件开彩蛋游戏。
import { onBeforeUnmount, onMounted, ref } from 'vue'
import type { Kanshan, Mood } from '../lib/kanshan'

// showBubble 为 false 时不画气泡，台词交给外面显示（结果页把它放进底部字幕，免得挡住星图）
const props = withDefaults(defineProps<{ width?: number; height?: number; greet?: string; side?: 'left' | 'right'; showBubble?: boolean; playful?: boolean; platforms?: string }>(),
  { width: 170, height: 210, side: 'left', showBubble: true, playful: false, platforms: '' })
const canvas = ref<HTMLCanvasElement>()
const el = ref<HTMLDivElement>()
const bubble = ref('')
const ok = ref(true)
let kan: Kanshan | null = null
let timer = 0
let queued: { text: string; mood: Mood } | null = null

function say(text: string, mood: Mood = 'point', ms = 4800) {
  if (!kan) { queued = { text, mood }; return }
  kan.setMood(mood)
  bubble.value = text
  clearTimeout(timer)
  if (ms > 0) timer = window.setTimeout(() => { bubble.value = '' }, ms)
}
function mood(m: Mood) { if (kan) kan.setMood(m) }

// 打字：低头看输入框（输入框在他左下方），每敲一下点一下头；停手 1.2 秒后恢复
let typeTimer = 0
let resume: Mood = 'idle'   // 打字前在做什么（输入框聚焦时是举望远镜），停手后接着做
function typing() {
  if (!kan || dragging.value) return
  kan.setGaze(-0.75, 0.7)
  if (kan.current !== 'peek') resume = kan.current === 'look' ? 'look' : 'idle'
  if (['idle', 'peek', 'sleep', 'look'].includes(kan.current)) kan.setMood('peek')
  clearTimeout(typeTimer)
  typeTimer = window.setTimeout(() => { kan?.setGaze(null); if (kan?.current === 'peek') kan.setMood(resume) }, 1200)
}
// 页面滚动的速度（-1..1）：快速滚动时张开双臂保持平衡
let balTimer = 0
function balance(v: number) {
  if (!kan || dragging.value) return
  if (Math.abs(v) > 0.25 && (kan.current === 'idle' || kan.current === 'balance')) kan.setMood('balance')
  kan.setSway(v)
  clearTimeout(balTimer)
  balTimer = window.setTimeout(() => { kan?.setSway(0); if (kan?.current === 'balance') kan.setMood('idle') }, 260)
}
defineExpose({ say, mood, typing, balance })
const emit = defineEmits<{ poke: []; game: [] }>()

onMounted(async () => {
  try {
    const { Kanshan } = await import('../lib/kanshan')
    if (!canvas.value) return
    kan = new Kanshan(canvas.value)
    if (queued) say(queued.text, queued.mood)
    else if (props.greet) say(props.greet, 'wave', 6000)
  } catch {
    ok.value = false
  }
})
onBeforeUnmount(() => { phase = 'hold'; clearTimeout(timer); clearTimeout(typeTimer); clearTimeout(balTimer); cancelAnimationFrame(raf); kan?.dispose() })

// ---- 连戳：2 秒内连续戳，每一下反应不同，第 5 下开游戏 ----
let pokes = 0, lastPoke = 0
const COMBO: [string, Mood][] = [
  ['我是刘看山，这趟星际巡航的领航员。', 'hop'],
  ['转个圈给你看～', 'spin'],
  ['别、别戳了……', 'shy'],
  ['再戳我，就拉你玩个游戏！', 'grumpy'],
]
function poke() {
  if (justDragged) { justDragged = false; return }
  emit('poke')
  if (!props.playful) { say(COMBO[0][0], 'wave', 3200); return }
  const now = performance.now()
  pokes = now - lastPoke < 2000 ? pokes + 1 : 1
  lastPoke = now
  if (pokes >= 5) { pokes = 0; say('好，来接星星！', 'cheer', 1800); emit('game'); return }
  const [text, m] = COMBO[pokes - 1]
  say(text, pokes === 1 ? 'wave' : m, 3200)
  if (pokes === 1) kan?.setMood('hop')
}

// ---- 悬停：眯眼笑 ----
function hover(h: boolean) { if (!dragging.value) kan?.setHover(h) }

// ---- 拖动（规格 05 §5.1）：刘看山的身体当成一个方块，和 platforms 选中的网页元素碰撞。
//      拖着时他跟着指针走，但会被元素挡住、贴着边滑；松手后带着甩出去的速度受重力下落，
//      落在元素顶上（或屏幕底边）弹几下站住，停稳后叫飞船，站在飞碟上飞回原位（飞行时不碰撞）。
//      碰撞框：带 data-glyph 的文字按实际字形算（首页大标题现在是 SVG，每个字母的 <g class="ch"> 按包围盒算）；段落按实际文字行算；其余按元素框。
const dragging = ref(false)          // 离开原位期间（拖着、下落、等飞船、飞回）都为 true
const pos = ref({ x: 0, y: 0 })     // 相对原位的位移（px）
let start: { x: number; y: number; px: number; py: number } | null = null
let want = { x: 0, y: 0 }           // 指针想把他拖到的位置
let last = { x: 0, y: 0, t: 0 }
let vel = { x: 0, y: 0 }            // 甩出去的速度（px/s）
let home = { x: 0, y: 0 }           // 原位画布左上角的文档坐标
let justDragged = false
let raf = 0
const FEET = 0.169                   // 脚底在画布高度上的位置（距底边 16.9%，和首页星球的 --feet 一致）
const BODY = { l: 0.32, r: 0.68, t: 0.13 }   // 身体方块占画布的比例：左右、耳尖
const GRAVITY = 2600
let phase: 'hold' | 'drag' | 'fall' | 'rest' | 'fly' = 'hold'

interface Box { l: number; t: number; r: number; b: number }
/** 某个位移下刘看山身体方块在视口里的位置 */
function bodyAt(p: { x: number; y: number }): Box {
  const ox = home.x - scrollX + p.x, oy = home.y - scrollY + p.y
  const W = props.width, H = props.height
  return { l: ox + W * BODY.l, r: ox + W * BODY.r, t: oy + H * BODY.t, b: oy + H * (1 - FEET) }
}

// 字形测量：同一字体同一字母只量一次
let measure: CanvasRenderingContext2D | null = null
const glyphCache = new Map<string, TextMetrics>()
function glyphBox(n: HTMLElement): Box | null {
  const r = n.getBoundingClientRect()
  const ch = n.textContent ?? ''
  if (!ch.trim()) return null
  measure ??= document.createElement('canvas').getContext('2d')
  if (!measure) return { l: r.left, t: r.top, r: r.right, b: r.bottom }
  const cs = getComputedStyle(n)
  const font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`
  const key = font + cs.fontStretch + ch
  let m = glyphCache.get(key)
  if (!m) {
    measure.font = font
    try { (measure as unknown as { fontStretch: string }).fontStretch = parseFloat(cs.fontStretch) >= 120 ? 'expanded' : 'normal' } catch { /* 老浏览器没有 fontStretch */ }
    m = measure.measureText(ch)
    glyphCache.set(key, m)
  }
  // 行框里基线的位置：字体上下沿居中放在行框里
  const fa = m.fontBoundingBoxAscent, fd = m.fontBoundingBoxDescent
  const base = r.top + (r.height - (fa + fd)) / 2 + fa
  return { l: r.left - m.actualBoundingBoxLeft, r: r.left + m.actualBoundingBoxRight, t: base - m.actualBoundingBoxAscent, b: base + m.actualBoundingBoxDescent }
}
/** 当前所有碰撞框（视口坐标），每帧量一次 */
function colliders(): Box[] {
  if (!props.platforms) return []
  const out: Box[] = []
  for (const n of document.querySelectorAll<HTMLElement>(props.platforms)) {
    if (n === el.value || el.value?.contains(n)) continue
    if (n.dataset.glyph !== undefined) { const g = glyphBox(n); if (g) out.push(g); continue }
    if (n.matches('p, .label')) {
      // 段落按实际文字行算，右边空白处不挡
      const range = document.createRange(); range.selectNodeContents(n)
      for (const r of range.getClientRects()) if (r.width > 4) out.push({ l: r.left, t: r.top + r.height * 0.2, r: r.right, b: r.bottom - r.height * 0.1 })
      continue
    }
    const r = n.getBoundingClientRect()
    if (r.width > 8 && r.height > 4) out.push({ l: r.left, t: r.top, r: r.right, b: r.bottom })
  }
  return out.filter(b => b.b > -50 && b.t < innerHeight + 50)
}
const overlap = (a: Box, b: Box) => a.l < b.r && a.r > b.l && a.t < b.b && a.b > b.t

/**
 * 把刘看山从 pos 往 (dx, dy) 挪，被碰撞框挡住就停在框边上。分小步走，防止快速拖动时穿过窄的元素。
 * 屏幕左右边、底边也是墙。返回这一步在 x、y 方向是否撞到、是否落地。
 */
function moveBy(dx: number, dy: number, boxes: Box[]) {
  const hit = { x: false, y: false, ground: false }
  const n = Math.max(1, Math.ceil(Math.max(Math.abs(dx), Math.abs(dy)) / 6))
  const H = props.height
  for (let i = 0; i < n; i++) {
    // 先走 x
    let p = { x: pos.value.x + dx / n, y: pos.value.y }
    let b = bodyAt(p)
    if (b.l < 2) { p.x += 2 - b.l; hit.x = true }
    if (b.r > innerWidth - 2) { p.x -= b.r - (innerWidth - 2); hit.x = true }
    b = bodyAt(p)
    for (const c of boxes) if (overlap(b, c)) {
      p.x = dx > 0 ? c.l - (b.r - p.x) - 0.01 : c.r - (b.l - p.x) + 0.01
      b = bodyAt(p); hit.x = true
    }
    pos.value = p
    // 再走 y
    p = { x: pos.value.x, y: pos.value.y + dy / n }
    b = bodyAt(p)
    const floor = innerHeight - 6
    if (b.b > floor) { p.y -= b.b - floor; hit.y = true; hit.ground = true }
    b = bodyAt(p)
    for (const c of boxes) if (overlap(b, c)) {
      if (dy > 0) { p.y = c.t - (home.y - scrollY) - H * (1 - FEET) - 0.01; hit.ground = true }
      else p.y = c.b - (home.y - scrollY) - H * BODY.t + 0.01
      b = bodyAt(p); hit.y = true
    }
    pos.value = p
  }
  return hit
}

function down(e: PointerEvent) {
  if (!props.playful || e.button !== 0) return
  cancelAnimationFrame(raf)
  if (phase === 'fly' || phase === 'rest') { kan?.ride(false) }
  phase = 'hold'
  start = { x: e.clientX, y: e.clientY, px: pos.value.x, py: pos.value.y }
  last = { x: e.clientX, y: e.clientY, t: performance.now() }
  vel = { x: 0, y: 0 }
  try { canvas.value?.setPointerCapture(e.pointerId) } catch { /* 合成事件没有真实指针，捕获不了也照常拖 */ }
}
function move(e: PointerEvent) {
  if (!start) return
  const dx = e.clientX - start.x, dy = e.clientY - start.y
  if (phase === 'hold' && Math.hypot(dx, dy) < 5) return
  if (phase === 'hold') {
    phase = 'drag'
    if (!dragging.value) {
      const r = canvas.value!.getBoundingClientRect()
      home = { x: r.left + scrollX - pos.value.x, y: r.top + scrollY - pos.value.y }
    }
    dragging.value = true
    kan?.setHover(false); kan?.setGaze(null)
    kan?.setMood('dangle')
    bubble.value = ''
    dragLoop()
  }
  want = { x: start.px + dx, y: start.py + dy }
  const now = performance.now(), dt = Math.max(8, now - last.t)
  vel = { x: vel.x * 0.4 + (e.clientX - last.x) / dt * 600, y: vel.y * 0.4 + (e.clientY - last.y) / dt * 600 }
  last = { x: e.clientX, y: e.clientY, t: now }
}
// 拖着时每帧朝指针位置挪，被挡住就贴边停下
function dragLoop() {
  const step = () => {
    if (phase !== 'drag') return
    const boxes = colliders()
    const dx = want.x - pos.value.x, dy = want.y - pos.value.y
    const hit = moveBy(dx, dy, boxes)
    kan?.setMood('dangle')
    kan?.setSway(hit.x ? 0 : vel.x / 1500)
    raf = requestAnimationFrame(step)
  }
  raf = requestAnimationFrame(step)
}
function up() {
  if (!start) return
  start = null
  if (phase !== 'drag') return
  justDragged = true
  setTimeout(() => { justDragged = false }, 0)
  cancelAnimationFrame(raf)
  // 松手前停顿过就不算甩；被挡着时也只保留没被挡住的方向
  if (performance.now() - last.t > 120) vel = { x: 0, y: 0 }
  const cap = (v: number) => Math.max(-1600, Math.min(1600, v))
  vel = { x: cap(vel.x), y: cap(vel.y) }
  fall()
}

function fall() {
  phase = 'fall'
  let prev = performance.now(), restFor = 0
  const step = (now: number) => {
    if (phase !== 'fall') return
    const dt = Math.min(0.04, (now - prev) / 1000); prev = now
    vel.y += GRAVITY * dt
    const hit = moveBy(vel.x * dt, vel.y * dt, colliders())
    if (hit.x) vel.x = -vel.x * 0.35
    if (hit.ground) {
      if (vel.y > 320) { vel.y = -vel.y * 0.36; vel.x *= 0.7; kan?.setMood('land'); restFor = 0 }   // 弹一下
      else { vel.y = 0; vel.x *= Math.pow(0.02, dt); restFor += dt }                              // 站住，地面摩擦
    } else {
      if (hit.y) vel.y = 0   // 头顶撞到东西
      restFor = 0
      if (kan?.current !== 'land') kan?.setMood('dangle')
    }
    kan?.setSway(vel.x / 1500)
    if (restFor > 0.15 && Math.abs(vel.x) < 15) {
      phase = 'rest'; kan?.setMood('land'); kan?.setSway(0)
      setTimeout(callShip, 650)
      return
    }
    raf = requestAnimationFrame(step)
  }
  raf = requestAnimationFrame(step)
}

function callShip() {
  if (phase !== 'rest') return
  phase = 'fly'
  say(SHIP[Math.floor(Math.random() * SHIP.length)], 'ride', 2400)
  kan?.ride(true)
  // 飞碟到位后起飞：先往上拉升，再沿弧线飞回原位，路程越远飞得越久
  setTimeout(() => {
    if (phase !== 'fly') return
    const from = { ...pos.value }
    const dist = Math.hypot(from.x, from.y)
    const dur = Math.max(1.1, Math.min(2.4, dist / 500)) * 1000
    const t0 = performance.now()
    let lastX = from.x
    const step = (now: number) => {
      if (phase !== 'fly') return
      const k = Math.min(1, (now - t0) / dur)
      const e = k < 0.5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2
      const x = from.x * (1 - e), y = from.y * (1 - e) - Math.sin(Math.PI * k) * Math.min(160, 60 + dist * 0.25)
      kan?.setSway((x - lastX) / 6); lastX = x
      pos.value = { x, y }
      if (k < 1) { raf = requestAnimationFrame(step); return }
      pos.value = { x: 0, y: 0 }
      phase = 'hold'
      dragging.value = false
      kan?.setSway(0)
      kan?.ride(false)
      kan?.setMood('land')
      say(LANDED[Math.floor(Math.random() * LANDED.length)], 'land', 2600)
    }
    raf = requestAnimationFrame(step)
  }, 750)
}
const SHIP = ['摔得不轻……叫飞船来接我。', '飞船，这边！', '我自己飞回去。']
const LANDED = ['呼，还是星球上踏实。', '安全着陆！', '下次扔我记得轻一点。']
</script>

<template>
  <div v-if="ok" ref="el" class="buddy" :class="[side, { dragging, playful }]"
       :style="{ '--w': width + 'px', '--h': height + 'px', transform: pos.x || pos.y ? `translate(${pos.x}px, ${pos.y}px)` : undefined }">
    <transition name="bub"><div v-if="bubble && showBubble" class="bubble" aria-live="polite">{{ bubble }}</div></transition>
    <canvas ref="canvas" class="kc" :style="{ width: width + 'px', height: height + 'px' }" :title="playful ? '刘看山（可以戳，也可以拎起来拖）' : '刘看山'"
            @click="poke" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up"
            @pointerenter="hover(true)" @pointerleave="hover(false)" />
  </div>
</template>

<style scoped>
.buddy { position: relative; width: var(--w); pointer-events: none; }
/* 气泡绝对定位、不占位：容器始终只有画布大小。气泡在文档流里时，每换一句话容器宽高就变，挂在容器上的首页星球会跟着跳 */
.kc { pointer-events: auto; cursor: pointer; display: block; }
.playful .kc { cursor: grab; touch-action: none; }
.dragging { z-index: 60; }
.dragging .kc { cursor: grabbing; }
.bubble {
  pointer-events: auto; position: absolute; bottom: calc(var(--h) * .74); width: max-content; max-width: 250px; padding: 10px 14px 11px; z-index: 1; font-size: 13px; line-height: 1.7; color: var(--ink);
  background: rgba(var(--bg2), .78); border: 1px solid rgba(var(--fg), .16); border-radius: 4px;
  backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px); box-shadow: 0 0 24px rgba(var(--camp-a-rgb), .06);
}
/* 气泡贴近刘看山的头：右边缘压进画布 30%（画布左右两侧本来就是空的），底边在头顶附近，长句往上长 */
.buddy:not(.right) .bubble { right: calc(var(--w) * .7); }
.right .bubble { left: calc(var(--w) * .7); }
/* 通讯样式：等宽小标题 + 一个指向刘看山的小折角 */
.bubble::before { content: "kanshan ›"; display: block; font: 11px var(--mono); color: var(--ink-3); margin-bottom: 2px; }
.bubble::after { content: ""; position: absolute; right: -24px; top: calc(50% - 3px); width: 24px; height: 6px;
  background: radial-gradient(circle at calc(100% - 3px) 50%, rgba(var(--fg), .75) 0 2px, transparent 2.6px),
    linear-gradient(rgba(var(--fg), .3), rgba(var(--fg), .3)) no-repeat 0 50% / calc(100% - 5px) 1px; }
.right .bubble::after { right: auto; left: -24px; transform: scaleX(-1); }
.bub-enter-active, .bub-leave-active { transition: opacity .3s, transform .3s; }
.bub-enter-from, .bub-leave-to { opacity: 0; transform: translateY(6px); }
</style>
