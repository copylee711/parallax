<script setup lang="ts">
// 关于页（规格 05 §7）：一张随滚动讲解的星图。右边的画布钉在视口里，左边每滚过一段说明，星图就演下一步：
// 回答是星 → 两位判官读立场 → 聚成星球 → 光桥（共识）→ 断层（分歧）→ 光年（按年份排开）→ 视差（名字的由来）。
// 这里的星是示意，不是哪个议题的真实数据。下面照旧是做法、数据来源与局限。
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { BRAND } from '../brand'
import { gauss, rand } from '../lib/rng'
import { watch } from 'vue'
import { pal, theme } from '../lib/theme'

let { hiRgb: HI, fgRgb: FG, hi: HI_HEX } = pal()   // 亮色主题下画布线条改墨色；换主题时就地换色，不刷新
watch(theme, () => ({ hiRgb: HI, fgRgb: FG, hi: HI_HEX } = pal()))
document.title = `关于 · ${BRAND}`

const STEPS = [
  { k: 'question', t: '一个有争议的问题', p: '比如"程序员 35 岁危机是真的吗"。知乎上有几十个回答，各说各的，读完也很难说清大家到底在吵什么。' },
  { k: 'stars', t: '每个回答是一颗星', p: '按不同问法、不同年份在知乎检索，每读到一个回答，星空里就多一颗星。赞同越多，星越亮。' },
  { k: 'judge', t: '两位判官读立场', p: '大模型先把回答里的观点合并成十几条命题，再请两个独立的判官模型，判断每个回答认不认同每条命题。两位意见不一致的，不算。' },
  { k: 'planets', t: '同一种看法，聚成一颗星球', p: '立场相近的回答被"引力"拉到一起。一场争论通常会聚成两颗星球；没站队的回答散在中间，是星尘。' },
  { k: 'bridge', t: '两边都认的，是光桥', p: '有些说法，两颗星球上的大多数人都认。它们是共识，先把它们找出来，争论就小了一半。' },
  { k: 'fault', t: '真正吵的，是断层', p: '有些说法，一边认、一边不认。这才是分歧所在。再看它是事实之争（能查证）、取舍不同（没有对错），还是对未来的判断。' },
  { k: 'time', t: '星光有年份', p: '把星按回答发出的年份排开：越靠左，光出发得越早。几年前的判断，今天应验了吗？' },
  { k: 'parallax', t: '为什么叫 Parallax', p: '视差：站的位置不同，看到的星就不同，天文学家正是靠视差量出星有多远。一场争论里，每个人也只看见自己那一面。移动鼠标试试。' },
]
const step = ref(0)
const canvas = ref<HTMLCanvasElement>()
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches

// 示意星：64 颗，两个阵营 + 少量星尘
const N = 64
const STARS = Array.from({ length: N }, (_, i) => {
  const r = rand('about' + i)
  const camp = i % 9 === 0 ? -1 : r() < 0.45 ? 0 : 1
  const year = 2012 + Math.floor(r() ** 0.8 * 15)
  return {
    camp, year, b: 0.6 + r() * 0.8, d: r() * 0.5, z: [0.3, 0.6, 1][i % 3],
    scatter: [(r() - 0.5) * 2, (r() - 0.5) * 1.6],
    planet: camp < 0 ? [(r() - 0.5) * 0.5, (r() - 0.5) * 1.2] : [(camp ? 0.42 : -0.42) + gauss(r) * 0.11, gauss(r) * 0.12],
    lane: camp < 0 ? 0 : camp ? 0.22 : -0.22, jit: gauss(r) * 0.05,
    bridge: r() < 0.75, side: r() < 0.82,
    x: 0, y: 0, cr: 230, cg: 237, cb: 243, a: 0,
  }
})
const COL: Record<string, [number, number, number]> = { a: [86, 212, 221], b: [240, 136, 62], w: [230, 237, 243], g: [139, 148, 158], s: [63, 185, 80], o: [248, 81, 73] }

let raf = 0, io: IntersectionObserver | null = null, t0 = performance.now()
const mouse = { x: 0, y: 0, tx: 0, ty: 0 }
function onMove(e: PointerEvent) { mouse.tx = e.clientX / innerWidth - 0.5; mouse.ty = e.clientY / innerHeight - 0.5 }

function draw(now: number) {
  raf = requestAnimationFrame(draw)
  const c = canvas.value
  if (!c) return
  const w = c.clientWidth, h = c.clientHeight, dpr = Math.min(devicePixelRatio, 2)
  if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) { c.width = w * dpr; c.height = h * dpr }
  const g = c.getContext('2d')!
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  g.clearRect(0, 0, w, h)
  const k = STEPS[step.value].k
  const S = Math.min(w, h) * 0.46, cx = w / 2, cy = h / 2
  const tt = (now - t0) / 1000
  mouse.x += (mouse.tx - mouse.x) * 0.06; mouse.y += (mouse.ty - mouse.y) * 0.06
  const ease = reduced ? 1 : 0.06

  // 背景装饰：光桥、断层、时间轴
  if (k === 'bridge') {
    g.strokeStyle = `rgba(${HI},.55)`; g.lineWidth = 1.2
    g.beginPath(); g.moveTo(cx - 0.42 * S, cy); g.quadraticCurveTo(cx, cy - 0.9 * S, cx + 0.42 * S, cy); g.stroke()
    const u = (tt * 0.3) % 1, bx = (1 - u) ** 2 * -0.42 + 2 * (1 - u) * u * 0 + u * u * 0.42, by = 2 * (1 - u) * u * -0.9
    g.fillStyle = HI_HEX; g.beginPath(); g.arc(cx + bx * S, cy + by * S / 2 * 2 * 0.5, 3, 0, Math.PI * 2); g.fill()
  }
  if (k === 'fault') {
    const r = rand('fault-about')
    g.strokeStyle = `rgba(${HI},${0.35 + 0.15 * Math.sin(tt * 3)})`; g.lineWidth = 1
    g.beginPath(); g.moveTo(cx, cy - 0.75 * S)
    for (let y = -0.75; y < 0.75; y += 0.08) g.lineTo(cx + (r() - 0.5) * 0.05 * S, cy + y * S)
    g.stroke()
  }
  if (k === 'time') {
    g.strokeStyle = `rgba(${HI},.15)`; g.lineWidth = 1
    g.beginPath(); g.moveTo(cx - 0.9 * S, cy + 0.55 * S); g.lineTo(cx + 0.9 * S, cy + 0.55 * S); g.stroke()
    g.fillStyle = `rgba(${FG},.6)`; g.font = '11px "JetBrains Mono Variable", monospace'; g.textAlign = 'center'
    for (let y = 2012; y <= 2026; y += 2) g.fillText(String(y), cx + (-0.9 + ((y - 2012) / 14) * 1.8) * S, cy + 0.62 * S)
  }
  if (k === 'planets' || k === 'bridge' || k === 'fault' || k === 'parallax') {
    for (const [side, rgb] of [[-1, COL.a], [1, COL.b]] as const) {
      const gr = g.createRadialGradient(cx + side * 0.42 * S, cy, 0, cx + side * 0.42 * S, cy, 0.36 * S)
      gr.addColorStop(0, `rgba(${rgb.join(',')},.16)`); gr.addColorStop(1, `rgba(${rgb.join(',')},0)`)
      g.fillStyle = gr; g.fillRect(0, 0, w, h)
      g.strokeStyle = `rgba(${rgb.join(',')},.28)`
      g.beginPath(); g.ellipse(cx + side * 0.42 * S, cy, 0.3 * S, 0.12 * S, 0, 0, Math.PI * 2); g.stroke()
    }
  }

  for (let i = 0; i < N; i++) {
    const s = STARS[i]
    let tx = 0, ty = 0, col = COL.w, a = 0.85
    if (k === 'question') { [tx, ty] = s.scatter; a = 0.12 }
    else if (k === 'stars' || k === 'judge') { [tx, ty] = s.scatter; a = 0.55 + 0.4 * s.b / 1.4 }
    else if (k === 'time') { tx = -0.9 + ((s.year - 2012) / 14) * 1.8; ty = -s.lane * 1.3 + s.jit; col = s.camp < 0 ? COL.g : s.camp ? COL.b : COL.a }
    else {
      [tx, ty] = s.planet
      col = s.camp < 0 ? COL.g : s.camp ? COL.b : COL.a
      if (k === 'bridge') { if (s.camp >= 0 && s.bridge) col = COL.w; else a = 0.25 }
      if (k === 'fault') { if (s.camp >= 0) col = (s.camp === 0) === s.side ? COL.o : COL.s; else a = 0.2 }
      if (s.camp < 0) a = 0.4
    }
    if (k === 'judge') {
      // 两位判官的扫描线来回走，扫过的星闪一下绿或红
      const scan = Math.sin(tt * 0.9) * 1.05, scan2 = Math.sin(tt * 0.9 + 2.2) * 1.05
      const near = Math.min(Math.abs(s.scatter[0] - scan), Math.abs(s.scatter[0] - scan2))
      if (near < 0.08) col = s.side ? COL.s : COL.o
    }
    // 视差：三层远近不同，跟鼠标错开
    const px = k === 'parallax' ? -mouse.x * 0.5 * s.z : -mouse.x * 0.04 * s.z
    const py = k === 'parallax' ? -mouse.y * 0.3 * s.z : 0
    const e = reduced ? 1 : Math.max(0, Math.min(1, ease * (1.2 - s.d)))
    s.x += (tx + px - s.x) * e; s.y += (ty + py - s.y) * e
    s.cr += (col[0] - s.cr) * 0.08; s.cg += (col[1] - s.cg) * 0.08; s.cb += (col[2] - s.cb) * 0.08
    s.a += (a - s.a) * 0.06
    const tw = reduced ? 1 : 0.8 + 0.2 * Math.sin(tt * 1.7 + i)
    const rad = (k === 'parallax' ? 0.8 + s.z * 1.6 : 1.1 + s.b) * (k === 'stars' ? 1.15 : 1)
    g.fillStyle = `rgba(${s.cr | 0},${s.cg | 0},${s.cb | 0},${s.a * tw})`
    g.beginPath(); g.arc(cx + s.x * S, cy + s.y * S, rad, 0, Math.PI * 2); g.fill()
  }
  if (k === 'judge') {
    for (const ph of [0, 2.2]) {
      const x = cx + Math.sin(tt * 0.9 + ph) * 1.05 * S
      const gr = g.createLinearGradient(x - 30, 0, x + 30, 0)
      gr.addColorStop(0, `rgba(${FG},0)`); gr.addColorStop(0.5, `rgba(${FG},.12)`); gr.addColorStop(1, `rgba(${FG},0)`)
      g.fillStyle = gr; g.fillRect(x - 30, cy - 0.8 * S, 60, 1.6 * S)
    }
  }
}

onMounted(() => {
  io = new IntersectionObserver(es => {
    for (const e of es) if (e.isIntersecting) step.value = Number((e.target as HTMLElement).dataset.i)
  }, { rootMargin: '-45% 0px -45% 0px' })
  document.querySelectorAll('.step').forEach(el => io!.observe(el))
  addEventListener('pointermove', onMove, { passive: true })
  t0 = performance.now()
  raf = requestAnimationFrame(draw)
})
onBeforeUnmount(() => { cancelAnimationFrame(raf); io?.disconnect(); removeEventListener('pointermove', onMove) })
</script>

<template>
  <div class="about">
    <section class="story">
      <div class="steps">
        <div class="intro">
          <div class="label">about · {{ BRAND }}</div>
          <h1>一场争论，画成一张星图</h1>
          <p>往下滚，看一个问题是怎么变成星图的。</p>
        </div>
        <div v-for="(s, i) in STEPS" :key="s.k" class="step" :class="{ on: step === i }" :data-i="i">
          <span class="label">{{ String(i + 1).padStart(2, '0') }} · {{ s.k }}</span>
          <h2>{{ s.t }}</h2>
          <p>{{ s.p }}</p>
        </div>
      </div>
      <div class="pin">
        <canvas ref="canvas" class="chart" aria-hidden="true" />
        <span class="mono note">示意 · 不是真实议题的数据</span>
      </div>
    </section>

    <article class="wrap tail">
      <h2 class="section-title" data-label="method">怎么做的</h2>
      <ol>
        <li>用知乎开放平台的搜索接口，按不同问法、不同年份分批检索，读到几十个相关回答的摘要。</li>
        <li>大模型从每个回答里抽出主张，再把意思相同的合并成十几条命题。</li>
        <li>两个独立的判官模型分别判断每个回答对每条命题的立场，意见不一致的不计。</li>
        <li>按立场把回答聚成几拨，算出每条命题在各方的支持率：各方都支持的是共识，各方相反的是分歧。</li>
      </ol>
      <h2 class="section-title" data-label="sources-and-limits">数据来源与局限</h2>
      <ul>
        <li>数据来自知乎开放平台，只用回答摘要，不抓取原文页面。每颗星都链接回原回答。</li>
        <li>搜索结果偏向高赞回答，不代表全体知乎用户。</li>
        <li>摘要可能截断作者的真实意思，讽刺和反话容易判错。阵营是算法聚出来的，不是作者自己选的。</li>
        <li>内容由 AI 分析，可能有误。</li>
      </ul>
      <p class="label">知乎黑客松 S3「AI × 知识与探索」参赛作品 · 主持人刘看山</p>
    </article>
  </div>
</template>

<style scoped>
.story { position: relative; display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.25fr); max-width: 1280px; margin: 0 auto; padding: 0 24px; }
.steps { position: relative; z-index: 1; }
.intro { min-height: 70vh; display: flex; flex-direction: column; justify-content: center; }
.intro h1 { font-size: clamp(30px, 3.8vw, 50px); font-weight: 400; margin: 12px 0 10px; line-height: 1.25; text-wrap: balance; }
.intro p { color: var(--ink-2); }
.step { min-height: 78vh; display: flex; flex-direction: column; justify-content: center; max-width: 30em; opacity: .25; transition: opacity .6s, transform .6s cubic-bezier(.16, 1, .3, 1); transform: translateX(-8px); }
.step.on { opacity: 1; transform: none; }
.step h2 { font-size: clamp(24px, 2.6vw, 34px); font-weight: 430; margin: 10px 0 12px; }
.step p { color: var(--ink-2); font-size: 16px; line-height: 1.85; margin: 0; }
.step:last-child { min-height: 90vh; }
.pin { position: sticky; top: calc(var(--top-h) + 4vh); height: calc(92vh - var(--top-h)); align-self: start; }
.chart { width: 100%; height: 100%; display: block; }
.note { position: absolute; right: 8px; bottom: 8px; font-size: 10px; color: var(--ink-3); }
.tail { position: relative; z-index: 2; background: var(--paper); max-width: 760px; padding-top: 40px; padding-bottom: 100px; }
.tail .section-title { margin-top: 48px; }
.tail li { color: var(--ink-2); margin: 8px 0; }
@media (max-width: 820px) {
  .story { grid-template-columns: 1fr; padding: 0 16px; }
  .pin { grid-row: 1; position: sticky; top: var(--top-h); height: 34vh; z-index: 0; background: linear-gradient(var(--paper) 80%, transparent); }
  .steps { grid-row: 2; }
  .intro { min-height: 28vh; }
  .step { min-height: 60vh; }
}
</style>
