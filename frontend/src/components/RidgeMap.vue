<script setup lang="ts">
// 主图「岭与峰」（规格 03 §5.2，画法 A 墨色等高线）。
// 每层等高线是一张独立的图层：平面时叠成墨晕，立体时按层抬起，成了纸雕的山。
// tour=true 时先播导览：按"拍"推进，每一拍决定地图的完整状态，下方信息板讲这一拍的内容
// （阵营、每条共识、每个分歧双方的论证），可暂停、前后翻、跳过；播完落到完整的山峰图。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Answer, Crux, Proposition, Topic } from '../api'
import { pct, year } from '../api'
import type { CampView } from '../lib/geo'
import { campRate, dotR, hasCamps, mapLayout, nodeR, orderedCamps, px, shape, stanceOf } from '../lib/geo'

const props = defineProps<{ topic: Topic; selected: string | null; selectedAnswer: string | null; tour: boolean; solid: boolean }>()
const emit = defineEmits<{ select: [id: string]; answer: [id: string]; tourEnd: [] }>()

const t = computed(() => props.topic)
const split = computed(() => hasCamps(t.value))
const camps = computed(() => orderedCamps(t.value))
const left = computed(() => camps.value[0])
const right = computed(() => camps.value[camps.value.length - 1])
const campById = computed(() => Object.fromEntries(camps.value.map(c => [c.id, c])))
const propById = computed(() => Object.fromEntries(t.value.propositions.map(p => [p.id, p])))
const consensus = computed(() => t.value.consensus.map(id => propById.value[id]).filter(Boolean) as Proposition[])
const cruxes = computed(() => t.value.cruxes.map(c => propById.value[c.proposition]).filter(Boolean) as Proposition[])

const L = computed(() => mapLayout(t.value, consensus.value.length, split.value))
const W = computed(() => L.value.W)
const levelPts = computed(() => L.value.levels.map(l => L.value.pts.filter(p => p.level === l.i)))
const freeCount = computed(() => L.value.pts.filter(p => p.free).length)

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

// ---------------------------------------------------------------- 导览：一拍一个完整状态
interface View {
  drawn: boolean; tilt: boolean; lift: boolean; peaks: boolean; ridge: boolean; rows: boolean
  cons: number            // 显示前几条共识（-1 = 全部）
  focus: string | null
}
type Panel =
  | { kind: 'intro'; n: number; free: number }
  | { kind: 'rise' }
  | { kind: 'camps' }
  | { kind: 'nocamp' }
  | { kind: 'cons'; p: Proposition; i: number; n: number }
  | { kind: 'nocons' }
  | { kind: 'crux'; c: Crux; p: Proposition; i: number; n: number }
  | { kind: 'end' }
interface Beat { ms: number; view: View; panel: Panel }

const FINAL: View = { drawn: true, tilt: false, lift: false, peaks: true, ridge: true, rows: true, cons: -1, focus: null }
const beats = computed<Beat[]>(() => {
  const v = (o: Partial<View>): View => ({ ...FINAL, rows: false, ...o })
  const out: Beat[] = [
    { ms: 2600, view: v({ drawn: false, tilt: true, peaks: false, ridge: false, cons: 0 }),
      panel: { kind: 'intro', n: t.value.summary.answer_count, free: freeCount.value } },
    { ms: 1500, view: v({ tilt: true, peaks: false, ridge: false, cons: 0 }), panel: { kind: 'rise' } },
    { ms: 2300, view: v({ tilt: true, lift: true, peaks: false, ridge: false, cons: 0 }), panel: { kind: 'rise' } },
  ]
  if (!split.value) {
    out.push({ ms: 3600, view: v({ ridge: false, cons: 0 }), panel: { kind: 'nocamp' } })
  } else {
    out.push({ ms: 4600, view: v({ ridge: false, cons: 0 }), panel: { kind: 'camps' } })
    const cons = consensus.value.slice(0, 3)
    if (!cons.length) out.push({ ms: 2800, view: v({ cons: 0 }), panel: { kind: 'nocons' } })
    cons.forEach((p, i) => out.push({ ms: 3800, view: v({ cons: i + 1, focus: p.id }),
      panel: { kind: 'cons', p, i, n: consensus.value.length } }))
    t.value.cruxes.slice(0, 4).forEach((c, i) => {
      const p = propById.value[c.proposition]
      if (p) out.push({ ms: 6200, view: v({ focus: p.id }), panel: { kind: 'crux', c, p, i, n: t.value.cruxes.length } })
    })
  }
  out.push({ ms: 3200, view: { ...FINAL }, panel: { kind: 'end' } })
  return out
})

const idx = ref(-1)                 // 正在播的拍；-1 = 不在导览
const paused = ref(false)
const gathering = ref(false)        // 开场时回答点聚在中线，下一帧分开
const ready = ref(false)            // 不播导览时，挂载后下一帧再描等高线，让描线动画能播出来
let timer: number | null = null
const playing = computed(() => idx.value >= 0)
const beat = computed(() => (playing.value ? beats.value[idx.value] : null))
const view = computed<View>(() => beat.value?.view ?? { ...FINAL, drawn: ready.value })
const panel = computed(() => beat.value?.panel ?? null)

function clear() { if (timer) { clearTimeout(timer); timer = null } }
function schedule() {
  clear()
  if (paused.value || !beat.value) return
  timer = window.setTimeout(next, beat.value.ms)
}
function go(i: number) { idx.value = Math.max(0, Math.min(beats.value.length - 1, i)); schedule() }
function next() { if (idx.value >= beats.value.length - 1) finish(); else go(idx.value + 1) }
function prev() { go(idx.value - 1) }
function togglePause() { paused.value = !paused.value; schedule() }
function finish() { clear(); idx.value = -1; paused.value = false; ready.value = true; emit('tourEnd') }

const root = ref<HTMLElement | null>(null)
async function playTour() {
  paused.value = false
  gathering.value = true
  go(0)
  await nextTick()
  // 镜头对准地图：滚到地图顶端；地图按视口高度缩小，连同下方信息板一屏放得下
  const el = root.value
  if (el) window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - 64, behavior: 'smooth' })
  requestAnimationFrame(() => requestAnimationFrame(() => { gathering.value = false }))
}
defineExpose({ playTour, skip: finish })

const vh = ref(window.innerHeight)
const onResize = () => { vh.value = window.innerHeight }
onMounted(() => {
  window.addEventListener('resize', onResize)
  if (props.tour) playTour()
  else requestAnimationFrame(() => requestAnimationFrame(() => { ready.value = true }))
})
onBeforeUnmount(() => { clear(); window.removeEventListener('resize', onResize) })
const PANEL_H = 196
const fitStyle = computed(() => (playing.value
  ? { maxWidth: `${Math.max(560, ((vh.value - 64 - PANEL_H - 24) * W.value) / L.value.H)}px` } : {}))

// 立体：导览里由拍决定；平时由"立体看看"决定，可拖动转动
const tilt = computed(() => (playing.value ? view.value.tilt : props.solid))
const lift = computed(() => (playing.value ? view.value.lift : props.solid))
const rot = ref({ x: 54, z: -12 })
watch(() => props.solid, v => { if (v) rot.value = { x: 54, z: -12 } })
let drag: { x: number; y: number } | null = null
function down(e: PointerEvent) {
  if (!props.solid || playing.value) return
  drag = { x: e.clientX, y: e.clientY }
  ;(e.currentTarget as Element).setPointerCapture(e.pointerId)
}
function move(e: PointerEvent) {
  if (!drag) return
  rot.value.z += (e.clientX - drag.x) * 0.25
  rot.value.x = Math.max(20, Math.min(70, rot.value.x - (e.clientY - drag.y) * 0.2))
  drag = { x: e.clientX, y: e.clientY }
}
function up() { drag = null }
const terrainStyle = computed(() => (tilt.value
  ? { transform: `translateY(-4%) rotateX(${rot.value.x}deg) rotateZ(${rot.value.z}deg) scale(.86)` }
  : { transform: 'none' }))
const DZ = 17

const hover = ref<string | null>(null)
const focus = computed(() => props.selected ?? hover.value ?? view.value.focus)
const gatherStyle = (x: number, y: number) => (gathering.value
  ? { transform: `translate(${(W.value / 2 - x) * 0.82}px, ${(L.value.YC - y) * 0.7}px)`, transition: 'none' } : undefined)
const peakLabel = (i: number) => (camps.value.length === 2 ? (i === 0 ? '从这边看' : '从那边看') : '一方')
const sigText = (ids: string[]) => (ids[0] && propById.value[ids[0]]?.text) || ''
const short = (x: string, n = 16) => (x.length > n ? x.slice(0, n) + '…' : x)
const lowConf = (p: Proposition) => p.stated_by < 8
const consShown = (i: number) => view.value.ridge && (view.value.cons < 0 || i < view.value.cons)
const sideOf = (c: Crux, camp: CampView | undefined) => c.sides.find(s => s.camp === camp?.id)
const KIND_NOTE: Record<string, string> = {
  fact: '这是事实之争，可以查证。', value: '这是取舍不同，不是谁对谁错。',
  prediction: '这是对未来的判断，要等时间检验。', definition: '这是对概念的理解不同。',
}

// ---------------------------------------------------------------- 悬停概要卡
const card = ref<{ a: Answer; x: number; y: number; flip: boolean } | null>(null)
function hoverDot(e: MouseEvent, a: Answer) {
  const r = root.value?.getBoundingClientRect()
  if (!r) return
  const x = e.clientX - r.left, y = e.clientY - r.top
  card.value = { a, x, y, flip: x > r.width - 330 }
}
const cardStances = computed(() => {
  if (!card.value) return { sup: 0, opp: 0, top: [] as { p: Proposition; s: number }[] }
  const ent = Object.entries(card.value.a.stances)
  return {
    sup: ent.filter(([, s]) => s === 1).length,
    opp: ent.filter(([, s]) => s === -1).length,
    top: ent.map(([pid, s]) => ({ p: propById.value[pid], s })).filter(x => x.p).slice(0, 2),
  }
})
</script>

<template>
  <div ref="root" class="rm" :class="{ touring: playing }" :style="fitStyle">
    <div class="scene" :class="{ solid: tilt, grab: solid && !playing }" :style="{ aspectRatio: `${W} / ${L.H}` }"
         @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up">
      <div class="terrain" :style="terrainStyle">
        <svg v-for="l in L.levels" :key="l.i" class="lvl" :viewBox="`0 0 ${W} ${L.H}`"
             :style="{ transform: lift ? `translateZ(${l.i * DZ}px)` : 'translateZ(0)', transitionDelay: lift ? l.i * 40 + 'ms' : '0ms' }">
          <path :d="l.d" class="wall" transform="translate(0,5)"
                :style="{ fill: `color-mix(in srgb, var(--wash) ${22 + l.i * 5}%, var(--paper))` }" />
          <path :d="l.d" class="fill" :class="{ on: view.drawn }"
                :style="{ fill: `color-mix(in srgb, var(--wash) ${5 + l.i * 4.6}%, var(--paper))`, transitionDelay: l.i * 70 + 'ms' }" />
          <path :d="l.d" class="line" :class="{ on: view.drawn }" pathLength="1"
                :style="{ strokeOpacity: 0.22 + 0.58 * l.i / l.n, transitionDelay: l.i * 80 + 'ms' }" />
          <g class="dots">
            <circle v-for="d in levelPts[l.i]" :key="d.a.id" :cx="d.x" :cy="d.y" :r="dotR(d.a)"
                    :class="[stanceOf(d.a, focus), { picked: selectedAnswer === d.a.id, free: d.free }]" :style="gatherStyle(d.x, d.y)"
                    @mouseenter="hoverDot($event, d.a)" @mousemove="hoverDot($event, d.a)" @mouseleave="card = null"
                    @click.stop="emit('answer', d.a.id)" />
          </g>
        </svg>
      </div>

      <svg class="overlay" :class="{ hidden: tilt }" :viewBox="`0 0 ${W} ${L.H}`"
           :aria-label="`命题地形图：${camps.length} 个阵营，${consensus.length} 条共识，${cruxes.length} 个分歧点。`" role="img">
        <g class="fadeable" :class="{ show: view.peaks }">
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
          <path :d="ridge.d" class="ridge" :class="{ on: view.ridge }" pathLength="1" />
          <text :x="ridge.C.x" y="18" class="ridge-label fadeable" :class="{ show: view.ridge }">
            {{ consensus.length ? '都看得见的' : '暂时没有双方都认的说法' }}</text>
          <g v-for="(c, i) in consPos" :key="c.p.id" class="node cons fadeable" :class="{ on: focus === c.p.id, show: consShown(i) }"
             tabindex="0" role="button" :aria-label="`共识：${c.p.text}`"
             @click="emit('select', c.p.id)" @keydown.enter="emit('select', c.p.id)"
             @mouseenter="hover = c.p.id" @mouseleave="hover = null">
            <polyline :points="`${c.x},${c.y} ${c.x},${c.ly + 6} ${ridge.C.x + 10},${c.ly + 6}`" class="leader" />
            <path :d="shape(c.p.type, c.x, c.y, nodeR(c.p) * 0.8)" class="fillnode" />
            <text :x="ridge.C.x + 16" :y="c.ly + 11">{{ c.p.text }}</text>
          </g>
        </template>
      </svg>
    </div>

    <!-- 悬停概要卡 -->
    <div v-if="card" class="hcard sans" :class="{ flip: card.flip }" :style="{ left: card.x + 'px', top: card.y + 'px' }">
      <div class="h1"><b>{{ card.a.author || '匿名用户' }}</b><span v-if="card.a.badge" class="badge">{{ card.a.badge }}</span></div>
      <div class="h2">{{ year(card.a.created_at) }} · 赞同 {{ card.a.votes }}
        <template v-if="card.a.camp && campById[card.a.camp]"> · 属于「{{ campById[card.a.camp].label }}」</template>
        <template v-else-if="split"> · 表态太少，没归入任何一方</template>
      </div>
      <p class="ex">{{ card.a.excerpt }}</p>
      <ul v-if="cardStances.top.length" class="st">
        <li v-for="x in cardStances.top" :key="x.p.id" :class="x.s === 1 ? 'sup' : 'opp'">
          <i>{{ x.s === 1 ? '支持' : '反对' }}</i>{{ short(x.p.text, 20) }}</li>
      </ul>
      <div class="foot">支持 {{ cardStances.sup }} 条、反对 {{ cardStances.opp }} 条说法 · 点击看全部</div>
    </div>

    <!-- 导览信息板 -->
    <div v-if="playing" class="board" :style="{ minHeight: PANEL_H + 'px' }">
      <Transition name="beat" mode="out-in">
        <div :key="idx" class="beat">
          <template v-if="panel?.kind === 'intro'">
            <p class="big">读了 <b>{{ panel.n }}</b> 个知乎回答，按立场把它们排开</p>
            <p v-if="panel.free" class="sub">其中 {{ panel.free }} 个回答表态太少，没归入任何一方，画成空心点</p>
          </template>
          <template v-else-if="panel?.kind === 'rise'">
            <p class="big">回答越集中的地方，山越高</p>
            <p class="sub">每一圈等高线是一层，按赞同数加权</p>
          </template>
          <template v-else-if="panel?.kind === 'nocamp'">
            <p class="big">这个问题上，回答没有分出清晰的两拨</p>
            <p class="sub">往下看每种说法各有多少人支持、多少人反对</p>
          </template>
          <template v-else-if="panel?.kind === 'camps'">
            <p class="kicker">两拨人</p>
            <div class="two">
              <div v-for="c in [left, right]" :key="c.id" class="col">
                <p class="camp">{{ c.label }}<small>{{ c.size }} 个回答</small></p>
                <p v-for="pid in c.signature.slice(0, 2)" :key="pid" class="sig">更认同：{{ propById[pid]?.text }}</p>
              </div>
            </div>
          </template>
          <template v-else-if="panel?.kind === 'nocons'">
            <p class="kicker">都看得见的</p>
            <p class="big">这个问题上，暂时没找到双方都认的说法</p>
          </template>
          <template v-else-if="panel?.kind === 'cons'">
            <p class="kicker">都看得见的 · {{ panel.i + 1 }} / {{ panel.n }}</p>
            <p class="big">{{ panel.p.text }}</p>
            <div class="rates">
              <span v-for="c in camps" :key="c.id">{{ c.label }}<i class="bar"><i :style="{ width: pct(campRate(panel.p, c.id) ?? 0) }" /></i>{{ pct(campRate(panel.p, c.id)) }} 支持</span>
            </div>
          </template>
          <template v-else-if="panel?.kind === 'crux'">
            <p class="kicker">横看成岭，侧成峰 · 分歧 {{ panel.i + 1 }} / {{ panel.n }}</p>
            <p class="big q">{{ panel.c.question }}</p>
            <div class="two">
              <div v-for="c in [left, right]" :key="c.id" class="col side" :class="sideOf(panel.c, c)?.stance">
                <p class="camp">{{ c.label }}
                  <em>{{ sideOf(panel.c, c)?.stance === 'support' ? '认同' : '不认同' }}</em>
                  <small>{{ pct(campRate(panel.p, c.id)) }} 支持</small></p>
                <p class="arg">{{ sideOf(panel.c, c)?.argument || '论证整理中…' }}</p>
              </div>
            </div>
            <p class="note">{{ KIND_NOTE[panel.c.kind] }}地图上绿色的回答认同，红色的不认同。</p>
          </template>
          <template v-else-if="panel?.kind === 'end'">
            <p class="big">这就是这场争论的全貌</p>
            <p class="sub">点任何一条说法或一个回答点都能看到原文；往下看每个分歧的代表回答、这些年的变化</p>
          </template>
        </div>
      </Transition>
      <div class="ctrl sans">
        <div class="prog">
          <span v-for="(b, i) in beats" :key="i" class="seg" :class="{ done: i < idx, now: i === idx }">
            <i v-if="i === idx" :key="idx" :style="{ animationDuration: b.ms + 'ms', animationPlayState: paused ? 'paused' : 'running' }" />
          </span>
        </div>
        <button aria-label="上一段" @click="prev">‹</button>
        <button :aria-label="paused ? '继续' : '暂停'" @click="togglePause">{{ paused ? '▶' : '❚❚' }}</button>
        <button aria-label="下一段" @click="next">›</button>
        <button class="skipb" @click="finish">跳过导览</button>
      </div>
    </div>

    <svg v-if="rows.length" class="rows" :class="{ hide: !view.rows }" :viewBox="`0 0 ${W} ${ROWS_H}`" role="list" aria-label="分歧点">
      <text :x="W / 2" y="14" class="valley-label">横看成岭，侧成峰</text>
      <g v-for="c in rows" :key="c.p.id" class="node crux" :class="{ on: focus === c.p.id, low: lowConf(c.p) }"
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
.rm { position: relative; margin: 0 auto; max-width: 1200px; transition: max-width 1.2s cubic-bezier(.65, 0, .35, 1); }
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
.dots circle:hover { fill-opacity: .9; stroke: var(--ink); stroke-width: 1.5; }
.dots circle.free { fill: var(--paper); fill-opacity: 1; stroke: var(--ink-3); stroke-width: 1; }
.dots circle.sup { fill: var(--sup); fill-opacity: .95; stroke: none; }
.dots circle.opp { fill: var(--opp); fill-opacity: .95; stroke: none; }
.dots circle.dim { fill-opacity: .08; stroke-opacity: .2; }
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

/* 悬停概要卡 */
.hcard { position: absolute; z-index: 20; width: 310px; transform: translate(14px, 14px); pointer-events: none;
  background: var(--card); border: 1px solid var(--paper-2); border-radius: 4px; box-shadow: 0 12px 34px -12px #2a1e0a55;
  padding: 10px 12px; font-size: 12px; color: var(--ink-2); }
.hcard.flip { transform: translate(calc(-100% - 14px), 14px); }
.hcard .h1 { display: flex; gap: 6px; align-items: baseline; color: var(--ink); font-size: 13px; }
.hcard .badge { font-size: 11px; color: var(--ink-3); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hcard .h2 { color: var(--ink-3); margin-top: 1px; }
.hcard .ex { font: 13px/1.7 var(--serif); color: var(--ink); margin: 6px 0; display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
.hcard .st { list-style: none; padding: 0; margin: 0 0 6px; }
.hcard .st li { margin: 2px 0; }
.hcard .st i { font-style: normal; font-size: 10px; color: #fff; padding: 0 4px; border-radius: 2px; margin-right: 6px; }
.hcard .st .sup i { background: var(--sup); } .hcard .st .opp i { background: var(--opp); }
.hcard .foot { color: var(--ink-3); font-size: 11px; border-top: 1px dashed var(--paper-2); padding-top: 5px; }

/* 导览信息板 */
.board { position: relative; margin-top: 4px; border-top: 1px solid var(--paper-2); padding: 14px 0 0; }
.beat { text-align: center; padding-bottom: 38px; }
.beat-enter-active { transition: opacity .55s ease-out, transform .55s cubic-bezier(.16, 1, .3, 1); }
.beat-leave-active { transition: opacity .25s; }
.beat-enter-from { opacity: 0; transform: translateY(12px); }
.beat-leave-to { opacity: 0; }
.kicker { margin: 0 0 4px; font: 12px var(--sans); letter-spacing: .3em; color: var(--ink-3); }
.big { margin: 0; font-size: 22px; line-height: 1.5; letter-spacing: .03em; color: var(--ink); }
.big b { font-size: 28px; }
.big.q { font-size: 21px; }
.sub { margin: 6px 0 0; font: 13px var(--sans); color: var(--ink-2); }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 28px; margin-top: 10px; text-align: left; }
.col { padding: 4px 0 0 12px; border-left: 2px solid var(--paper-2); }
.col.support { border-left-color: var(--sup); }
.col.oppose { border-left-color: var(--opp); }
.camp { margin: 0; font: 20px var(--brush); color: var(--ink); display: flex; gap: 8px; align-items: baseline; }
.camp small { font: 12px var(--sans); color: var(--ink-3); }
.camp em { font: normal 11px var(--sans); color: #fff; padding: 0 6px; border-radius: 2px; }
.support .camp em { background: var(--sup); } .oppose .camp em { background: var(--opp); }
.sig { margin: 3px 0 0; font-size: 14px; color: var(--ink-2); }
.arg { margin: 4px 0 0; font-size: 15px; line-height: 1.7; color: var(--ink); }
.note { margin: 8px 0 0; font: 12px var(--sans); color: var(--ink-3); }
.rates { display: flex; justify-content: center; flex-wrap: wrap; gap: 6px 28px; margin-top: 10px; font: 13px var(--sans); color: var(--ink-2); }
.rates .bar { display: inline-block; width: 90px; height: 6px; margin: 0 6px; background: var(--paper-2); vertical-align: middle; }
.rates .bar i { display: block; height: 100%; background: var(--sup); }
.ctrl { position: absolute; left: 0; right: 0; bottom: 0; display: flex; align-items: center; gap: 6px; }
.prog { flex: 1; display: flex; gap: 4px; }
.seg { flex: 1; height: 2px; background: var(--paper-2); overflow: hidden; }
.seg.done { background: var(--ink-2); }
.seg i { display: block; height: 100%; background: var(--ink); animation: fillbar linear forwards; }
@keyframes fillbar { from { width: 0; } to { width: 100%; } }
.ctrl button { all: unset; cursor: pointer; font-size: 13px; color: var(--ink-2); padding: 2px 8px; border-radius: 3px; }
.ctrl button:hover { color: var(--ink); background: var(--paper-2); }
.ctrl .skipb { border: 1px solid var(--paper-2); font-size: 12px; }

.rows { width: 100%; height: auto; display: block; overflow: visible; margin-top: 8px; transition: opacity .8s; }
.rows.hide { opacity: 0; height: 0; }
.node.low .bar { stroke-dasharray: 4 3; }
.hit { fill: transparent; }
.node.crux:hover .hit, .node.crux.on .hit { fill: var(--paper-2); fill-opacity: .45; }
.track { stroke: var(--paper-2); stroke-width: 7; }
.axis { stroke: var(--ink); }
.bar { stroke: var(--sup); stroke-width: 7; }
.mark { fill: none !important; }
@media (max-width: 900px) { .big { font-size: 18px; } .two { grid-template-columns: 1fr; gap: 10px; } }
</style>
