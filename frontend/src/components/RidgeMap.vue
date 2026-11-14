<script setup lang="ts">
// 主图「岭与峰」（规格 03 §5.2，画法 A 墨色等高线）。
// 地形 = 回答在阵营轴上的密度（按赞同数加权），每个阵营一座山；共识命题落在连接两峰的山脊上，分歧在下方逐行用蝴蝶条。
import { computed, ref } from 'vue'
import { contourDensity } from 'd3-contour'
import { geoPath } from 'd3-geo'
import type { Answer, Proposition, Topic } from '../api'
import { pct } from '../api'
import { campRate, dotR, gaussFrom, hasCamps, nodeR, orderedCamps, shape, stanceOf } from '../lib/geo'

const props = defineProps<{ topic: Topic; selected: string | null; selectedAnswer: string | null }>()
const emit = defineEmits<{ select: [id: string]; answer: [id: string] }>()

const W = 1050, X0 = 100, XW = 850
const px = (x: number) => X0 + x * XW

const t = computed(() => props.topic)
const split = computed(() => hasCamps(t.value))
const camps = computed(() => orderedCamps(t.value))
const left = computed(() => camps.value[0])
const right = computed(() => camps.value[camps.value.length - 1])
const propById = computed(() => Object.fromEntries(t.value.propositions.map(p => [p.id, p])))

const consensus = computed(() => t.value.consensus.map(id => propById.value[id]).filter(Boolean) as Proposition[])
const cruxes = computed(() => t.value.cruxes.map(c => propById.value[c.proposition]).filter(Boolean) as Proposition[])

// 纵向布局：上方留给共识文字，往下是地形，最下是分歧行
const LABEL_H = computed(() => (split.value ? Math.max(1, consensus.value.length) * 26 + 56 : 20))
const YC = computed(() => LABEL_H.value + 190)
const MAP_H = computed(() => YC.value + 225)
const ROW = 52
const Y_CRUX = computed(() => MAP_H.value + 50)
const H = computed(() => (cruxes.value.length ? Y_CRUX.value + cruxes.value.length * ROW : MAP_H.value + 10))

interface Pt { a: Answer; x: number; y: number }
const pts = computed<Pt[]>(() => t.value.answers.map(a => {
  const ax = a.x ?? 0.5 + gaussFrom(a.id + 'x') * 0.12
  return {
    a,
    x: px(Math.max(0, Math.min(1, ax))) + gaussFrom(a.id + 'j') * 5,
    y: YC.value + Math.max(-2.2, Math.min(2.2, gaussFrom(a.id))) * 68,
  }
}))

const levels = computed(() => {
  const cs = contourDensity<Pt>().x(d => d.x).y(d => d.y).weight(d => 1 + Math.log10(1 + d.a.votes))
    .size([W, MAP_H.value]).bandwidth(40).thresholds(12)(pts.value)
  const path = geoPath()
  return cs.map((c, i) => ({ d: path(c) ?? '', i, n: cs.length }))
})

// 山脊：从左峰到右峰向上拱起
const ridge = computed(() => {
  if (!split.value) return null
  const L = { x: px(left.value.center), y: YC.value - 24 }
  const R = { x: px(right.value.center), y: YC.value - 24 }
  const C = { x: (L.x + R.x) / 2, y: LABEL_H.value + 30 }
  const at = (u: number) => ({
    x: (1 - u) ** 2 * L.x + 2 * (1 - u) * u * C.x + u * u * R.x,
    y: (1 - u) ** 2 * L.y + 2 * (1 - u) * u * C.y + u * u * R.y,
  })
  return { d: `M${L.x},${L.y}Q${C.x},${C.y} ${R.x},${R.y}`, C, at }
})

const consPos = computed(() => {
  const r = ridge.value
  if (!r) return []
  const n = consensus.value.length
  return consensus.value.map((p, i) => ({ p, ...r.at(0.28 + (0.44 * (i + 0.5)) / n), ly: 40 + i * 26 }))
})

const cruxRows = computed(() => cruxes.value.map((p, i) => ({
  p, y: Y_CRUX.value + i * ROW,
  l: split.value ? campRate(p, left.value.id) : null,
  r: split.value ? campRate(p, right.value.id) : null,
})))

const BAR = 150
const hover = ref<string | null>(null)
const focus = computed(() => props.selected ?? hover.value)
const lowConf = (p: Proposition) => p.stated_by < 8
const peakLabel = (i: number) => (camps.value.length === 2 ? (i === 0 ? '从这边看' : '从那边看') : '一方')
const sigText = (ids: string[]) => (ids[0] && propById.value[ids[0]]?.text) || ''
const short = (s: string, n = 16) => (s.length > n ? s.slice(0, n) + '…' : s)
</script>

<template>
  <svg :viewBox="`0 0 ${W} ${H}`" class="map" role="img"
       :aria-label="`命题地形图：${camps.length} 个阵营，${consensus.length} 条共识，${cruxes.length} 个分歧点。地图下方有文字版。`">
    <defs>
      <filter id="inkblur"><feGaussianBlur stdDeviation="0.6" /></filter>
    </defs>

    <g class="wash">
      <path v-for="l in levels" :key="'w' + l.i" :d="l.d" :style="{ animationDelay: l.i * 70 + 'ms' }" />
    </g>
    <g class="lines" filter="url(#inkblur)">
      <path v-for="l in levels" :key="'l' + l.i" :d="l.d" pathLength="1"
            :style="{ animationDelay: l.i * 90 + 'ms', strokeOpacity: 0.22 + 0.58 * l.i / l.n }" />
    </g>

    <g class="dots" :class="{ focusing: !!focus }">
      <circle v-for="d in pts" :key="d.a.id" :cx="d.x" :cy="d.y" :r="dotR(d.a)"
              :class="[stanceOf(d.a, focus), { picked: selectedAnswer === d.a.id }]"
              tabindex="-1" @click="emit('answer', d.a.id)">
        <title>{{ d.a.author || '匿名用户' }} · 赞同 {{ d.a.votes }}：{{ short(d.a.excerpt, 40) }}</title>
      </circle>
    </g>

    <!-- 峰名 -->
    <template v-if="split">
      <g v-for="(c, i) in camps" :key="c.id" class="peak" :transform="`translate(${px(c.center)},${YC + 168})`">
        <text class="peak-name">{{ peakLabel(i) }} · {{ c.size }}</text>
        <text class="peak-camp" y="22">{{ c.label }}</text>
        <text v-if="sigText(c.signature)" class="peak-motto" y="40">更认同：{{ short(sigText(c.signature), 18) }}</text>
      </g>
    </template>
    <g v-else class="peak" :transform="`translate(${px(0.5)},${YC + 168})`">
      <text class="peak-name">{{ t.answers.length }} 个回答</text>
      <text class="peak-motto" y="22">没有分出清晰的两拨</text>
    </g>

    <!-- 山脊与共识 -->
    <template v-if="ridge">
      <path :d="ridge.d" class="ridge" pathLength="1" />
      <text :x="ridge.C.x" :y="18" class="ridge-label">{{ consensus.length ? '都看得见的' : '暂时没有双方都认的说法' }}</text>
      <g v-for="c in consPos" :key="c.p.id" class="node cons" :class="{ on: focus === c.p.id }" tabindex="0" role="button"
         :aria-label="`共识：${c.p.text}`"
         @click="emit('select', c.p.id)" @keydown.enter="emit('select', c.p.id)"
         @mouseenter="hover = c.p.id" @mouseleave="hover = null">
        <polyline :points="`${c.x},${c.y} ${c.x},${c.ly + 6} ${ridge.C.x + 10},${c.ly + 6}`" class="leader" />
        <path :d="shape(c.p.type, c.x, c.y, nodeR(c.p) * 0.8)" />
        <text :x="ridge.C.x + 16" :y="c.ly + 11">{{ c.p.text }}</text>
      </g>
    </template>

    <!-- 分歧行 -->
    <template v-if="cruxRows.length">
      <text :x="W / 2" :y="Y_CRUX - 32" class="valley-label">横看成岭，侧成峰</text>
      <g v-for="c in cruxRows" :key="c.p.id" class="node crux" :class="{ on: focus === c.p.id, low: lowConf(c.p) }"
         tabindex="0" role="button" :aria-label="`分歧：${c.p.text}`"
         @click="emit('select', c.p.id)" @keydown.enter="emit('select', c.p.id)"
         @mouseenter="hover = c.p.id" @mouseleave="hover = null">
        <rect :x="40" :y="c.y - 20" :width="W - 80" :height="ROW - 6" class="hit" />
        <text :x="W / 2" :y="c.y" text-anchor="middle">{{ c.p.text }}</text>
        <line :x1="W / 2 - BAR" :x2="W / 2 + BAR" :y1="c.y + 15" :y2="c.y + 15" class="track" />
        <line v-if="c.l != null" :x1="W / 2" :x2="W / 2 - BAR * c.l" :y1="c.y + 15" :y2="c.y + 15" class="bar" />
        <line v-if="c.r != null" :x1="W / 2" :x2="W / 2 + BAR * c.r" :y1="c.y + 15" :y2="c.y + 15" class="bar" />
        <line :x1="W / 2" :x2="W / 2" :y1="c.y + 8" :y2="c.y + 22" class="axis" />
        <path :d="shape(c.p.type, W / 2 - BAR - 22, c.y + 15, 5)" class="mark" />
        <template v-if="split">
          <text :x="W / 2 - BAR - 36" :y="c.y + 19" class="pct" text-anchor="end">{{ left.label }} {{ pct(c.l) }} 支持</text>
          <text :x="W / 2 + BAR + 12" :y="c.y + 19" class="pct">{{ right.label }} {{ pct(c.r) }} 支持</text>
        </template>
      </g>
    </template>
  </svg>
</template>

<style scoped>
.map { width: 100%; height: auto; display: block; overflow: visible; user-select: none; }
.wash path { fill: var(--wash); fill-opacity: .05; stroke: none; animation: fade 1.2s ease-out both; }
.lines path { fill: none; stroke: var(--ink); stroke-width: .8; stroke-dasharray: 1; animation: draw 1.6s ease-out both; }
@keyframes draw { from { stroke-dashoffset: 1 } to { stroke-dashoffset: 0 } }
@keyframes fade { from { opacity: 0 } }
.dots circle { fill: var(--ink); fill-opacity: .5; cursor: pointer; transition: fill .2s, fill-opacity .2s, r .2s; animation: fade .8s 1.2s both; }
.dots circle:hover { fill-opacity: .9; }
.dots circle.sup { fill: var(--sup); fill-opacity: .95; }
.dots circle.opp { fill: var(--opp); fill-opacity: .95; }
.dots circle.dim { fill-opacity: .08; }
.dots circle.picked { stroke: var(--ink); stroke-width: 2; fill-opacity: 1; }
.peak { animation: fade 1s 1.4s both; }
.peak-name { font-size: 16px; font-weight: 600; text-anchor: middle; fill: var(--ink); letter-spacing: .12em; }
.peak-camp { font-size: 14px; text-anchor: middle; fill: var(--ink); }
.peak-motto { font-size: 12px; text-anchor: middle; fill: var(--ink-2); }
.peak text { paint-order: stroke; stroke: var(--paper); stroke-width: 4px; }
.ridge { fill: none; stroke: var(--ink); stroke-width: 1.4; stroke-dasharray: .012 .008; animation: fade 1s 1.6s both; }
.ridge-label, .valley-label { font-size: 14px; text-anchor: middle; fill: var(--ink-2); letter-spacing: .4em; animation: fade 1s 1.8s both; }
.node { cursor: pointer; animation: fade .8s 2s both; outline: none; }
.node path { fill: var(--card); stroke: var(--ink); stroke-width: 1.4; transition: stroke-width .15s; }
.node.cons path { fill: var(--ink); }
.node text { font-size: 15px; fill: var(--ink); paint-order: stroke; stroke: var(--paper); stroke-width: 4px; }
.node .pct { font: 12px var(--sans); fill: var(--ink-2); stroke-width: 3px; }
.node:hover text, .node.on text, .node:focus-visible text { font-weight: 700; }
.node.on path, .node:focus-visible path { stroke-width: 2.6; }
.node.low .bar { stroke-dasharray: 4 3; }
.hit { fill: transparent; }
.node.crux:hover .hit, .node.crux.on .hit { fill: var(--paper-2); fill-opacity: .45; }
.track { stroke: var(--paper-2); stroke-width: 7; }
.axis { stroke: var(--ink); }
.bar { stroke: var(--sup); stroke-width: 7; }
.mark { fill: none !important; }
.leader { fill: none; stroke: var(--ink-3); stroke-width: .8; stroke-dasharray: 2 2; }
</style>
