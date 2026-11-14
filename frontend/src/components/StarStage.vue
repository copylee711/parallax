<script setup lang="ts">
// 结果页的星图幻灯片（规格 05 §4）：一页只讲一件事，先结论后证据。
// 第一次进入时自动播一遍；任何手动翻页都会停下自动播放。最后一页可自由拖拽、悬停、点星看回答。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Topic } from '../api'
import type { Hover, Stage, StarScene } from '../lib/starScene'
import KanshanBuddy from './KanshanBuddy.vue'

const props = defineProps<{ topic: Topic }>()
const emit = defineEmits<{ answer: [id: string]; details: [] }>()

const CAMP_COLORS = ['#56d4dd', '#f0883e', '#a371f7', '#e3b341']
const KIND_NOTE: Record<string, string> = {
  fact: '这是事实之争：可以查证。',
  value: '这是取舍不同：不是谁对谁错。',
  definition: '这是说法不同：先对齐概念。',
  prediction: '这是对未来的判断：时间会给答案。',
}

const root = ref<HTMLElement>()
const canvas = ref<HTMLCanvasElement>()
const buddy = ref<InstanceType<typeof KanshanBuddy>>()
let scene: StarScene | null = null
const hover = ref<Hover | null>(null)
const labels = ref<{ x: number; y: number; text: string; sub: string; color: string }[]>([])
const ticks = ref<{ x: number; y: number; year: number }[]>([])
const idx = ref(-1)
const auto = ref(!matchMedia('(prefers-reduced-motion: reduce)').matches)
const inView = ref(true)
const failed3d = ref(false)
let raf = 0
let autoTimer = 0

const t = computed(() => props.topic)
const pct = (a: number) => Math.round(a * 100)
const prop = (id: string) => t.value.propositions.find(p => p.id === id)
const campIdx = (id: string) => t.value.camps.findIndex(c => c.id === id)

/** 主页面只放一条共识：表态人数最多的那条 */
const consensusProp = computed(() => t.value.consensus.map(prop).filter(p => p).sort((a, b) => b!.stated_by - a!.stated_by)[0])
const crux = computed(() => t.value.cruxes[0])

/** 早年与近两年，第一个阵营占比的变化 */
const timeTitle = computed(() => {
  const tt = t.value
  if (!tt.camps.length) return '这些年，讨论一直在变'
  const ys = tt.answers.map(a => new Date(a.created_at * 1000).getFullYear())
  const y1 = Math.max(...ys)
  const share = (pick: (y: number) => boolean) => {
    const xs = tt.answers.filter((a, i) => a.camp && pick(ys[i]))
    return xs.length ? pct(xs.filter(a => a.camp === tt.camps[0].id).length / xs.length) : 0
  }
  return `「${tt.camps[0].label}」早年占 ${share(y => y <= y1 - 4)}%，近两年占 ${share(y => y >= y1 - 1)}%`
})

interface Slide { label: string; title: string; stage: Stage; say: string; ms: number; body: string }
const slides = computed<Slide[]>(() => {
  const tt = t.value, s = tt.summary
  const out: Slide[] = [{
    label: 'verdict', body: 'meta', stage: { kind: 'verdict' }, ms: 7000,
    title: s.one_liner || tt.question, say: `我读完了 ${s.answer_count} 个回答。先说结论。`,
  }, {
    label: 'planets', body: 'planets', stage: { kind: 'planets' }, ms: 7000,
    title: tt.camps.length ? `${s.answer_count} 个回答，聚成 ${tt.camps.length} 颗星球` : '观点很分散，没有聚成星球',
    say: tt.camps.length ? '同一种看法的回答，会被引力拉到一起。' : '大家各说各的，没形成阵营。',
  }]
  const cp = consensusProp.value
  if (cp && tt.camps.length) out.push({
    label: 'common-ground', body: 'consensus', stage: { kind: 'consensus', prop: cp.id }, ms: 7500,
    title: cp.text, say: '这一条，两颗星球都认。亮着的是表态认同的回答。',
  })
  if (crux.value) out.push({
    label: 'fault-line', body: 'crux', stage: { kind: 'crux', prop: crux.value.proposition }, ms: 10000,
    title: crux.value.question, say: '真正吵的在这里。绿的认同，红的不认同。',
  })
  out.push({ label: 'light-years', body: 'time', stage: { kind: 'time' }, ms: 7500, title: timeTitle.value, say: '越靠左的星，光出发得越早。' })
  out.push({
    label: 'explore', body: 'explore', stage: { kind: 'explore' }, ms: 0, title: '剩下的，自己看',
    say: '拖一拖，转一转。点任意一颗星，看它的原话。',
  })
  return out
})
const slide = computed(() => slides.value[idx.value])

function goTo(i: number, manual = true) {
  if (manual) stopAuto()
  idx.value = Math.max(0, Math.min(slides.value.length - 1, i))
}
function stopAuto() { auto.value = false; clearTimeout(autoTimer) }
function toggleAuto() {
  if (auto.value) return stopAuto()
  auto.value = true
  if (idx.value >= slides.value.length - 1) idx.value = -1
  goTo(idx.value + 1, false)
}
watch(idx, i => {
  const s = slides.value[i]
  if (!s) return
  scene?.setStage(s.stage)
  buddy.value?.say(s.say, i === 0 ? 'wave' : 'point')
  clearTimeout(autoTimer)
  if (auto.value && s.ms) autoTimer = window.setTimeout(() => goTo(i + 1, false), s.ms)
  else if (auto.value) auto.value = false
})

function onKey(e: KeyboardEvent) {
  if (!inView.value || (e.target as HTMLElement)?.closest('input, textarea, [contenteditable]')) return
  if (e.key === 'ArrowRight') { e.preventDefault(); goTo(idx.value + 1) }
  if (e.key === 'ArrowLeft') { e.preventDefault(); goTo(idx.value - 1) }
}

function frame() {
  raf = requestAnimationFrame(frame)
  if (!scene) return
  const k = slide.value?.stage.kind
  labels.value = k && k !== 'time' && k !== 'verdict'
    ? t.value.camps.map((c, i) => {
      const p = scene!.project(scene!.centers[i].clone().setY(1.9))
      return { x: p.x, y: p.y, text: c.label, sub: `planet-0${i + 1} · ${c.size} answers`, color: CAMP_COLORS[i % 4] }
    })
    : []
  if (k === 'time') {
    const [y0, y1] = scene.yearRange
    const step = y1 - y0 > 8 ? 2 : 1
    const out = []
    for (let y = y0; y <= y1; y += step) { const p = scene.project(scene.yearAnchor(y)); out.push({ x: p.x, y: p.y, year: y }) }
    ticks.value = out
  } else ticks.value = []
}

let io: IntersectionObserver | null = null
onMounted(async () => {
  window.addEventListener('keydown', onKey)
  io = new IntersectionObserver(([e]) => { inView.value = e.intersectionRatio > 0.5 }, { threshold: [0, 0.5, 1] })
  if (root.value) io.observe(root.value)
  try {
    const { StarScene } = await import('../lib/starScene')
    await nextTick()
    if (!canvas.value) return
    scene = new StarScene(canvas.value, t.value)
    scene.onHover = h => { hover.value = h }
    scene.onPick = a => emit('answer', a.id)
  } catch {
    failed3d.value = true
  }
  frame()
  goTo(0, false)
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  io?.disconnect()
  cancelAnimationFrame(raf)
  clearTimeout(autoTimer)
  scene?.dispose()
})

const year = (s: number) => new Date(s * 1000).getFullYear()
const campRate = (campId: string) => pct(consensusProp.value?.by_camp[campId]?.support ?? 0)
</script>

<template>
  <section ref="root" class="stage" aria-label="星图">
    <canvas v-show="!failed3d" ref="canvas" class="scene" />

    <div v-for="l in labels" :key="l.text" class="plabel" :style="{ left: l.x + 'px', top: l.y + 'px' }">
      <span class="pname" :style="{ color: l.color }">{{ l.text }}</span>
      <span class="mono dim">{{ l.sub }}</span>
    </div>
    <div v-for="tk in ticks" :key="tk.year" class="tick mono" :style="{ left: tk.x + 'px', top: tk.y + 'px' }">{{ tk.year }}</div>

    <div v-if="hover" class="hcard" :style="{ left: hover.x + 16 + 'px', top: hover.y + 'px' }">
      <div class="mono dim">{{ hover.answer.author || '匿名用户' }} · {{ year(hover.answer.created_at) }} · {{ hover.answer.votes }} 赞同</div>
      <p>{{ hover.answer.excerpt.slice(0, 120) }}…</p>
      <div class="mono dim">click → 看这条回答</div>
    </div>

    <div v-if="slide" :key="idx" class="copy">
      <div class="mono lbl"><span class="num">{{ String(idx + 1).padStart(2, '0') }}</span>{{ slide.label }}</div>
      <h2>{{ slide.title }}</h2>

      <div v-if="slide.body === 'meta'" class="meta">
        <div><b>{{ t.summary.answer_count }}</b><span class="mono dim">answers</span></div>
        <div><b>{{ t.camps.length }}</b><span class="mono dim">planets</span></div>
        <div><b>{{ t.summary.consensus_count }}</b><span class="mono dim">common ground</span></div>
        <div><b>{{ t.summary.crux_count }}</b><span class="mono dim">fault lines</span></div>
      </div>

      <div v-else-if="slide.body === 'planets'" class="rows">
        <div v-for="(c, i) in t.camps" :key="c.id" class="row">
          <i class="dot" :style="{ background: CAMP_COLORS[i % 4] }" />
          <div>
            <div class="rname">{{ c.label }} <span class="mono dim">{{ c.size }} · {{ pct(c.share) }}%</span></div>
            <div class="rsub">{{ c.signature.slice(0, 2).map(id => prop(id)?.text ?? id).join('；') }}</div>
          </div>
        </div>
        <p v-if="!t.camps.length" class="lede">回答之间的立场没有形成稳定的分组，下面的详情按命题逐条列出。</p>
      </div>

      <div v-else-if="slide.body === 'consensus' && consensusProp" class="rows">
        <div v-for="(c, i) in t.camps" :key="c.id" class="row bar-row">
          <span class="rname" :style="{ color: CAMP_COLORS[i % 4] }">{{ c.label }}</span>
          <span class="meter"><span :style="{ width: campRate(c.id) + '%' }" /></span>
          <span class="mono">{{ campRate(c.id) }}% 认同 · {{ consensusProp.by_camp[c.id]?.stated ?? 0 }} 人表态</span>
        </div>
      </div>

      <div v-else-if="slide.body === 'crux' && crux" class="sides">
        <div v-for="sd in crux.sides" :key="sd.camp" class="side" :class="sd.stance">
          <div class="mono">{{ sd.stance === 'support' ? '认同' : '不认同' }} · <span :style="{ color: CAMP_COLORS[campIdx(sd.camp) % 4] }">{{ t.camps[campIdx(sd.camp)]?.label }}</span></div>
          <p v-if="sd.argument">{{ sd.argument }}</p>
        </div>
        <div class="mono dim note">{{ KIND_NOTE[crux.kind] }}</div>
      </div>

      <p v-else-if="slide.body === 'time'" class="lede">每颗星按回答发出的年份排开。<template v-if="t.camps.length >= 2">上面一行是「{{ t.camps[0].label }}」，下面一行是「{{ t.camps[1].label }}」，</template>中间是没归入阵营的回答。悬停可以看原话。</p>

      <div v-else-if="slide.body === 'explore'" class="explore">
        <p class="lede">拖动旋转 · 悬停看回答 · 点一颗星看它的原话。全部共识、分歧和这些年的变化在下面。</p>
        <button class="btn ghost" @click="emit('details')">往下看详情 ↓</button>
      </div>
    </div>

    <p v-if="failed3d" class="no3d mono dim">这台设备画不了星图，往下看文字版。</p>

    <div class="buddy-slot"><KanshanBuddy ref="buddy" /></div>

    <nav class="segs" aria-label="翻页">
      <button v-for="(s, i) in slides" :key="s.label" class="seg" :class="{ on: i === idx, past: i < idx, auto: auto && i === idx }"
              :style="{ '--ms': s.ms + 'ms' }" @click="goTo(i)">
        <span class="mono">{{ s.label }}</span>
      </button>
      <div class="ctrl">
        <button class="mono" :disabled="idx <= 0" aria-label="上一页" @click="goTo(idx - 1)">←</button>
        <button class="mono play" @click="toggleAuto">{{ auto ? 'pause' : 'play' }}</button>
        <span class="mono">{{ String(idx + 1).padStart(2, '0') }} / {{ String(slides.length).padStart(2, '0') }}</span>
        <button class="mono" :disabled="idx >= slides.length - 1" aria-label="下一页" @click="goTo(idx + 1)">→</button>
      </div>
    </nav>
  </section>
</template>

<style scoped>
.stage {
  position: relative; height: calc(100svh - 57px); min-height: 560px; overflow: hidden;
  width: 100vw; margin-left: calc(50% - 50vw); border-bottom: 1px solid var(--line);
}
.scene { position: absolute; inset: 0 0 56px; width: 100%; height: calc(100% - 56px); display: block; touch-action: none; }
.dim { color: var(--ink-3); }
.copy {
  position: absolute; left: 0; top: 0; bottom: 56px; width: min(520px, 42vw); padding: 48px 40px 32px;
  border-right: 1px solid var(--line); background: linear-gradient(90deg, var(--paper) 72%, transparent);
  display: flex; flex-direction: column; gap: 20px; z-index: 2; overflow-y: auto;
  animation: enter .7s cubic-bezier(.2, .7, .2, 1) both;
}
.lbl { color: var(--ink-3); }
.lbl .num { color: var(--ink); margin-right: 10px; }
h2 { font-size: clamp(28px, 3vw, 42px); line-height: 1.3; font-weight: 420; margin: 0; text-wrap: balance; }
.lede { color: var(--ink-2); font-size: 15px; line-height: 1.8; margin: 0; }
.meta { display: grid; grid-template-columns: repeat(2, 1fr); border-top: 1px solid var(--line); }
.meta > div { padding: 14px 0; border-bottom: 1px solid var(--line); display: flex; flex-direction: column; gap: 2px; }
.meta b { font-size: 32px; font-weight: 560; font-variant-numeric: tabular-nums; }
.rows { display: flex; flex-direction: column; border-top: 1px solid var(--line); }
.row { display: flex; gap: 14px; padding: 14px 0; border-bottom: 1px solid var(--line); align-items: flex-start; }
.dot { width: 9px; height: 9px; border-radius: 50%; margin-top: 8px; flex: none; }
.rname { font-size: 16px; font-weight: 500; }
.rsub { color: var(--ink-2); font-size: 13px; line-height: 1.7; margin-top: 4px; }
.bar-row { align-items: center; }
.bar-row .rname { width: 7em; flex: none; font-size: 14px; }
.meter { flex: 1; height: 2px; background: var(--line); position: relative; }
.meter span { position: absolute; left: 0; top: 0; bottom: 0; background: var(--ink); transition: width .9s cubic-bezier(.2, .7, .2, 1); }
.sides { display: flex; flex-direction: column; border-top: 1px solid var(--line); }
.side { padding: 12px 0 12px 14px; border-bottom: 1px solid var(--line); border-left: 2px solid; }
.side.support { border-left-color: var(--sup); }
.side.oppose { border-left-color: var(--opp); }
.side p { margin: 6px 0 0; font-size: 14px; line-height: 1.75; color: var(--ink-2); }
.note { padding-top: 10px; }
.explore { display: flex; flex-direction: column; gap: 18px; align-items: flex-start; }

.plabel { white-space: nowrap; position: absolute; transform: translate(-50%, -100%); display: flex; flex-direction: column; align-items: center; gap: 2px; pointer-events: none; z-index: 1; }
.pname { font-size: 15px; font-weight: 500; letter-spacing: .06em; }
.tick { position: absolute; transform: translate(-50%, 0); color: var(--ink-3); pointer-events: none; }
.hcard {
  position: absolute; width: 300px; transform: translateY(-50%); z-index: 4; pointer-events: none;
  background: #11151c; border: 1px solid var(--line); border-radius: 6px; padding: 12px 14px;
}
.hcard p { font-size: 13px; line-height: 1.7; margin: 6px 0; color: var(--ink-2); }
.no3d { position: absolute; right: 40px; top: 50%; }
.buddy-slot { position: absolute; right: 18px; bottom: 68px; z-index: 5; }

.segs { position: absolute; left: 0; right: 0; bottom: 0; height: 56px; display: flex; border-top: 1px solid var(--line); background: var(--paper); z-index: 3; }
.seg { all: unset; cursor: pointer; flex: 1; border-right: 1px solid var(--line); padding: 0 16px; position: relative; color: var(--ink-3); display: flex; align-items: center; }
.seg::before { content: ""; position: absolute; left: 0; top: -1px; height: 2px; width: 0; background: var(--ink); }
.seg.past::before { width: 100%; background: rgba(240, 246, 252, .35); }
.seg.on::before { width: 100%; }
.seg.auto::before { animation: fill var(--ms) linear both; }
@keyframes fill { from { width: 0; } to { width: 100%; } }
.seg.on, .seg:hover { color: var(--ink); }
.ctrl { display: flex; align-items: center; gap: 16px; padding: 0 22px; }
.ctrl button { all: unset; cursor: pointer; color: var(--ink-2); font: 12px var(--mono); }
.ctrl button:hover { color: var(--ink); }
.ctrl button:disabled { opacity: .3; cursor: default; }
.ctrl .play { width: 3.5em; text-align: center; }
@keyframes enter { from { opacity: 0; transform: translateX(-16px); } }

@media (max-width: 760px) {
  .stage { min-height: 600px; }
  .copy { width: 100%; top: auto; max-height: 58%; padding: 18px 16px; border-right: 0; gap: 12px;
    background: linear-gradient(0deg, var(--paper) 82%, transparent); }
  h2 { font-size: 22px; }
  .meta b { font-size: 24px; }
  .seg .mono { display: none; }
  .seg { padding: 0; }
  .ctrl { gap: 12px; padding: 0 12px; }
  .buddy-slot, .hcard { display: none; }
}
</style>
