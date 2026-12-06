<script setup lang="ts">
// 全站星空背景（规格 05 §7）。固定在视口后面，所有页面共用一块 Canvas 2D，不加载 three.js。
// 三层远近不同的星：鼠标移动、页面滚动时各层位移不同（视差，也就是产品名）；滚得快时星被拉成短线。
// 另有两团很淡的阵营色星云、偶尔一颗流星。页面通过 lib/sky.ts 触发：输入框聚焦时星被吸过去并出现轨道，
// 打字和点击迸出火花，起航时全屏跃迁。系统设置减少动效时只画静止的星。
// 流畅度（05 §8）：只在窗口尺寸真变了才重建画布（页面变长不重建），像素比最高 1.5；星云是单独一层，
// 每帧只改它的 CSS 位移（只合成不重绘）；星按颜色与透明度分桶批量填充；标签页隐藏时停画。
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { hash01 } from '../lib/geo'
import { skyPulse, skyState, WARP_MS } from '../lib/sky'
import { page } from '../lib/scroll'
import { pal, theme } from '../lib/theme'

// 亮色主题（规格 05 §3.1 星图集）：冷调纯白、方格网格、墨点星；火花、轨道、流星都改用墨色
let P = pal()
let FG = P.fgRgb, HI = P.hiRgb
let STAR_SCALE = P.light ? 0.45 : 1   // 纸上墨点比夜里的星更显眼，整体压淡
// 换主题时就地换色、重画星云，不刷新页面
watch(theme, () => {
  P = pal(); FG = P.fgRgb; HI = P.hiRgb; STAR_SCALE = P.light ? 0.45 : 1
  if (canvas.value) fit()
})

const canvas = ref<HTMLCanvasElement>()
const neb = ref<HTMLCanvasElement>()
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const MAX = 680
const STARS = Array.from({ length: MAX }, (_, i) => ({
  x: hash01('x' + i, 1), y: hash01('y' + i, 2), z: [0.22, 0.5, 1][i % 3] * (0.8 + hash01('z' + i, 5) * 0.4),
  r: 0.35 + hash01('r' + i, 3) ** 2 * 1.4, tw: hash01('t' + i, 4) * Math.PI * 2, ox: 0, oy: 0,
  warm: hash01('w' + i, 6) < 0.06, cool: hash01('c' + i, 7) < 0.08,
}))

let raf = 0
let W = 0, H = 0, count = 0
let nebulaPos = ''
// 星按"颜色 + 透明度档位"分桶，每桶一条路径、只填充一次：几百次 fill 变成二十来次
const ALPHA_STEPS = 12
const buckets = new Map<string, number[]>()
const mouse = { x: 0, y: 0, tx: 0, ty: 0 }
let lastY = scrollY, vel = 0, focusAmt = 0
let meteor: { x: number; y: number; t: number; a: number } | null = null
let nextMeteor = performance.now() + 4000

function onMove(e: PointerEvent) {
  mouse.tx = e.clientX / innerWidth - 0.5
  mouse.ty = e.clientY / innerHeight - 0.5
}
function onDown(e: PointerEvent) {
  const t = e.target as HTMLElement
  if (t.closest('input, textarea')) return
  skyPulse(e.clientX, e.clientY, 6, true)
}

/** 星云只在尺寸变化时画一次，之后整张作为单独一层随鼠标与滚动位移 */
function paintNebula() {
  const nebula = neb.value
  if (!nebula) return
  nebula.width = Math.ceil(W / 2); nebula.height = Math.ceil(H * 1.3 / 2)
  const g = nebula.getContext('2d')!
  const blob = (cx: number, cy: number, r: number, rgb: string, a: number) => {
    const gr = g.createRadialGradient(cx, cy, 0, cx, cy, r)
    gr.addColorStop(0, `rgba(${rgb},${a})`); gr.addColorStop(1, `rgba(${rgb},0)`)
    g.fillStyle = gr; g.fillRect(0, 0, nebula.width, nebula.height)
  }
  const w = nebula.width, h = nebula.height
  if (P.light) {
    // 冷调纯白：只留一团极淡的冷色晕，不要暖黄
    blob(w * 0.85, h * 0.15, w * 0.5, '9,105,218', 0.035)
    return
  }
  blob(w * 0.12, h * 0.2, w * 0.45, '86,212,221', 0.075)
  blob(w * 0.92, h * 0.55, w * 0.42, '240,136,62', 0.06)
  blob(w * 0.5, h * 0.95, w * 0.5, '120,130,255', 0.04)
}

function fit() {
  const c = canvas.value!
  const dpr = Math.min(devicePixelRatio, 1.5)
  W = innerWidth; H = innerHeight
  c.width = W * dpr; c.height = H * dpr
  c.getContext('2d')!.setTransform(dpr, 0, 0, dpr, 0, 0)
  count = Math.max(220, Math.min(MAX, Math.round(W * H / 2600)))
  paintNebula()
  if (reduced) draw(performance.now())
}

function draw(now: number) {
  const g = canvas.value!.getContext('2d')!
  mouse.x += (mouse.tx - mouse.x) * 0.05
  mouse.y += (mouse.ty - mouse.y) * 0.05
  const sy = page.y   // 缓存值：帧回调里读 scrollY 可能强制回流
  vel += ((sy - lastY) - vel) * 0.25; lastY = sy
  // 滚得快时星被拉成短线；慢滚不拉，避免像下雨
  const sv = Math.abs(vel) > 6 ? vel - Math.sign(vel) * 6 : 0
  const streak = reduced ? 0 : Math.max(-22, Math.min(22, sv * 0.35))

  // 聚焦：输入框中心
  const fe = skyState.focus
  focusAmt += ((fe ? 1 : 0) - focusAmt) * 0.06
  let fx = W / 2, fy = H / 2, fw = 0, fh = 0
  if (fe) { const r = fe.getBoundingClientRect(); fx = r.left + r.width / 2; fy = r.top + r.height / 2; fw = r.width; fh = r.height }
  // 跃迁：起航后 1.6 秒内，先猛地拉长再慢慢收回
  const wp = (now - skyState.warpAt) / WARP_MS
  const warp = reduced || wp < 0 || wp > 1 ? 0 : Math.sin(Math.min(1, wp * 2.2) * Math.PI / 2) * (1 - Math.max(0, wp - 0.45) / 0.55)
  const wcx = fe ? fx : W / 2, wcy = fe ? fy : H / 2

  g.clearRect(0, 0, W, H)
  // 亮色：横平竖直的格子（和页头分格是同一种语言），随鼠标与滚动轻微错位
  if (P.light) {
    const cell = W < 700 ? 88 : 128
    const ox = ((-mouse.x * 18) % cell + cell) % cell, oy = ((-sy * 0.12 - mouse.y * 12) % cell + cell) % cell
    g.strokeStyle = 'rgba(31,35,40,.06)'; g.lineWidth = 1
    g.beginPath()
    for (let x = ox - cell; x < W + cell; x += cell) { g.moveTo(Math.round(x) + 0.5, 0); g.lineTo(Math.round(x) + 0.5, H) }
    for (let y = oy - cell; y < H + cell; y += cell) { g.moveTo(0, Math.round(y) + 0.5); g.lineTo(W, Math.round(y) + 0.5) }
    g.stroke()
  }
  // 视口被压到 0 宽或 0 高时星云画布也是 0，drawImage 会抛错
  const nx = -mouse.x * 30, ny = -mouse.y * 20 - (sy * 0.04) % (H * 0.3)
  const pos = `translate3d(${nx.toFixed(1)}px,${ny.toFixed(1)}px,0)`
  if (pos !== nebulaPos && neb.value) { nebulaPos = pos; neb.value.style.transform = pos }

  for (let i = 0; i < count; i++) {
    const s = STARS[i]
    let x = ((s.x * W - mouse.x * 70 * s.z) % W + W) % W
    let y = ((s.y * H - sy * 0.22 * s.z - mouse.y * 40 * s.z) % H + H) % H
    // 被输入框吸过去一点
    if (focusAmt > 0.01) {
      const dx = fx - x, dy = fy - y, d = Math.hypot(dx, dy)
      const f = focusAmt * 0.32 * Math.exp(-d / 360) * s.z
      s.ox += (dx * f - s.ox) * 0.08; s.oy += (dy * f - s.oy) * 0.08
    } else { s.ox *= 0.92; s.oy *= 0.92 }
    x += s.ox; y += s.oy
    const tw = reduced ? 1 : 0.7 + 0.3 * Math.sin(now / 1300 + s.tw)
    let a = (0.22 + 0.6 * s.z) * tw * STAR_SCALE
    const rad = s.r * (0.6 + s.z * 0.7)
    const col = P.light ? (s.warm ? '130,80,223' : s.cool ? '10,125,134' : FG) : s.warm ? '240,170,120' : s.cool ? '150,225,235' : FG
    let lx = 0, ly = streak * s.z
    if (warp > 0) {
      const dx = x - wcx, dy = y - wcy
      x += dx * warp * 0.08; y += dy * warp * 0.08
      lx = dx * warp * 0.35 * s.z; ly += dy * warp * 0.35 * s.z
      a = Math.min(1, a + warp * 0.6)
    }
    if (Math.abs(lx) + Math.abs(ly) > 1.5) {
      g.strokeStyle = `rgba(${col},${a})`; g.lineWidth = rad * 1.4
      g.beginPath(); g.moveTo(x, y); g.lineTo(x - lx, y - ly); g.stroke()
    } else {
      const key = col + '|' + Math.max(1, Math.round(Math.min(1, a) * ALPHA_STEPS))
      let arr = buckets.get(key)
      if (!arr) buckets.set(key, arr = [])
      arr.push(x, y, rad)
    }
  }
  for (const [key, arr] of buckets) {
    if (!arr.length) continue
    const [col, step] = key.split('|')
    g.fillStyle = `rgba(${col},${+step / ALPHA_STEPS})`
    g.beginPath()
    for (let k = 0; k < arr.length; k += 3) { g.moveTo(arr[k] + arr[k + 2], arr[k + 1]); g.arc(arr[k], arr[k + 1], arr[k + 2], 0, Math.PI * 2) }
    g.fill()
    arr.length = 0
  }
  if (reduced) return

  // 输入框外的虚线轨道和绕着跑的小卫星
  if (focusAmt > 0.02 && fw) {
    const rx = fw / 2 + 30, ry = fh / 2 + 26
    g.save()
    g.strokeStyle = `rgba(${FG},${focusAmt * 0.28})`; g.lineWidth = 1
    g.setLineDash([3, 7]); g.lineDashOffset = -now / 40
    g.beginPath(); g.ellipse(fx, fy, rx * (1.15 - focusAmt * 0.15), ry * (1.6 - focusAmt * 0.6), 0, 0, Math.PI * 2); g.stroke()
    g.restore()
    const th = now / 1100
    g.fillStyle = `rgba(${FG},${focusAmt * 0.9})`
    g.beginPath(); g.arc(fx + Math.cos(th) * rx, fy + Math.sin(th) * ry, 2.2, 0, Math.PI * 2); g.fill()
  }

  // 火花与波纹
  for (let k = skyState.pulses.length - 1; k >= 0; k--) {
    const p = skyState.pulses[k]
    const age = Math.max(0, (now - p.t) / 750)   // rAF 的时间戳可能比点击时刻还早一点
    if (age >= 1) { skyState.pulses.splice(k, 1); continue }
    const e = 1 - (1 - age) ** 3
    if (p.ring) {
      g.strokeStyle = `rgba(${FG},${(1 - age) * 0.45})`; g.lineWidth = 1
      g.beginPath(); g.arc(p.x, p.y, 4 + e * 34, 0, Math.PI * 2); g.stroke()
    }
    for (let j = 0; j < p.n; j++) {
      const ang = hash01(String(p.t) + j, 9) * Math.PI * 2, sp = 14 + hash01(String(p.t) + j, 8) * 26
      g.fillStyle = `rgba(${FG},${(1 - age) * 0.9})`
      g.beginPath(); g.arc(p.x + Math.cos(ang) * sp * e, p.y + Math.sin(ang) * sp * e - age * 8, 1.3 * (1 - age) + 0.3, 0, Math.PI * 2); g.fill()
    }
  }

  // 流星
  if (!meteor && now > nextMeteor && !document.hidden) {
    meteor = { x: W * (0.3 + Math.random() * 0.7), y: H * Math.random() * 0.4, t: now, a: Math.PI * (0.78 + Math.random() * 0.1) }
  }
  if (meteor) {
    const age = (now - meteor.t) / 900
    if (age >= 1) { meteor = null; nextMeteor = now + 7000 + Math.random() * 9000 }
    else {
      const d = age * 420, len = 120 * Math.sin(age * Math.PI)
      const hx = meteor.x + Math.cos(meteor.a) * d, hy = meteor.y + Math.sin(meteor.a) * d
      const gr = g.createLinearGradient(hx, hy, hx - Math.cos(meteor.a) * len, hy - Math.sin(meteor.a) * len)
      gr.addColorStop(0, `rgba(${HI},${0.8 * Math.sin(age * Math.PI)})`); gr.addColorStop(1, `rgba(${HI},0)`)
      g.strokeStyle = gr; g.lineWidth = 1.2
      g.beginPath(); g.moveTo(hx, hy); g.lineTo(hx - Math.cos(meteor.a) * len, hy - Math.sin(meteor.a) * len); g.stroke()
    }
  }
}

// 只在视口尺寸真的变了才重建：页面内容变长（载入列表、图片）不会触发
function onResize() { if (innerWidth !== W || innerHeight !== H) fit() }
let onScrollStill: (() => void) | null = null
function onVisible() {
  cancelAnimationFrame(raf)
  if (!document.hidden && !reduced) raf = requestAnimationFrame(loop)
}
function loop(now: number) { raf = requestAnimationFrame(loop); draw(now) }

onMounted(() => {
  fit()
  addEventListener('resize', onResize)
  if (reduced) {
    onScrollStill = () => draw(performance.now())
    addEventListener('scroll', onScrollStill, { passive: true })
    return
  }
  addEventListener('pointermove', onMove, { passive: true })
  addEventListener('pointerdown', onDown, { passive: true })
  document.addEventListener('visibilitychange', onVisible)
  raf = requestAnimationFrame(loop)
})
onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  removeEventListener('resize', onResize)
  if (onScrollStill) removeEventListener('scroll', onScrollStill)
  document.removeEventListener('visibilitychange', onVisible)
  removeEventListener('pointermove', onMove)
  removeEventListener('pointerdown', onDown)
})
</script>

<template>
  <canvas ref="neb" class="nebula" aria-hidden="true" />
  <canvas ref="canvas" class="space" aria-hidden="true" />
</template>

<style scoped>
.space { position: fixed; inset: 0; width: 100vw; height: 100vh; display: block; pointer-events: none; z-index: -1; }
.nebula { position: fixed; left: 0; top: 0; width: 100vw; height: 130vh; display: block; pointer-events: none; z-index: -1; will-change: transform; }
</style>
