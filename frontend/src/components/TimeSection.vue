<script setup lang="ts">
// 时间轴「星光的年份」（03 §5.5，视觉按 05）：头图是几层星光（每层 = 一个时间片里回答在两颗星球之间的分布，越早越靠上越淡），
// 下面是每条分歧命题按时间片的净支持率趋势线，回答数不足的时间片断开。
import { computed, ref } from 'vue'
import type { Topic } from '../api'
import { hasCamps, orderedCamps } from '../lib/geo'
import { recentHeavy } from '../lenses/shared'
import PredictionCard from './PredictionCard.vue'

const props = defineProps<{ topic: Topic }>()
const emit = defineEmits<{ select: [id: string] }>()

const bands = computed(() => props.topic.timeline?.bands ?? [])
const preds = computed(() => props.topic.timeline?.predictions ?? [])
// 近期的事：早年的回答多半说的是别的事件，不画年份对比
const recent = computed(() => recentHeavy(props.topic))
const split = computed(() => hasCamps(props.topic))
const camps = computed(() => orderedCamps(props.topic))

// ---- 几层星光 ----
const W = 1000, N = 120, X0 = 110, XW = 840
const px = (x: number) => X0 + x * XW
// "近一年"的起止为空：当作上一个时间片结束之后的全部
const ranges = computed(() => bands.value.map((b, i) => [b.from ?? bands.value[i - 1]?.to ?? 0, b.to ?? Infinity] as const))
const layers = computed(() => {
  const list = ranges.value.map(([f, t]) => props.topic.answers.filter(a => a.x != null && a.created_at >= f && a.created_at < t))
  const maxN = Math.max(1, ...list.map(l => l.length))
  return bands.value.map((b, i) => {
    const xs = list[i]
    const k = Array.from({ length: N + 1 }, (_, j) => xs.reduce((s, a) =>
      s + (1 + Math.log10(1 + a.votes)) * Math.exp(-((((j / N) - a.x!) / 0.07) ** 2) / 2), 0))
    const m = Math.max(...k) || 1
    const base = 70 + i * 42
    const amp = xs.length ? 20 + 46 * Math.sqrt(xs.length / maxN) : 0
    const pts = k.map((v, j) => `${px(j / N).toFixed(1)},${(base - (v / m) * amp).toFixed(1)}`)
    return { i, b, n: xs.length, base, d: `M${px(0)},${base}L${pts.join('L')}L${px(1)},${base}Z`,
      edge: `M${pts.join('L')}`, op: 0.25 + 0.75 * (i / Math.max(1, bands.value.length - 1)) }
  })
})
const MH = computed(() => 70 + bands.value.length * 42 + 30)

// ---- 趋势线 ----
const TW = 1000, TH = 260, TX0 = 60, TX1 = 760
const cruxIds = computed(() => props.topic.cruxes.map(c => c.proposition))
const text = (id: string) => props.topic.propositions.find(p => p.id === id)?.text ?? id
const tx = (i: number) => TX0 + (bands.value.length <= 1 ? 0 : (i * (TX1 - TX0)) / (bands.value.length - 1))
const ty = (v: number) => 20 + ((1 - v) / 2) * (TH - 50)
const MIN_N = 3
const lines = computed(() => cruxIds.value.map((id, k) => {
  const segs: string[] = []
  let cur: string[] = []
  const dots: { x: number; y: number; v: number }[] = []
  bands.value.forEach((b, i) => {
    const v = b.net_support[id]
    if (v == null || b.answer_count < MIN_N) {
      if (cur.length > 1) segs.push('M' + cur.join('L'))
      cur = []
      return
    }
    cur.push(`${tx(i)},${ty(v)}`)
    dots.push({ x: tx(i), y: ty(v), v })
  })
  if (cur.length > 1) segs.push('M' + cur.join('L'))
  const last = dots[dots.length - 1]
  return { id, k, d: segs.join(''), dots, last }
}))
const hover = ref<string | null>(null)
const shortText = (s: string) => (s.length > 15 ? s.slice(0, 15) + '…' : s)
// 末端标签避免重叠：按 y 排序后最小间距 18
const labelY = computed(() => {
  const arr = lines.value.filter(l => l.last).map(l => ({ id: l.id, y: l.last!.y })).sort((a, b) => a.y - b.y)
  for (let i = 1; i < arr.length; i++) if (arr[i].y - arr[i - 1].y < 18) arr[i].y = arr[i - 1].y + 18
  return Object.fromEntries(arr.map(a => [a.id, a.y]))
})
const tone = (k: number) => `color-mix(in srgb, var(--ink) ${100 - k * 14}%, var(--paper))`
</script>

<template>
  <section v-if="bands.length >= 2 && !recent" class="time">
    <h2 class="section-title" data-label="light-years">星光的年份 <small>每一层是那几年的回答落在两颗星球之间的哪里；越靠上，光出发得越早</small></h2>
    <svg :viewBox="`0 0 ${W} ${MH}`" class="layers" role="img" aria-label="各时间片回答在两颗星球之间的分布">
      <defs>
        <linearGradient id="ly-grad" x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stop-color="var(--camp-a)" /><stop offset=".5" stop-color="var(--wash)" /><stop offset="1" stop-color="var(--camp-b)" />
        </linearGradient>
      </defs>
      <g v-for="l in layers" :key="l.i" class="layer" :style="{ animationDelay: l.i * 140 + 'ms' }">
        <path :d="l.d" class="fill" :style="{ fillOpacity: 0.05 + l.op * 0.12 }" />
        <path :d="l.edge" class="edge" :style="{ strokeOpacity: l.op }" />
        <text :x="X0 - 14" :y="l.base + 4" class="band sans">{{ l.b.label }}</text>
        <text :x="X0 - 14" :y="l.base + 18" class="n sans">{{ l.n }} 个</text>
      </g>
      <template v-if="split">
        <text :x="px(0.02)" :y="MH - 6" class="side sans">← {{ camps[0].label }}</text>
        <text :x="px(0.98)" :y="MH - 6" class="side sans" text-anchor="end">{{ camps[camps.length - 1].label }} →</text>
      </template>
    </svg>

    <h3 class="sub">分歧点这些年的走向 <small class="sans faint">纵轴：支持的回答比反对的多多少（净支持率）</small></h3>
    <svg v-if="lines.length" :viewBox="`0 0 ${TW} ${TH}`" class="trend" role="img" aria-label="分歧命题净支持率随时间变化">
      <line :x1="TX0" :x2="TX1" :y1="ty(0)" :y2="ty(0)" class="zero" />
      <text :x="TX0 - 8" :y="ty(1) + 4" class="ax sans" text-anchor="end">都支持</text>
      <text :x="TX0 - 8" :y="ty(0) + 4" class="ax sans" text-anchor="end">持平</text>
      <text :x="TX0 - 8" :y="ty(-1) + 4" class="ax sans" text-anchor="end">都反对</text>
      <text v-for="(b, i) in bands" :key="b.label" :x="tx(i)" :y="TH - 6" class="ax sans" text-anchor="middle">{{ b.label }}</text>
      <g v-for="l in lines" :key="l.id" class="line" :class="{ on: hover === l.id, off: hover && hover !== l.id }"
         @mouseenter="hover = l.id" @mouseleave="hover = null" @click="emit('select', l.id)">
        <path :d="l.d" :style="{ stroke: tone(l.k) }" />
        <circle v-for="(d, j) in l.dots" :key="j" :cx="d.x" :cy="d.y" r="3.2" :style="{ fill: tone(l.k) }" />
        <text v-if="l.last" :x="TX1 + 12" :y="labelY[l.id] + 4" class="lab">{{ shortText(text(l.id)) }}</text>
      </g>
    </svg>
    <p class="sans small faint">某个时间片里表态的回答少于 {{ MIN_N }} 个时，线在那里断开。</p>
    <template v-if="preds.length">
      <h3 class="sub">星光到站 <small class="sans faint">几年前回答里的预测，用之后发布的公开报道回头核对；点开看结果</small></h3>
      <div class="preds"><PredictionCard v-for="p in preds" :key="p.id" :p="p" :topic="topic" /></div>
    </template>
    <p v-else class="sans small faint">这张图还没做预测的回头检验：星光还没走完回头的路。</p>
  </section>
  <section v-else class="time">
    <h2 class="section-title" data-label="light-years">星光的年份</h2>
    <p v-if="recent" class="muted">这是近期的事：一半以上的回答发在最近半年。更早的回答多半说的是别的比赛或事件，不拿来做年份对比。</p>
    <p v-else class="muted">这个话题太新了，星光还没走完回头的路。</p>
  </section>
</template>

<style scoped>
.time { margin-top: 72px; }
.layers, .trend { width: 100%; height: auto; display: block; overflow: visible; }
.layer { animation: rise 1s cubic-bezier(.2,.7,.2,1) both; }
@keyframes rise { from { opacity: 0; transform: translateY(16px) } }
.fill { fill: url(#ly-grad); }
.layer:last-child .edge { stroke-width: 1.8; }
.edge { fill: none; stroke: url(#ly-grad); stroke-width: 1.2; }
.band { font-size: 12px; fill: var(--ink-2); text-anchor: end; }
.n { font-size: 11px; fill: var(--ink-3); text-anchor: end; }
.side { font-size: 12px; fill: var(--ink-2); }
.sub { font-size: 17px; margin: 36px 0 8px; }
.sub small { font-size: 12px; font-weight: 400; margin-left: 8px; }
.zero { stroke: var(--paper-2); stroke-dasharray: 3 3; }
.ax { font-size: 11px; fill: var(--ink-3); }
.line { cursor: pointer; transition: opacity .2s; }
.line path { fill: none; stroke-width: 2; }
.line.on path { stroke-width: 3.2; }
.line.off { opacity: .18; }
.lab { font-size: 13px; fill: var(--ink); }
.small { font-size: 12px; }
.preds { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 12px; margin-bottom: 12px; }
</style>
