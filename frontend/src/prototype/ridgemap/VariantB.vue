<script setup lang="ts">
// PROTOTYPE 变体 B：远近山形（侧看）。
// 每个时间片是一重山：越早越远（越靠上、越淡），最前面一重是全部回答。山形 = 沿阵营光谱的回答密度。
// 命题像旗子插在最前面那重山上：共识插在两峰之间的鞍部，分歧插在支持者所在的山坡。
import { ref } from 'vue'
import { answers, BAND_LABEL, BANDS, campCenter, campName, campSize, props, supportRate, type Answer, type Prop } from './data'
import { nodeR, shape } from './shapes'

defineProps<{ selected: string | null }>()
const emit = defineEmits<{ select: [id: string] }>()

const W = 1050, H = 640, X0 = 60, XW = 930, N = 160
const px = (x: number) => X0 + x * XW
const w = (a: Answer) => 1 + Math.log10(1 + a.votes)
function kde(list: Answer[], bw = 0.07) {
  return Array.from({ length: N + 1 }, (_, i) => {
    const x = i / N
    return list.reduce((t, a) => t + w(a) * Math.exp(-(((x - a.x) / bw) ** 2) / 2), 0)
  })
}
const bandSets = BANDS.map(b => answers.filter(a => a.band === b))
const bandK = bandSets.map(s => kde(s))
const allK = kde(answers, 0.06)
const maxAll = Math.max(...allK)

function ridgePath(k: number[], base: number, amp: number, max: number) {
  const pts = k.map((v, i) => `${px(i / N).toFixed(1)},${(base - (v / max) * amp).toFixed(1)}`)
  return `M${px(0)},${H}L${pts.join('L')}L${px(1)},${H}Z`
}
// 每重山按自身最高点归一化看形状，高度再按回答数开方缩放，避免样本少的时间片被压平
const maxN = Math.max(...bandSets.map(s => s.length))
const layers = bandK.map((k, i) => ({
  i, d: ridgePath(k, 150 + i * 52, 26 + 60 * Math.sqrt(bandSets[i].length / maxN), Math.max(...k) || 1), label: BAND_LABEL[BANDS[i]], n: bandSets[i].length, base: 150 + i * 52,
}))
const FRONT = 560, AMP = 230
const front = ridgePath(allK, FRONT, AMP, maxAll)
const yOnFront = (x: number) => FRONT - (allK[Math.round(Math.max(0, Math.min(1, x)) * N)] / maxAll) * AMP

// 鞍部：两峰之间的最低点
const iL = Math.round(campCenter.L * N), iR = Math.round(campCenter.R * N)
let saddle = iL
for (let i = iL; i <= iR; i++) if (allK[i] < allK[saddle]) saddle = i
const saddleX = saddle / N

type Flag = { p: Prop; x: number; base: number; top: number; anchor: 'start' | 'end' }
const flags: Flag[] = []
props.filter(p => p.kind === 'consensus').forEach((p, i) => {
  const x = saddleX + (i - 1) * 0.035
  flags.push({ p, x, base: yOnFront(x), top: 120 + i * 40, anchor: 'start' })
})
props.filter(p => p.kind === 'crux').sort((a, b) => a.supportX - b.supportX).forEach((p, i) => {
  const x = p.supportX
  const base = yOnFront(x)
  flags.push({ p, x, base, top: base - 60 - (i % 2) * 46, anchor: x < saddleX ? 'end' : 'start' })
})
const others = props.filter(p => p.kind === 'other')
const hi = ref<string | null>(null)
const pct = (x: number) => Math.round(x * 100)
</script>

<template>
  <svg :viewBox="`0 0 ${W} ${H}`" class="map" role="img" aria-label="远近山形图">
    <defs>
      <linearGradient v-for="l in layers" :id="'g' + l.i" :key="l.i" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" :stop-color="'#2a261f'" :stop-opacity="0.10 + l.i * 0.05" />
        <stop offset="0.35" stop-color="#2a261f" stop-opacity="0.02" />
      </linearGradient>
      <linearGradient id="gfront" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#1d1b18" stop-opacity=".82" />
        <stop offset=".55" stop-color="#1d1b18" stop-opacity=".18" />
        <stop offset="1" stop-color="#1d1b18" stop-opacity="0" />
      </linearGradient>
    </defs>

    <g v-for="l in layers" :key="l.i" class="layer" :style="{ animationDelay: l.i * 160 + 'ms' }">
      <path :d="l.d" :fill="`url(#g${l.i})`" />
      <path :d="l.d" class="edge" :style="{ strokeOpacity: 0.18 + l.i * 0.08 }" />
      <text :x="X0 - 6" :y="l.base - 4" class="band">{{ l.label }}<tspan class="n" dx="4">{{ l.n }} 个</tspan></text>
    </g>
    <g class="layer front" style="animation-delay: 1100ms">
      <path :d="front" fill="url(#gfront)" />
      <path :d="front" class="edge" style="stroke-opacity: .9; stroke-width: 1.6" />
    </g>

    <g v-for="c in (['L', 'R'] as const)" :key="c" class="peak" :transform="`translate(${px(campCenter[c])},${FRONT + 34})`">
      <text class="peak-name">{{ c === 'L' ? '从这边看' : '从那边看' }} · {{ campSize[c] }}</text>
      <text class="peak-motto" y="20">更认同：{{ campName[c] }}</text>
    </g>
    <text :x="px(saddleX)" y="96" class="saddle">都看得见的</text>

    <g v-for="f in flags" :key="f.p.id" class="flag" :class="[f.p.kind, { on: selected === f.p.id || hi === f.p.id }]"
       @click="emit('select', f.p.id)" @mouseenter="hi = f.p.id" @mouseleave="hi = null">
      <line :x1="px(f.x)" :x2="px(f.x)" :y1="f.base" :y2="f.top" class="stem" />
      <path :d="shape(f.p.type, px(f.x), f.top, nodeR(f.p) * 0.75)" />
      <text :x="px(f.x) + (f.anchor === 'start' ? 14 : -14)" :y="f.top + 4" :text-anchor="f.anchor">{{ f.p.text }}</text>
      <text v-if="f.p.kind === 'crux'" :x="px(f.x) + (f.anchor === 'start' ? 14 : -14)" :y="f.top + 22"
            :text-anchor="f.anchor" class="pct">这边 {{ pct(supportRate(f.p, 'L')) }}% · 那边 {{ pct(supportRate(f.p, 'R')) }}% 支持</text>
    </g>
  </svg>
  <div class="legend">
    越远的山越早：每一重是一个时间片里的回答分布，最前面一重是全部回答 · 旗子是命题
  </div>
  <div class="others">
    <span>其余命题：</span>
    <button v-for="p in others" :key="p.id" :class="{ on: selected === p.id }" @click="emit('select', p.id)">{{ p.text }}</button>
  </div>
</template>

<style scoped>
.map { width: 100%; height: auto; display: block; overflow: visible; }
.layer { animation: rise 1.1s cubic-bezier(.2,.7,.2,1) both; }
@keyframes rise { from { opacity: 0; transform: translateY(24px) } }
.edge { fill: none; stroke: #1d1b18; stroke-width: 1; }
.band { font: 11px system-ui; fill: var(--ink-2); text-anchor: end; }
.band .n { fill: var(--ink-3); }
.peak-name { font-size: 16px; font-weight: 600; text-anchor: middle; fill: var(--paper); letter-spacing: .1em; }
.peak-motto { font-size: 12px; text-anchor: middle; fill: #e9e1d2; }
.saddle { font-size: 13px; text-anchor: middle; fill: var(--ink-2); letter-spacing: .4em; animation: fade 1s 1.6s both; }
@keyframes fade { from { opacity: 0 } }
.flag { cursor: pointer; animation: fade .7s 1.8s both; }
.stem { stroke: var(--ink); stroke-width: 1; }
.flag path { fill: #fbf8f2; stroke: var(--ink); stroke-width: 1.4; }
.flag.consensus path { fill: var(--ink); }
.flag text { font-size: 14px; fill: var(--ink); paint-order: stroke; stroke: var(--paper); stroke-width: 4px; }
.flag .pct { font: 11px system-ui; fill: var(--ink-2); stroke-width: 3px; }
.flag.on text { font-weight: 700; } .flag.on path { stroke-width: 2.6; } .flag.on .stem { stroke-width: 2; }
.legend { font: 12px system-ui; color: var(--ink-2); margin-top: 4px; }
.others { margin-top: 14px; font-size: 13px; color: var(--ink-2); display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.others button { all: unset; cursor: pointer; padding: 3px 8px; border: 1px solid var(--paper-2); border-radius: 3px; background: #f8f4ec; }
.others button:hover, .others button.on { border-color: var(--ink-3); color: var(--ink); }
</style>
