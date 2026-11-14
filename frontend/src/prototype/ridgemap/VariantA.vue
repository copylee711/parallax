<script setup lang="ts">
// PROTOTYPE 变体 A：墨色等高线（俯视）。
// 地形 = 回答密度（按赞同数加权），两座山是两个阵营；共识命题在连接两峰的山脊上，分歧命题在谷地里。
import { computed, ref } from 'vue'
import { contourDensity } from 'd3-contour'
import { geoPath } from 'd3-geo'
import { answers, campCenter, campName, campSize, gauss, props, rng, supportRate, type Answer } from './data'
import { nodeR, shape } from './shapes'

defineProps<{ selected: string | null }>()
const emit = defineEmits<{ select: [id: string] }>()

const W = 1050, X0 = 90, XW = 870, YC = 300
const px = (x: number) => X0 + x * XW
const r = rng(42)
const pts = answers.map(a => ({ a, x: px(a.x) + gauss(r) * 6, y: YC + Math.max(-2.2, Math.min(2.2, gauss(r))) * 70 }))

const contours = contourDensity<{ a: Answer; x: number; y: number }>()
  .x(d => d.x).y(d => d.y).weight(d => 1 + Math.log10(1 + d.a.votes))
  .size([W, 520]).bandwidth(42).thresholds(12)(pts)
const path = geoPath()
const levels = contours.map((c, i) => ({ d: path(c) ?? '', i, n: contours.length }))

// 山脊：从左峰到右峰向上拱起的曲线
const L = { x: px(campCenter.L), y: YC - 20 }, R = { x: px(campCenter.R), y: YC - 20 }
const ctrl = { x: (L.x + R.x) / 2, y: 120 }
const onRidge = (t: number) => ({
  x: (1 - t) ** 2 * L.x + 2 * (1 - t) * t * ctrl.x + t * t * R.x,
  y: (1 - t) ** 2 * L.y + 2 * (1 - t) * t * ctrl.y + t * t * R.y,
})
const ridgeD = `M${L.x},${L.y}Q${ctrl.x},${ctrl.y} ${R.x},${R.y}`

const consensus = props.filter(p => p.kind === 'consensus')
const cruxes = props.filter(p => p.kind === 'crux').sort((a, b) => a.supportX - b.supportX)
const others = props.filter(p => p.kind === 'other')
// 共识：节点落在山脊上，文字在上方竖排，用引线连到节点
const consPos = consensus.map((p, i) => ({ p, ...onRidge(0.25 + (0.5 * (i + 0.5)) / consensus.length), ly: 28 + i * 24 }))
// 分歧：地图下方逐行，中轴两侧是两方支持率（蝴蝶条）
const Y_CRUX = 575
const cruxPos = cruxes.map((p, i) => ({ p, x: W / 2, y: Y_CRUX + i * 50 }))
const H = Y_CRUX + cruxes.length * 50 + 10

const hi = ref<string | null>(null)
const focus = computed(() => hi.value)
function dotClass(a: Answer, sel: string | null) {
  const id = sel ?? focus.value
  if (!id) return ''
  const s = a.stances[id]
  return s === 's' ? 'sup' : s === 'o' ? 'opp' : 'dim'
}
const pct = (x: number) => Math.round(x * 100)
</script>

<template>
  <svg :viewBox="`0 0 ${W} ${H}`" class="map" role="img" aria-label="命题地形图">
    <defs>
      <filter id="inkblur"><feGaussianBlur stdDeviation="0.6" /></filter>
    </defs>
    <!-- 墨晕：每层叠一点墨 -->
    <g class="wash">
      <path v-for="l in levels" :key="'w' + l.i" :d="l.d" :style="{ animationDelay: l.i * 70 + 'ms' }" />
    </g>
    <!-- 等高线 -->
    <g class="lines" filter="url(#inkblur)">
      <path v-for="l in levels" :key="'l' + l.i" :d="l.d" pathLength="1"
            :style="{ animationDelay: l.i * 90 + 'ms', strokeOpacity: 0.25 + 0.55 * l.i / l.n }" />
    </g>

    <!-- 回答点 -->
    <g class="dots">
      <circle v-for="d in pts" :key="d.a.id" :cx="d.x" :cy="d.y" :r="1.6 + Math.log10(1 + d.a.votes) * 0.9"
              :class="dotClass(d.a, selected)"><title>{{ d.a.author }}：{{ d.a.title }}</title></circle>
    </g>

    <!-- 峰名 -->
    <g class="peak" v-for="c in (['L', 'R'] as const)" :key="c"
       :transform="`translate(${px(campCenter[c])},${YC + 170})`">
      <text class="peak-name">{{ c === 'L' ? '从这边看' : '从那边看' }} · {{ campSize[c] }}</text>
      <text class="peak-motto" y="20">更认同：{{ campName[c] }}</text>
    </g>

    <!-- 山脊与共识 -->
    <path :d="ridgeD" class="ridge" pathLength="1" />
    <text :x="ctrl.x" y="8" class="ridge-label">都看得见的</text>
    <g v-for="c in consPos" :key="c.p.id" class="node cons" :class="{ on: selected === c.p.id }"
       @click="emit('select', c.p.id)" @mouseenter="hi = c.p.id" @mouseleave="hi = null">
      <polyline :points="`${c.x},${c.y} ${c.x},${c.ly + 6} ${ctrl.x + 10},${c.ly + 6}`" class="leader" />
      <path :d="shape(c.p.type, c.x, c.y, nodeR(c.p) * 0.8)" />
      <text :x="ctrl.x + 16" :y="c.ly + 10">{{ c.p.text }}</text>
    </g>

    <!-- 谷地里的分歧 -->
    <text :x="W / 2" :y="Y_CRUX - 34" class="valley-label">横看成岭，侧成峰 · 分歧点（两侧为两方支持率）</text>
    <g v-for="c in cruxPos" :key="c.p.id" class="node crux" :class="{ on: selected === c.p.id }"
       @click="emit('select', c.p.id)" @mouseenter="hi = c.p.id" @mouseleave="hi = null">
      <text :x="c.x" :y="c.y" text-anchor="middle">{{ c.p.text }}</text>
      <line :x1="c.x - 140" :x2="c.x + 140" :y1="c.y + 14" :y2="c.y + 14" class="track" />
      <line :x1="c.x" :x2="c.x - 140 * supportRate(c.p, 'L')" :y1="c.y + 14" :y2="c.y + 14" class="lbar" />
      <line :x1="c.x" :x2="c.x + 140 * supportRate(c.p, 'R')" :y1="c.y + 14" :y2="c.y + 14" class="rbar" />
      <line :x1="c.x" :x2="c.x" :y1="c.y + 8" :y2="c.y + 20" class="axis" />
      <path :d="shape(c.p.type, c.x - 160, c.y + 14, nodeR(c.p) * 0.6)" />
      <text :x="c.x - 176" :y="c.y + 18" class="pct" text-anchor="end">这边 {{ pct(supportRate(c.p, 'L')) }}%</text>
      <text :x="c.x + 150" :y="c.y + 18" class="pct">那边 {{ pct(supportRate(c.p, 'R')) }}%</text>
    </g>
  </svg>

  <div class="legend">
    <span><svg width="14" height="14"><path :d="shape('fact', 7, 7, 5)" /></svg>事实</span>
    <span><svg width="14" height="14"><path :d="shape('value', 7, 7, 5)" /></svg>价值</span>
    <span><svg width="14" height="14"><path :d="shape('definition', 7, 7, 5)" /></svg>定义</span>
    <span><svg width="14" height="14"><path :d="shape('prediction', 7, 7, 5)" /></svg>预测</span>
    <span class="sw sup" />支持 <span class="sw opp" />反对 · 线越密，回答越集中（按赞同数加权）
  </div>
  <div class="others">
    <span>其余命题：</span>
    <button v-for="p in others" :key="p.id" :class="{ on: selected === p.id }" @click="emit('select', p.id)">{{ p.text }}</button>
  </div>
</template>

<style scoped>
.map { width: 100%; height: auto; display: block; overflow: visible; }
.wash path { fill: #3a3326; fill-opacity: .045; stroke: none; animation: fade 1.2s ease-out both; }
.lines path { fill: none; stroke: #1d1b18; stroke-width: .8; stroke-dasharray: 1; animation: draw 1.6s ease-out both; }
@keyframes draw { from { stroke-dashoffset: 1 } to { stroke-dashoffset: 0 } }
@keyframes fade { from { opacity: 0 } }
.dots circle { fill: #1d1b18; fill-opacity: .55; transition: fill .2s, fill-opacity .2s; animation: fade .8s 1.2s both; }
.dots circle.sup { fill: var(--sup); fill-opacity: .95; }
.dots circle.opp { fill: var(--opp); fill-opacity: .95; }
.dots circle.dim { fill-opacity: .1; }
.peak-name { font-size: 16px; font-weight: 600; text-anchor: middle; fill: var(--ink); letter-spacing: .1em; }
.peak-motto { font-size: 12px; text-anchor: middle; fill: var(--ink-2); }
.ridge { fill: none; stroke: var(--ink); stroke-width: 1.4; stroke-dasharray: .012 .008; animation: fade 1s 1.6s both; }
.ridge-label, .valley-label { font-size: 13px; text-anchor: middle; fill: var(--ink-2); letter-spacing: .4em; animation: fade 1s 1.8s both; }
.node { cursor: pointer; animation: fade .8s 2s both; }
.node path { fill: #fbf8f2; stroke: var(--ink); stroke-width: 1.4; }
.node.cons path { fill: var(--ink); }
.node text { font-size: 14px; fill: var(--ink); paint-order: stroke; stroke: var(--paper); stroke-width: 4px; }
.node .pct { font: 11px system-ui; fill: var(--ink-2); stroke-width: 3px; }
.node:hover text, .node.on text { font-weight: 700; }
.node.on path { stroke-width: 2.6; }
.track { stroke: var(--paper-2); stroke-width: 6; } .axis { stroke: var(--ink); }
.leader { fill: none; stroke: var(--ink-3); stroke-width: .8; stroke-dasharray: 2 2; }
.lbar, .rbar { stroke: var(--sup); stroke-width: 6; }
.legend { display: flex; flex-wrap: wrap; gap: 14px; align-items: center; font: 12px system-ui; color: var(--ink-2); margin-top: 6px; }
.legend span { display: inline-flex; align-items: center; gap: 4px; }
.legend path { fill: none; stroke: var(--ink); stroke-width: 1.2; }
.sw { width: 10px; height: 10px; display: inline-block; } .sw.sup { background: var(--sup); } .sw.opp { background: var(--opp); }
.others { margin-top: 14px; font-size: 13px; color: var(--ink-2); display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.others button { all: unset; cursor: pointer; padding: 3px 8px; border: 1px solid var(--paper-2); border-radius: 3px; background: #f8f4ec; }
.others button:hover, .others button.on { border-color: var(--ink-3); color: var(--ink); }
</style>
