<script setup lang="ts">
// PROTOTYPE 变体 C：规格 03 §5.2 原版。回答点按阵营聚在两侧，命题节点在中间：
// 共识在上方横跨两侧，分歧在中部用左右对开的条显示两方支持率，其余命题在下方。
import { ref } from 'vue'
import { answers, campName, campSize, gauss, opposeRate, props, rng, supportRate, type Answer } from './data'
import { nodeR, shape } from './shapes'

defineProps<{ selected: string | null }>()
const emit = defineEmits<{ select: [id: string] }>()

const W = 1050, MID = 525, BAR = 150
const consensus = props.filter(p => p.kind === 'consensus')
const cruxes = props.filter(p => p.kind === 'crux').sort((a, b) => b.divisiveness - a.divisiveness)
const others = props.filter(p => p.kind === 'other')
const Y_CONS = 70, Y_CRUX = 70 + consensus.length * 44 + 70
const H = Y_CRUX + cruxes.length * 58 + 40

// 回答点：两侧各一团
const r = rng(9)
const dots = answers.map(a => {
  const cx = a.camp === 'L' ? 110 : W - 110
  return { a, x: cx + gauss(r) * 34, y: H / 2 + gauss(r) * (H / 5) }
})
const hi = ref<string | null>(null)
function dotClass(a: Answer, sel: string | null) {
  const id = sel ?? hi.value
  if (!id) return ''
  const s = a.stances[id]
  return s === 's' ? 'sup' : s === 'o' ? 'opp' : 'dim'
}
const pct = (x: number) => Math.round(x * 100)
</script>

<template>
  <svg :viewBox="`0 0 ${W} ${H}`" class="map" role="img" aria-label="阵营与命题图">
    <g class="dots">
      <circle v-for="d in dots" :key="d.a.id" :cx="d.x" :cy="d.y" :r="1.8 + Math.log10(1 + d.a.votes)"
              :class="dotClass(d.a, selected)"><title>{{ d.a.author }}：{{ d.a.title }}</title></circle>
    </g>
    <text x="110" y="24" class="camp">这一方 · {{ campSize.L }}</text>
    <text x="110" y="42" class="motto">更认同：{{ campName.L }}</text>
    <text :x="W - 110" y="24" class="camp">那一方 · {{ campSize.R }}</text>
    <text :x="W - 110" y="42" class="motto">更认同：{{ campName.R }}</text>

    <text :x="MID" :y="Y_CONS - 28" class="sec">都看得见的</text>
    <g v-for="(p, i) in consensus" :key="p.id" class="row" :class="{ on: selected === p.id }"
       @click="emit('select', p.id)" @mouseenter="hi = p.id" @mouseleave="hi = null">
      <rect :x="MID - BAR - 60" :y="Y_CONS + i * 44 - 16" :width="2 * BAR + 120" height="34" rx="3" class="band" />
      <path :d="shape(p.type, MID - BAR - 40, Y_CONS + i * 44, 6)" />
      <text :x="MID" :y="Y_CONS + i * 44 + 5" text-anchor="middle">{{ p.text }}</text>
    </g>

    <text :x="MID" :y="Y_CRUX - 30" class="sec">分歧点（左右为两方支持率）</text>
    <g v-for="(p, i) in cruxes" :key="p.id" class="row" :class="{ on: selected === p.id }"
       @click="emit('select', p.id)" @mouseenter="hi = p.id" @mouseleave="hi = null">
      <text :x="MID" :y="Y_CRUX + i * 58 - 6" text-anchor="middle">{{ p.text }}</text>
      <rect :x="MID - BAR * supportRate(p, 'L')" :y="Y_CRUX + i * 58 + 2" :width="BAR * supportRate(p, 'L')" height="9" class="s" />
      <rect :x="MID - BAR * supportRate(p, 'L') - BAR * opposeRate(p, 'L')" :y="Y_CRUX + i * 58 + 2" :width="BAR * opposeRate(p, 'L')" height="9" class="o" />
      <rect :x="MID" :y="Y_CRUX + i * 58 + 2" :width="BAR * supportRate(p, 'R')" height="9" class="s" />
      <rect :x="MID + BAR * supportRate(p, 'R')" :y="Y_CRUX + i * 58 + 2" :width="BAR * opposeRate(p, 'R')" height="9" class="o" />
      <line :x1="MID" :x2="MID" :y1="Y_CRUX + i * 58" :y2="Y_CRUX + i * 58 + 13" class="axis" />
      <path :d="shape(p.type, MID - BAR - 24, Y_CRUX + i * 58 + 6, nodeR(p) * 0.6)" />
      <text :x="MID - BAR - 40" :y="Y_CRUX + i * 58 + 10" class="pct" text-anchor="end">{{ pct(supportRate(p, 'L')) }}%</text>
      <text :x="MID + BAR + 12" :y="Y_CRUX + i * 58 + 10" class="pct">{{ pct(supportRate(p, 'R')) }}%</text>
    </g>
  </svg>
  <div class="others">
    <span>其余命题：</span>
    <button v-for="p in others" :key="p.id" :class="{ on: selected === p.id }" @click="emit('select', p.id)">{{ p.text }}</button>
  </div>
</template>

<style scoped>
.map { width: 100%; height: auto; display: block; }
.dots circle { fill: var(--ink); fill-opacity: .5; transition: fill .2s, fill-opacity .2s; }
.dots circle.sup { fill: var(--sup); fill-opacity: .95; } .dots circle.opp { fill: var(--opp); fill-opacity: .95; }
.dots circle.dim { fill-opacity: .1; }
.camp { font-size: 16px; font-weight: 600; text-anchor: middle; } .motto { font-size: 12px; fill: var(--ink-2); text-anchor: middle; }
.sec { font-size: 13px; fill: var(--ink-2); text-anchor: middle; letter-spacing: .3em; }
.row { cursor: pointer; }
.row text { font-size: 14px; fill: var(--ink); } .row .pct { font: 11px system-ui; fill: var(--ink-2); }
.row path { fill: none; stroke: var(--ink); stroke-width: 1.3; }
.band { fill: #ece5d7; } .row.on .band, .row:hover .band { fill: #e2d9c7; }
.row.on text, .row:hover text { font-weight: 700; }
.s { fill: var(--sup); } .o { fill: var(--opp); fill-opacity: .8; } .axis { stroke: var(--ink); }
.others { margin-top: 14px; font-size: 13px; color: var(--ink-2); display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.others button { all: unset; cursor: pointer; padding: 3px 8px; border: 1px solid var(--paper-2); border-radius: 3px; background: #f8f4ec; }
.others button:hover, .others button.on { border-color: var(--ink-3); color: var(--ink); }
</style>
