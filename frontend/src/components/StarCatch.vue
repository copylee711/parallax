<script setup lang="ts">
// 彩蛋游戏"接星星"（规格 05 §5.1）：连戳首页刘看山 5 下打开。
// 刘看山站在底部，跟着鼠标或 ←/→（A/D）跑；上方落下绿色"认同"、红色"反对"、灰色"未涉及"三种星。
// 顶部写着现在要接哪种，每 12 秒换一次（最后 2 秒闪烁预告）。接对 +1（连击加分），接错扣一颗心，灰星不加不减。
// 星星用 Canvas 2D 画，刘看山另起一个 3D 画布；颜色走主题变量，深色亮色都能玩。
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Kanshan } from '../lib/kanshan'
import { theme } from '../lib/theme'

const emit = defineEmits<{ close: [] }>()
const BEST_KEY = 'parallax.starcatch.best'
const ROUND = 12          // 每隔几秒换一次要接的颜色
const LIVES = 3
const KW = 200, KH = 246  // 刘看山画布尺寸

type Kind = 'sup' | 'opp' | 'none'
interface Star { x: number; y: number; vy: number; kind: Kind; r: number; spin: number }
interface Floater { x: number; y: number; text: string; color: string; t: number }

const stage = ref<HTMLCanvasElement>()
const kanCanvas = ref<HTMLCanvasElement>()
const state = ref<'ready' | 'play' | 'over'>('ready')
const score = ref(0)
const combo = ref(0)
const lives = ref(LIVES)
const want = ref<Exclude<Kind, 'none'>>('sup')
const warn = ref(false)
const best = ref(readBest())
const newBest = ref(false)
const px = ref(innerWidth / 2)   // 刘看山的中心 x

function readBest() { try { return Number(localStorage.getItem(BEST_KEY)) || 0 } catch { return 0 } }
const wantName = computed(() => (want.value === 'sup' ? '认同' : '反对'))

let kan: Kanshan | null = null
let raf = 0, lastT = 0, spawnIn = 0, roundAt = 0, elapsed = 0
let tx = innerWidth / 2, keyDir = 0, vx = 0
let stars: Star[] = []
let floaters: Floater[] = []
let flash = 0
let col = { sup: '', opp: '', none: '', ink: '', light: false }

function readColors() {
  const cs = getComputedStyle(document.documentElement)
  const v = (n: string) => cs.getPropertyValue(n).trim()
  col = { sup: v('--sup'), opp: v('--opp'), none: v('--ink-3'), ink: v('--ink'), light: theme.value === 'light' }
}
watch(theme, readColors)

function start() {
  score.value = 0; combo.value = 0; lives.value = LIVES; newBest.value = false
  stars = []; floaters = []; elapsed = 0; roundAt = 0; spawnIn = 0.4
  want.value = Math.random() < 0.5 ? 'sup' : 'opp'; warn.value = false
  state.value = 'play'
  kan?.setMood('cheer')
}
function over() {
  state.value = 'over'
  if (score.value > best.value) {
    best.value = score.value; newBest.value = true
    try { localStorage.setItem(BEST_KEY, String(score.value)) } catch { /* 存不了就算了 */ }
    kan?.setMood('cheer')
  } else kan?.setMood('grumpy')
}

function spawn() {
  const r = Math.random()
  const other = want.value === 'sup' ? 'opp' : 'sup'
  const kind: Kind = r < 0.45 ? want.value : r < 0.8 ? other : 'none'
  stars.push({ x: 40 + Math.random() * (innerWidth - 80), y: -20, vy: 150 + score.value * 5 + Math.random() * 90, kind, r: 12 + Math.random() * 5, spin: Math.random() * 6 })
}

function catchStar(s: Star) {
  const y = innerHeight - KH * 0.62
  if (s.kind === 'none') { floaters.push({ x: s.x, y, text: '未涉及 ±0', color: col.none, t: 0 }); return }
  if (s.kind === want.value) {
    combo.value++
    const gain = 1 + Math.floor(combo.value / 5)
    score.value += gain
    floaters.push({ x: s.x, y, text: combo.value >= 5 ? `+${gain} 连击 ×${combo.value}` : `+${gain}`, color: col[s.kind], t: 0 })
    if (kan && kan.current !== 'cheer') kan.setMood(combo.value % 5 === 0 ? 'spin' : 'cheer')
  } else {
    combo.value = 0
    lives.value--
    flash = 1
    floaters.push({ x: s.x, y, text: `接错了：这是${s.kind === 'sup' ? '认同' : '反对'}`, color: col.opp, t: 0 })
    kan?.setMood('shy')
    if (lives.value <= 0) over()
  }
}

function frame(now: number) {
  raf = requestAnimationFrame(frame)
  const dt = Math.min(0.05, (now - lastT) / 1000 || 0)
  lastT = now
  const c = stage.value
  if (!c) return
  const g = c.getContext('2d')!
  const W = innerWidth, H = innerHeight
  const dpr = Math.min(devicePixelRatio, 2)
  if (c.width !== Math.round(W * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr) }
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  g.clearRect(0, 0, W, H)

  // 移动：键盘优先，否则追鼠标
  if (keyDir) tx = Math.max(KW / 2, Math.min(W - KW / 2, tx + keyDir * 720 * dt))
  const nx = px.value + (Math.max(KW / 2 - 40, Math.min(W - KW / 2 + 40, tx)) - px.value) * Math.min(1, dt * 12)
  vx = (nx - px.value) / Math.max(dt, 1e-3)
  px.value = nx
  kan?.setSway(vx / 900)

  if (state.value === 'play') {
    elapsed += dt
    // 换颜色：最后 2 秒闪烁预告
    const left = ROUND - (elapsed - roundAt)
    warn.value = left < 2
    if (left <= 0) { want.value = want.value === 'sup' ? 'opp' : 'sup'; roundAt = elapsed; kan?.setMood('point') }
    spawnIn -= dt
    if (spawnIn <= 0) { spawn(); spawnIn = Math.max(0.26, 0.85 - score.value * 0.012) * (0.7 + Math.random() * 0.6) }
  }

  // 接住判定：刘看山头顶一带
  const top = H - 8 - KH
  const y0 = top + KH * 0.08, y1 = top + KH * 0.42
  stars = stars.filter(s => {
    s.y += s.vy * dt
    s.spin += dt * 2
    if (state.value === 'play' && s.y > y0 && s.y < y1 && Math.abs(s.x - px.value) < 58) { catchStar(s); return false }
    return s.y < H + 30
  })

  for (const s of stars) drawStar(g, s)
  // 飘字
  g.textAlign = 'center'
  g.font = '600 14px "JetBrains Mono Variable", ui-monospace, monospace'
  floaters = floaters.filter(f => {
    f.t += dt
    g.globalAlpha = Math.max(0, 1 - f.t / 1.1)
    g.fillStyle = f.color
    g.fillText(f.text, f.x, f.y - f.t * 50)
    return f.t < 1.1
  })
  g.globalAlpha = 1
  // 接错时屏幕边缘泛红
  if (flash > 0) {
    flash = Math.max(0, flash - dt * 2.5)
    const gr = g.createRadialGradient(W / 2, H / 2, Math.min(W, H) * 0.35, W / 2, H / 2, Math.max(W, H) * 0.75)
    gr.addColorStop(0, 'rgba(0,0,0,0)')
    gr.addColorStop(1, hexA(col.opp, 0.35 * flash))
    g.fillStyle = gr; g.fillRect(0, 0, W, H)
  }
}

function drawStar(g: CanvasRenderingContext2D, s: Star) {
  const c = col[s.kind]
  const r = s.r
  g.save()
  g.translate(s.x, s.y)
  if (!col.light) { g.shadowColor = c; g.shadowBlur = 16 }
  g.fillStyle = c
  g.rotate(Math.sin(s.spin) * 0.3)
  g.beginPath()
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * Math.PI * 2 - Math.PI / 2
    const rr = i % 2 ? r * 0.32 : r
    g.lineTo(Math.cos(a) * rr, Math.sin(a) * rr)
  }
  g.closePath(); g.fill()
  g.restore()
  // 形状之外再标一个符号，不靠颜色也分得清
  g.fillStyle = c
  g.font = '600 13px "JetBrains Mono Variable", ui-monospace, monospace'
  g.textAlign = 'center'
  g.fillText(s.kind === 'sup' ? '✓' : s.kind === 'opp' ? '✗' : '·', s.x, s.y + r + 15)
}

function hexA(c: string, a: number) {
  const m = c.match(/^#([0-9a-f]{6})$/i)
  if (!m) return `rgba(248,81,73,${a})`
  const n = parseInt(m[1], 16)
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`
}

function onMove(e: PointerEvent) { tx = e.clientX; keyDir = 0 }
const held = new Set<string>()
function onKey(e: KeyboardEvent) {
  const k = e.key.toLowerCase()
  if (e.type === 'keydown' && k === 'escape') { emit('close'); return }
  if (e.type === 'keydown' && (k === ' ' || k === 'enter') && state.value !== 'play') { e.preventDefault(); start(); return }
  if (!['arrowleft', 'arrowright', 'a', 'd'].includes(k)) return
  e.preventDefault()
  if (e.type === 'keydown') held.add(k); else held.delete(k)
  keyDir = (held.has('arrowright') || held.has('d') ? 1 : 0) - (held.has('arrowleft') || held.has('a') ? 1 : 0)
  if (keyDir) tx = px.value
}

// 开发时暴露给浏览器控制台，方便写脚本自动玩一局、验证判定（生产构建里没有）
if (import.meta.env.DEV) (window as unknown as Record<string, unknown>).__starcatch = { stars: () => stars, want: () => want.value, px: () => px.value }

onMounted(async () => {
  readColors()
  document.documentElement.style.overflow = 'hidden'
  addEventListener('pointermove', onMove)
  addEventListener('keydown', onKey)
  addEventListener('keyup', onKey)
  lastT = performance.now()
  raf = requestAnimationFrame(frame)
  try {
    const { Kanshan } = await import('../lib/kanshan')
    if (kanCanvas.value) { kan = new Kanshan(kanCanvas.value); kan.setMood('wave') }
  } catch { /* 没有 WebGL 就只画星星，照样能玩（判定区还在） */ }
})
onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  document.documentElement.style.overflow = ''
  removeEventListener('pointermove', onMove)
  removeEventListener('keydown', onKey)
  removeEventListener('keyup', onKey)
  kan?.dispose()
})
</script>

<template>
  <Teleport to="body">
    <div class="game" role="dialog" aria-modal="true" aria-label="彩蛋游戏：接星星">
      <canvas ref="stage" class="stage" />
      <div class="hud mono">
        <span class="want" :class="[want, { warn }]">现在接：<b>{{ wantName }}</b> {{ want === 'sup' ? '✓' : '✗' }}</span>
        <span>得分 <b>{{ score }}</b></span>
        <span v-if="combo >= 3">连击 ×{{ combo }}</span>
        <span class="hearts" :aria-label="`剩 ${lives} 颗心`"><i v-for="i in LIVES" :key="i" :class="{ lost: i > lives }">♥</i></span>
        <span class="dim">最高 {{ best }}</span>
      </div>
      <button class="close mono" @click="emit('close')">esc ✕</button>

      <div v-if="state !== 'play'" class="panel">
        <template v-if="state === 'ready'">
          <p class="label">easter egg · star catch</p>
          <h2>接星星</h2>
          <p>知乎上每个回答都是一颗星。顶上写着现在要接<b class="sup">认同</b>还是<b class="opp">反对</b>，每 12 秒换一次。</p>
          <p class="dim">接对 +1，连接 5 颗起有连击加分；接错扣一颗心，共 3 颗；灰色"未涉及"不加不减。<br>鼠标左右移动，或按 ← → / A D。Esc 退出。</p>
          <button class="go" @click="start">开始（空格）</button>
        </template>
        <template v-else>
          <p class="label">game over</p>
          <h2>{{ score }} 分</h2>
          <p v-if="newBest">新纪录！</p>
          <p v-else class="dim">最高 {{ best }} 分</p>
          <div class="row">
            <button class="go" @click="start">再来一局（空格）</button>
            <button class="ghost" @click="emit('close')">回首页</button>
          </div>
        </template>
      </div>

      <canvas ref="kanCanvas" class="kan" :width="KW" :height="KH" :style="{ width: KW + 'px', height: KH + 'px', left: px - KW / 2 + 'px' }" />
    </div>
  </Teleport>
</template>

<style scoped>
.game { position: fixed; inset: 0; z-index: 200; background: rgba(var(--bg), .74); backdrop-filter: blur(3px); -webkit-backdrop-filter: blur(3px);
  animation: in .35s ease-out both; cursor: none; user-select: none; }
.game .panel, .game button { cursor: pointer; }
@keyframes in { from { opacity: 0; } }
.stage { position: absolute; inset: 0; width: 100%; height: 100%; }
.kan { position: absolute; bottom: 8px; pointer-events: none; }
.hud { position: absolute; top: 18px; left: 50%; translate: -50% 0; display: flex; gap: 22px; align-items: center; font-size: 13px; color: var(--ink-2); white-space: nowrap; }
.hud b { color: var(--ink); font-weight: 600; }
.want { padding: 6px 12px; border: 1px solid currentColor; border-radius: 4px; }
.want.sup { color: var(--sup); } .want.opp { color: var(--opp); }
.want b { color: inherit; }
.want.warn { animation: blink .35s steps(2) infinite; }
@keyframes blink { 50% { opacity: .25; } }
.hearts i { font-style: normal; color: var(--opp); margin-left: 2px; }
.hearts i.lost { opacity: .2; }
.close { all: unset; position: absolute; top: 16px; right: 18px; padding: 6px 10px; font-size: 12px; color: var(--ink-3); border: 1px solid var(--line); border-radius: 4px; cursor: pointer; }
.close:hover { color: var(--ink); }
.panel { position: absolute; left: 50%; top: 42%; translate: -50% -50%; width: min(440px, calc(100vw - 32px)); padding: 26px 28px; text-align: center;
  background: rgba(var(--bg2), .9); border: 1px solid var(--line); border-radius: 6px; box-shadow: 0 20px 60px rgba(var(--shadow-rgb, 0,0,0), .25); }
.panel h2 { margin: 4px 0 12px; font: 300 40px/1.1 var(--sans); font-stretch: 120%; }
.panel p { margin: 0 0 10px; font-size: 14px; line-height: 1.7; color: var(--ink-2); }
.panel .sup { color: var(--sup); } .panel .opp { color: var(--opp); }
.panel .dim { font-size: 12.5px; }
.row { display: flex; gap: 10px; justify-content: center; }
.go, .ghost { all: unset; cursor: pointer; margin-top: 8px; padding: 10px 18px; font-size: 14px; border-radius: 4px; }
.go { background: var(--ink); color: rgb(var(--bg)); }
.ghost { border: 1px solid var(--line); color: var(--ink-2); }
.go:focus-visible, .ghost:focus-visible, .close:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
</style>
