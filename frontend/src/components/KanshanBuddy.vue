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

// ---- 拖动（规格 05 §5.1）：按住移动超过 5px 才算拖；松手后带着甩出去的速度受重力下落，
//      落在 platforms 选中的网页元素顶上（或屏幕底边）会弹几下，停稳后叫飞船，站在飞碟上飞回原位 ----
const dragging = ref(false)          // 离开原位期间（拖着、下落、等飞船、飞回）都为 true
const pos = ref({ x: 0, y: 0 })     // 相对原位的位移（px）
let start: { x: number; y: number; px: number; py: number } | null = null
let last = { x: 0, y: 0, t: 0 }
let vel = { x: 0, y: 0 }            // 甩出去的速度（px/s）
let home = { x: 0, y: 0 }           // 原位画布左上角的文档坐标
let justDragged = false
let raf = 0
const FEET = 0.169                   // 脚底在画布高度上的位置（距底边 16.9%，和首页星球的 --feet 一致）
const GRAVITY = 2600

function down(e: PointerEvent) {
  if (!props.playful || e.button !== 0) return
  cancelAnimationFrame(raf)
  phase = 'hold'
  start = { x: e.clientX, y: e.clientY, px: pos.value.x, py: pos.value.y }
  last = { x: e.clientX, y: e.clientY, t: performance.now() }
  vel = { x: 0, y: 0 }
  try { canvas.value?.setPointerCapture(e.pointerId) } catch { /* 合成事件没有真实指针，捕获不了也照常拖 */ }
}
function move(e: PointerEvent) {
  if (!start) return
  const dx = e.clientX - start.x, dy = e.clientY - start.y
  if (!dragging.value && Math.hypot(dx, dy) < 5) return
  if (!dragging.value) {
    dragging.value = true
    const r = canvas.value!.getBoundingClientRect()
    home = { x: r.left + scrollX - pos.value.x, y: r.top + scrollY - pos.value.y }
    kan?.setHover(false); kan?.setGaze(null); kan?.ride(false)
    kan?.setMood('dangle')
    bubble.value = ''
  }
  kan?.setMood('dangle')
  pos.value = { x: start.px + dx, y: start.py + dy }
  const now = performance.now(), dt = Math.max(8, now - last.t)
  vel = { x: vel.x * 0.4 + (e.clientX - last.x) / dt * 600, y: vel.y * 0.4 + (e.clientY - last.y) / dt * 600 }
  kan?.setSway(vel.x / 1500)
  last = { x: e.clientX, y: e.clientY, t: now }
}
function up() {
  if (!start) return
  start = null
  if (!dragging.value) return
  justDragged = true
  setTimeout(() => { justDragged = false }, 0)
  // 松手前停顿过就不算甩
  if (performance.now() - last.t > 120) vel = { x: 0, y: 0 }
  const cap = (v: number) => Math.max(-1600, Math.min(1600, v))
  vel = { x: cap(vel.x), y: cap(vel.y) }
  fall()
}

// 可以落脚的面：platforms 选中的元素的上边，加上屏幕底边
function surfaces(): DOMRect[] {
  if (!props.platforms) return []
  return [...document.querySelectorAll<HTMLElement>(props.platforms)]
    .filter(n => n !== el.value && !el.value?.contains(n))
    .map(n => n.getBoundingClientRect())
    .filter(r => r.width > 8 && r.height > 4 && r.bottom > 0 && r.top < innerHeight)
}

let phase: 'hold' | 'fall' | 'rest' | 'fly' = 'hold'
function fall() {
  phase = 'fall'
  let prev = performance.now(), restFor = 0
  const W = props.width, H = props.height, half = W * 0.18
  const step = (now: number) => {
    const dt = Math.min(0.04, (now - prev) / 1000); prev = now
    const ox = home.x - scrollX, oy = home.y - scrollY          // 原位在视口里的位置
    const feetY = () => oy + pos.value.y + H * (1 - FEET)
    const fy0 = feetY()
    vel.y += GRAVITY * dt
    let nx = pos.value.x + vel.x * dt, ny = pos.value.y + vel.y * dt
    // 左右撞到屏幕边缘弹回
    const minX = -ox - W / 2 + half + 4, maxX = innerWidth - ox - W / 2 - half - 4
    if (nx < minX) { nx = minX; vel.x = Math.abs(vel.x) * 0.5 }
    if (nx > maxX) { nx = maxX; vel.x = -Math.abs(vel.x) * 0.5 }
    const fx = ox + nx + W / 2, fy1 = oy + ny + H * (1 - FEET)
    // 往下落时穿过某个面的上边 → 落在上面
    let landed: number | null = null
    if (vel.y >= 0) {
      for (const r of surfaces()) {
        if (fx + half * 0.6 < r.left || fx - half * 0.6 > r.right) continue
        if (fy0 <= r.top + 2 && fy1 >= r.top && (landed == null || r.top < landed)) landed = r.top
      }
      const floor = innerHeight - 6
      if (fy1 >= floor && (landed == null || floor < landed)) landed = floor
    }
    if (landed != null) {
      ny = landed - oy - H * (1 - FEET)
      if (vel.y > 320) {                   // 弹一下
        vel.y = -vel.y * 0.36; vel.x *= 0.7
        kan?.setMood('land')
        restFor = 0
      } else {
        vel.y = 0; vel.x *= Math.pow(0.02, dt)   // 站住，地面摩擦
        restFor += dt
      }
    } else restFor = 0
    pos.value = { x: nx, y: ny }
    kan?.setSway(vel.x / 1500)
    if (restFor === 0 && kan?.current !== 'land') kan?.setMood('dangle')
    if (restFor > 0 && Math.abs(vel.x) < 15) {
      if (phase === 'fall') { phase = 'rest'; kan?.setMood('land'); setTimeout(callShip, 650); }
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
