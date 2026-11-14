<script setup lang="ts">
// 主图「岭与峰」（规格 03 §5.2，画法 A 墨色等高线）。
// 每层等高线是一张独立的图层：平面时叠成墨晕，立体时按层抬起，成了纸雕的山。
// tour=true 时先播一段导览：回答点分成两拨 → 等高线描出 → 山在立体里长高 → 镜头俯视压平 → 依次点出阵营、共识、分歧。
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Proposition, Topic } from '../api'
import { pct } from '../api'
import { campRate, dotR, hasCamps, mapLayout, nodeR, orderedCamps, px, shape, stanceOf } from '../lib/geo'

const props = defineProps<{ topic: Topic; selected: string | null; selectedAnswer: string | null; tour: boolean; solid: boolean }>()
const emit = defineEmits<{ select: [id: string]; answer: [id: string]; tourEnd: [] }>()

const t = computed(() => props.topic)
const split = computed(() => hasCamps(t.value))
const camps = computed(() => orderedCamps(t.value))
const left = computed(() => camps.value[0])
const right = computed(() => camps.value[camps.value.length - 1])
const propById = computed(() => Object.fromEntries(t.value.propositions.map(p => [p.id, p])))
const consensus = computed(() => t.value.consensus.map(id => propById.value[id]).filter(Boolean) as Proposition[])
const cruxes = computed(() => t.value.cruxes.map(c => propById.value[c.proposition]).filter(Boolean) as Proposition[])

const L = computed(() => mapLayout(t.value, consensus.value.length, split.value))
const W = computed(() => L.value.W)
const levelPts = computed(() => L.value.levels.map(l => L.value.pts.filter(p => p.level === l.i)))

// 山脊：从左峰到右峰向上拱起
const ridge = computed(() => {
  if (!split.value) return null
  const a = { x: px(left.value.center), y: L.value.YC - 24 }
  const b = { x: px(right.value.center), y: L.value.YC - 24 }
  const C = { x: (a.x + b.x) / 2, y: L.value.LABEL_H + 30 }
  const at = (u: number) => ({
    x: (1 - u) ** 2 * a.x + 2 * (1 - u) * u * C.x + u * u * b.x,
    y: (1 - u) ** 2 * a.y + 2 * (1 - u) * u * C.y + u * u * b.y,
  })
  return { d: `M${a.x},${a.y}Q${C.x},${C.y} ${b.x},${b.y}`, C, at }
})
const consPos = computed(() => {
  const r = ridge.value
  if (!r) return []
  const n = consensus.value.length
  return consensus.value.map((p, i) => ({ p, ...r.at(0.28 + (0.44 * (i + 0.5)) / n), ly: 40 + i * 26 }))
})

const ROW = 52, BAR = 150
const rows = computed(() => cruxes.value.map((p, i) => ({
  p, y: 40 + i * ROW,
  l: split.value ? campRate(p, left.value.id) : null,
  r: split.value ? campRate(p, right.value.id) : null,
})))
const ROWS_H = computed(() => 40 + rows.value.length * ROW)

// ---------------------------------------------------------------- 导览与立体
const s = ref({
  gathered: false,   // 回答点聚在中线（分成两拨之前）
  drawn: false,      // 等高线描出
  tilt: false,       // 镜头倾斜成立体
  lift: false,       // 各层抬起
  peaks: false, ridge: false, rowsShown: 0,
  focus: null as string | null,
  caption: '',
})
const timers: number[] = []
const playing = ref(false)
const at = (ms: number, f: () => void) => timers.push(window.setTimeout(f, ms))
function clearTimers() { timers.splice(0).forEach(clearTimeout) }

function finalState() {
  clearTimers()
  playing.value = false
  Object.assign(s.value, { gathered: false, drawn: true, tilt: props.solid, lift: props.solid, peaks: true, ridge: true,
    rowsShown: rows.value.length, focus: null, caption: '' })
}

function playTour() {
  clearTimers()
  playing.value = true
  const n = t.value.summary.answer_count
  Object.assign(s.value, { gathered: true, drawn: false, tilt: true, lift: false, peaks: false, ridge: false, rowsShown: 0, focus: null,
    caption: `读了 ${n} 个回答，把它们按立场排开` })
  at(250, () => { s.value.gathered = false })
  at(1300, () => { s.value.drawn = true })
  at(2300, () => { s.value.lift = true; s.value.caption = '回答越集中的地方，山越高' })
  at(4500, () => { s.value.lift = false; s.value.tilt = false })
  at(6000, () => {
    s.value.peaks = true
    s.value.caption = split.value
      ? `${left.value.label} ${left.value.size} 个回答，${right.value.label} ${right.value.size} 个`
      : '这个问题上，回答没有分出清晰的两拨'
  })
  let k = 7400
  if (split.value) {
    at(k, () => {
      s.value.ridge = true
      s.value.caption = consensus.value.length ? `都看得见的：${consensus.value[0].text}` : '暂时没找到双方都认的说法'
      if (consensus.value[0]) s.value.focus = consensus.value[0].id
    })
    k += 1900
  }
  const show = Math.min(3, rows.value.length)
  for (let i = 0; i < show; i++) {
    at(k + i * 1900, () => {
      s.value.rowsShown = i + 1
      s.value.focus = rows.value[i].p.id
      s.value.caption = t.value.cruxes[i]?.question ?? rows.value[i].p.text
    })
  }
  at(k + show * 1900, () => {
    finalState()
    s.value.caption = '点任何一条命题或一个回答点，都能看到原文'
    emit('tourEnd')
    at(2600, () => { s.value.caption = '' })
  })
}

function skip() { finalState(); emit('tourEnd') }
defineExpose({ playTour, skip })

onMounted(() => {
  if (props.tour) playTour()
  else {
    finalState()
    s.value.drawn = false
    requestAnimationFrame(() => requestAnimationFrame(() => { s.value.drawn = true }))
  }
})
onBeforeUnmount(clearTimers)
watch(() => props.solid, v => { if (!playing.value) { s.value.tilt = v; s.value.lift = v } })

// 立体时拖动转动
const rot = ref({ x: 54, z: -12 })
let drag: { x: number; y: number } | null = null
function down(e: PointerEvent) { if (props.solid) { drag = { x: e.clientX, y: e.clientY }; (e.currentTarget as Element).setPointerCapture(e.pointerId) } }
function move(e: PointerEvent) {
  if (!drag) return
  rot.value.z += (e.clientX - drag.x) * 0.25
  rot.value.x = Math.max(20, Math.min(70, rot.value.x - (e.clientY - drag.y) * 0.2))
  drag = { x: e.clientX, y: e.clientY }
}
function up() { drag = null }
const terrainStyle = computed(() => (s.value.tilt
  ? { transform: `translateY(-4%) rotateX(${rot.value.x}deg) rotateZ(${rot.value.z}deg) scale(.86)` }
  : { transform: 'none' }))
const DZ = 17

const hover = ref<string | null>(null)
const focus = computed(() => props.selected ?? hover.value ?? s.value.focus)
const flat = computed(() => !s.value.tilt)
const gatherStyle = (x: number, y: number) => (s.value.gathered
  ? { transform: `translate(${(W.value / 2 - x) * 0.82}px, ${(L.value.YC - y) * 0.7}px)` } : undefined)
const peakLabel = (i: number) => (camps.value.length === 2 ? (i === 0 ? '从这边看' : '从那边看') : '一方')
const sigText = (ids: string[]) => (ids[0] && propById.value[ids[0]]?.text) || ''
const short = (x: string, n = 16) => (x.length > n ? x.slice(0, n) + '…' : x)
const lowConf = (p: Proposition) => p.stated_by < 8
</script>

<template>
  <div class="rm">
    <div class="scene" :class="{ solid: s.tilt, grab: solid }" :style="{ aspectRatio: `${W} / ${L.H}` }"
         @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up">
      <div class="terrain" :style="terrainStyle">
        <svg v-for="l in L.levels" :key="l.i" class="lvl" :viewBox="`0 0 ${W} ${L.H}`"
             :style="{ transform: s.lift ? `translateZ(${l.i * DZ}px)` : 'translateZ(0)', transitionDelay: s.lift ? l.i * 40 + 'ms' : '0ms' }">
          <path :d="l.d" class="wall" transform="translate(0,5)"
                :style="{ fill: `color-mix(in srgb, var(--wash) ${22 + l.i * 5}%, var(--paper))` }" />
          <path :d="l.d" class="fill" :class="{ on: s.drawn }"
                :style="{ fill: `color-mix(in srgb, var(--wash) ${5 + l.i * 4.6}%, var(--paper))`, transitionDelay: l.i * 70 + 'ms' }" />
          <path :d="l.d" class="line" :class="{ on: s.drawn }" pathLength="1"
                :style="{ strokeOpacity: 0.22 + 0.58 * l.i / l.n, transitionDelay: l.i * 80 + 'ms' }" />
          <g class="dots">
            <circle v-for="d in levelPts[l.i]" :key="d.a.id" :cx="d.x" :cy="d.y" :r="dotR(d.a)"
                    :class="[stanceOf(d.a, focus), { picked: selectedAnswer === d.a.id }]" :style="gatherStyle(d.x, d.y)"
                    @click.stop="emit('answer', d.a.id)">
              <title>{{ d.a.author || '匿名用户' }} · 赞同 {{ d.a.votes }}：{{ short(d.a.excerpt, 40) }}</title>
            </circle>
          </g>
        </svg>
      </div>

      <svg class="overlay" :class="{ hidden: !flat }" :viewBox="`0 0 ${W} ${L.H}`"
           :aria-label="`命题地形图：${camps.length} 个阵营，${consensus.length} 条共识，${cruxes.length} 个分歧点。`" role="img">
        <g class="fadeable" :class="{ show: s.peaks }">
          <template v-if="split">
            <g v-for="(c, i) in camps" :key="c.id" class="peak" :transform="`translate(${px(c.center)},${L.YC + 168})`">
              <text class="peak-name">{{ peakLabel(i) }} · {{ c.size }}</text>
              <text class="peak-camp" y="22">{{ c.label }}</text>
              <text v-if="sigText(c.signature)" class="peak-motto" y="40">更认同：{{ short(sigText(c.signature), 18) }}</text>
            </g>
          </template>
          <g v-else class="peak" :transform="`translate(${px(0.5)},${L.YC + 168})`">
            <text class="peak-name">{{ t.answers.length }} 个回答</text>
            <text class="peak-motto" y="22">没有分出清晰的两拨</text>
          </g>
        </g>
        <template v-if="ridge">
          <path :d="ridge.d" class="ridge" :class="{ on: s.ridge }" pathLength="1" />
          <text :x="ridge.C.x" y="18" class="ridge-label fadeable" :class="{ show: s.ridge }">
            {{ consensus.length ? '都看得见的' : '暂时没有双方都认的说法' }}</text>
          <g v-for="(c, i) in consPos" :key="c.p.id" class="node cons fadeable" :class="{ on: focus === c.p.id, show: s.ridge }"
             :style="{ transitionDelay: s.ridge ? 600 + i * 120 + 'ms' : '0ms' }"
             tabindex="0" role="button" :aria-label="`共识：${c.p.text}`"
             @click="emit('select', c.p.id)" @keydown.enter="emit('select', c.p.id)"
             @mouseenter="hover = c.p.id" @mouseleave="hover = null">
            <polyline :points="`${c.x},${c.y} ${c.x},${c.ly + 6} ${ridge.C.x + 10},${c.ly + 6}`" class="leader" />
            <path :d="shape(c.p.type, c.x, c.y, nodeR(c.p) * 0.8)" class="fillnode" />
            <text :x="ridge.C.x + 16" :y="c.ly + 11">{{ c.p.text }}</text>
          </g>
        </template>
      </svg>

      <button v-if="playing" class="skip sans" @click="skip">跳过导览</button>
    </div>
    <div class="capline" aria-live="polite">
      <Transition name="cap">
        <p v-if="s.caption" :key="s.caption" class="caption">{{ s.caption }}</p>
      </Transition>
    </div>

    <svg v-if="rows.length" class="rows" :viewBox="`0 0 ${W} ${ROWS_H}`" role="list" aria-label="分歧点">
      <text :x="W / 2" y="14" class="valley-label fadeable" :class="{ show: s.rowsShown > 0 }">横看成岭，侧成峰</text>
      <g v-for="(c, i) in rows" :key="c.p.id" class="node crux fadeable" :class="{ on: focus === c.p.id, low: lowConf(c.p), show: i < s.rowsShown }"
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
    </svg>
  </div>
</template>

<style scoped>
.rm { position: relative; }
.scene { position: relative; width: 100%; perspective: 1500px; perspective-origin: 50% 20%; user-select: none; }
.scene.grab { cursor: grab; }
.scene.grab:active { cursor: grabbing; }
.terrain { position: absolute; inset: 0; transform-style: preserve-3d; transform-origin: 50% 55%;
  transition: transform 1.6s cubic-bezier(.65, 0, .35, 1); }
.lvl { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; pointer-events: none;
  transition: transform 1.5s cubic-bezier(.65, 0, .35, 1); }
.fill { opacity: 0; transition: opacity 1s ease-out; }
.fill.on { opacity: 1; }
.wall { opacity: 0; transition: opacity 1s; }
.solid .wall { opacity: 1; }
.solid .line { stroke-width: 1.1; }
.line { fill: none; stroke: var(--ink); stroke-width: .8; stroke-dasharray: 1; stroke-dashoffset: 1;
  transition: stroke-dashoffset 1.5s cubic-bezier(.65, 0, .35, 1); }
.line.on { stroke-dashoffset: 0; }
.dots circle { pointer-events: auto; fill: var(--ink); fill-opacity: .5; cursor: pointer;
  transition: transform 1.4s cubic-bezier(.65, 0, .35, 1), fill .25s, fill-opacity .25s; }
.dots circle:hover { fill-opacity: .9; }
.dots circle.sup { fill: var(--sup); fill-opacity: .95; }
.dots circle.opp { fill: var(--opp); fill-opacity: .95; }
.dots circle.dim { fill-opacity: .08; }
.dots circle.picked { stroke: var(--ink); stroke-width: 2; fill-opacity: 1; }

.overlay { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; pointer-events: none; transition: opacity .6s; }
.overlay.hidden { opacity: 0; }
.fadeable { opacity: 0; transition: opacity .8s ease-out; }
.fadeable.show { opacity: 1; }
.peak-name { font-size: 16px; font-weight: 700; text-anchor: middle; fill: var(--ink); letter-spacing: .12em; }
.peak-camp { font: 20px var(--brush); text-anchor: middle; fill: var(--ink); }
.peak-motto { font-size: 12px; text-anchor: middle; fill: var(--ink-2); }
.peak text { paint-order: stroke; stroke: var(--paper); stroke-width: 4px; }
.ridge { fill: none; stroke: var(--ink); stroke-width: 1.4; stroke-dasharray: 1; stroke-dashoffset: 1;
  transition: stroke-dashoffset 1.2s cubic-bezier(.65, 0, .35, 1); }
.ridge.on { stroke-dashoffset: 0; stroke-dasharray: .012 .008; }
.ridge-label, .valley-label { font-size: 14px; text-anchor: middle; fill: var(--ink-2); letter-spacing: .4em; }
.node { cursor: pointer; outline: none; pointer-events: auto; }
.node path { fill: var(--card); stroke: var(--ink); stroke-width: 1.4; transition: stroke-width .15s; }
.node.cons .fillnode { fill: var(--ink); }
.node text { font-size: 15px; fill: var(--ink); paint-order: stroke; stroke: var(--paper); stroke-width: 4px; }
.node .pct { font: 12px var(--sans); fill: var(--ink-2); stroke-width: 3px; }
.node:hover text, .node.on text, .node:focus-visible text { font-weight: 700; }
.node.on path, .node:focus-visible path { stroke-width: 2.6; }
.leader { fill: none !important; stroke: var(--ink-3) !important; stroke-width: .8 !important; stroke-dasharray: 2 2; }

.caption {
  position: absolute; left: 0; right: 0; top: 0; margin: 0 auto; max-width: 86%; text-align: center;
  font: 22px/1.5 var(--serif); letter-spacing: .06em; color: var(--ink); pointer-events: none;
}
.capline { position: relative; height: 40px; margin-top: 6px; }
.cap-enter-active { transition: opacity .6s ease-out, transform .6s cubic-bezier(.16, 1, .3, 1); }
.cap-leave-active { transition: opacity .3s; }
.cap-enter-from { opacity: 0; transform: translateY(10px); }
.cap-leave-to { opacity: 0; }
.skip { all: unset; position: absolute; right: 4px; top: 4px; cursor: pointer;
  font-size: 12px; color: var(--ink-3); padding: 4px 10px; border: 1px solid var(--paper-2); border-radius: 3px; background: var(--card); }
.skip:hover { color: var(--ink); }

.rows { width: 100%; height: auto; display: block; overflow: visible; margin-top: 8px; }
.rows .fadeable { transition: opacity .7s ease-out, transform .7s cubic-bezier(.16, 1, .3, 1); transform: translateY(8px); }
.rows .fadeable.show { transform: none; }
.node.low .bar { stroke-dasharray: 4 3; }
.hit { fill: transparent; }
.node.crux:hover .hit, .node.crux.on .hit { fill: var(--paper-2); fill-opacity: .45; }
.track { stroke: var(--paper-2); stroke-width: 7; }
.axis { stroke: var(--ink); }
.bar { stroke: var(--sup); stroke-width: 7; }
.mark { fill: none !important; }
@media (max-width: 900px) { .caption { font-size: 17px; } }
</style>
