<script setup lang="ts">
// 主题 Plan B 原型（docs/design/05）：星图 + 幻灯片式结论 + 3D 刘看山。只读线上已有议题，不挂入口。
import '@fontsource-variable/mona-sans'
import '@fontsource-variable/noto-sans-sc'
import '@fontsource-variable/jetbrains-mono'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import type { Answer, Topic } from '../api'
import { api, isFull } from '../api'
import { Kanshan } from './kanshan'
import type { Hover, Stage } from './starScene'
import { CAMP_COLORS, StarScene } from './starScene'

const SAMPLES = [
  { id: 't_8f3a023714', q: '买房还是租房' },
  { id: 't_2b5fc26388', q: '程序员35岁危机' },
  { id: 't_f1de6273d1', q: '考研还是工作' },
]
const KIND_NOTE: Record<string, string> = {
  fact: '这是事实之争：可以查证。',
  value: '这是取舍不同：不是谁对谁错。',
  definition: '这是说法不同：先对齐概念。',
  prediction: '这是对未来的判断：时间会给答案。',
}

const params = new URLSearchParams(location.search)
const topicId = ref(params.get('id') || SAMPLES[0].id)
const topic = shallowRef<Topic | null>(null)
const error = ref('')
const idx = ref(0)
const sceneCanvas = ref<HTMLCanvasElement>()
const kanCanvas = ref<HTMLCanvasElement>()
let scene: StarScene | null = null
let kan: Kanshan | null = null
const hover = ref<Hover | null>(null)
const labels = ref<{ x: number; y: number; text: string; sub: string; color: string }[]>([])
const ticks = ref<{ x: number; y: number; year: number }[]>([])
const bubble = ref('')
let bubbleTimer = 0
let raf = 0
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches

const pct = (a: number, b: number) => (b ? Math.round((a / b) * 100) : 0)
const prop = (id: string) => topic.value?.propositions.find(p => p.id === id)

interface Slide { label: string; title: string; stage: Stage; say: string; body?: 'planets' | 'consensus' | 'crux' | 'time' | 'meta' | 'explore' }

const slides = computed<Slide[]>(() => {
  const t = topic.value
  if (!t) return []
  const s = t.summary
  const out: Slide[] = [{
    label: 'verdict', title: s.one_liner || t.question, stage: { kind: 'verdict' }, body: 'meta',
    say: `我读完了 ${s.answer_count} 个回答。先说结论。`,
  }]
  out.push({
    label: 'planets', stage: { kind: 'planets' }, body: 'planets',
    title: t.camps.length ? `${s.answer_count} 个回答，聚成 ${t.camps.length} 颗星球` : '观点很分散，没有聚成星球',
    say: t.camps.length ? '同一种看法的回答，会被引力拉到一起。' : '大家各说各的，没形成阵营。',
  })
  const cp = consensusProp.value
  if (cp) out.push({
    label: 'common-ground', stage: { kind: 'consensus', prop: cp.id }, body: 'consensus',
    title: cp.text, say: '这一条，两颗星球都认。亮着的是表态认同的回答。',
  })
  const c = t.cruxes[0]
  if (c) out.push({
    label: 'fault-line', stage: { kind: 'crux', prop: c.proposition }, body: 'crux',
    title: c.question, say: '真正吵的在这里。绿的认同，红的不认同。',
  })
  out.push({ label: 'light-years', stage: { kind: 'time' }, body: 'time', title: timeTitle.value, say: '越靠左的星，光出发得越早。' })
  out.push({
    label: 'explore', stage: { kind: 'explore' }, body: 'explore', title: '剩下的，自己看',
    say: '拖一拖，转一转。点任意一颗星，看它的原话。',
  })
  return out
})

/** 早年与近两年，第一个阵营占比的变化 */
const timeTitle = computed(() => {
  const t = topic.value
  if (!t || !t.camps.length) return '十几年来，讨论一直在变'
  const ys = t.answers.map(a => new Date(a.created_at * 1000).getFullYear())
  const y1 = Math.max(...ys)
  const share = (pick: (y: number) => boolean) => {
    const xs = t.answers.filter((a, i) => a.camp && pick(ys[i]))
    return xs.length ? pct(xs.filter(a => a.camp === t.camps[0].id).length, xs.length) : 0
  }
  const early = share(y => y <= y1 - 4), late = share(y => y >= y1 - 1)
  return `「${t.camps[0].label}」早年占 ${early}%，近两年占 ${late}%`
})

const slide = computed(() => slides.value[idx.value])
const campOf = (id: string) => topic.value?.camps.findIndex(c => c.id === id) ?? -1
const crux = computed(() => topic.value?.cruxes[0])
/** 主页面只放一条共识：表态人数最多的那条 */
const consensusProp = computed(() => {
  const t = topic.value
  if (!t) return undefined
  return t.consensus.map(prop).filter(p => p).sort((a, b) => b!.stated_by - a!.stated_by)[0]
})
const rate = (camp: string) => Math.round((consensusProp.value?.by_camp[camp]?.support ?? 0) * 100)

function say(text: string, ms = 4200) {
  bubble.value = text
  clearTimeout(bubbleTimer)
  bubbleTimer = window.setTimeout(() => { bubble.value = '' }, ms)
}

function goTo(i: number) {
  if (!slides.value.length) return
  idx.value = Math.max(0, Math.min(slides.value.length - 1, i))
}
watch(idx, i => {
  const s = slides.value[i]
  if (!s) return
  scene?.setStage(s.stage)
  kan?.setMood(i === 0 ? 'wave' : 'point')
  say(s.say)
})

function onKey(e: KeyboardEvent) {
  if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ') { e.preventDefault(); goTo(idx.value + 1) }
  if (e.key === 'ArrowLeft' || e.key === 'PageUp') { e.preventDefault(); goTo(idx.value - 1) }
}
let wheelLock = 0
function onWheel(e: WheelEvent) {
  if (slide.value?.stage.kind === 'explore' && e.deltaY > 0) return
  const now = Date.now()
  if (now < wheelLock || Math.abs(e.deltaY) < 20) return
  wheelLock = now + 900
  goTo(idx.value + (e.deltaY > 0 ? 1 : -1))
}

function frame() {
  raf = requestAnimationFrame(frame)
  const t = topic.value
  if (!scene || !t) return
  const k = slide.value?.stage.kind
  labels.value = k === 'planets' || k === 'explore' || k === 'consensus' || k === 'crux'
    ? t.camps.map((c, i) => {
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

async function load() {
  error.value = ''
  scene?.dispose(); scene = null
  topic.value = null
  try {
    const t = await api.topic(topicId.value)
    if (!isFull(t) || t.partial) { error.value = '这个议题还没分析完。'; return }
    topic.value = t
    document.title = `${t.question} · 观星台（Plan B 原型）`
    await nextTick()
    if (sceneCanvas.value) {
      scene = new StarScene(sceneCanvas.value, t)
      scene.onHover = h => { hover.value = h }
      scene.onPick = (a: Answer) => window.open(a.url, '_blank', 'noopener')
    }
    idx.value = -1
    await nextTick()
    goTo(0)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  }
}

function pick(id: string) {
  topicId.value = id
  history.replaceState(null, '', `/lab/planb?id=${id}`)
  load()
}

function poke() {
  kan?.setMood('wave')
  say('我是刘看山，今天当观星员。← → 翻页，最后一页可以自己转着看。')
}

onMounted(() => {
  document.documentElement.classList.add('lab-dark')
  try { if (kanCanvas.value) kan = new Kanshan(kanCanvas.value) } catch { /* 不支持 WebGL 时不显示小助手 */ }
  window.addEventListener('keydown', onKey)
  frame()
  load()
})
onBeforeUnmount(() => {
  document.documentElement.classList.remove('lab-dark')
  window.removeEventListener('keydown', onKey)
  cancelAnimationFrame(raf)
  scene?.dispose(); kan?.dispose()
})

const year = (s: number) => new Date(s * 1000).getFullYear()
</script>

<template>
  <div class="pb" :class="{ reduced }" @wheel.passive="onWheel">
    <header class="bar">
      <div class="cell brand">
        <span class="mark">观星台</span>
        <span class="mono dim">plan-b / prototype</span>
      </div>
      <div class="cell q">
        <span class="mono dim">topic</span>
        <span class="qtext">{{ topic?.question ?? '…' }}</span>
      </div>
      <nav class="cell picks">
        <button v-for="s in SAMPLES" :key="s.id" class="mono pick" :class="{ on: s.id === topicId }" @click="pick(s.id)">{{ s.q }}</button>
      </nav>
    </header>

    <main class="stage">
      <canvas ref="sceneCanvas" class="scene" />

      <div v-for="l in labels" :key="l.text" class="plabel" :style="{ left: l.x + 'px', top: l.y + 'px' }">
        <span class="pname" :style="{ color: l.color }">{{ l.text }}</span>
        <span class="mono dim">{{ l.sub }}</span>
      </div>
      <div v-for="t in ticks" :key="t.year" class="tick mono" :style="{ left: t.x + 'px', top: t.y + 'px' }">{{ t.year }}</div>

      <div v-if="hover" class="hcard" :style="{ left: hover.x + 16 + 'px', top: hover.y + 'px' }">
        <div class="mono dim">{{ hover.answer.author || '匿名用户' }} · {{ year(hover.answer.created_at) }} · {{ hover.answer.votes }} 赞同</div>
        <p>{{ hover.answer.excerpt.slice(0, 120) }}…</p>
        <div class="mono dim">click → 打开原回答</div>
      </div>

      <section v-if="slide && topic" :key="idx" class="copy">
        <div class="mono label"><span class="num">{{ String(idx + 1).padStart(2, '0') }}</span> {{ slide.label }}</div>
        <h1>{{ slide.title }}</h1>

        <div v-if="slide.body === 'meta'" class="meta">
          <div><b>{{ topic.summary.answer_count }}</b><span class="mono dim">answers</span></div>
          <div><b>{{ topic.camps.length }}</b><span class="mono dim">planets</span></div>
          <div><b>{{ topic.summary.consensus_count }}</b><span class="mono dim">common ground</span></div>
          <div><b>{{ topic.summary.crux_count }}</b><span class="mono dim">fault lines</span></div>
        </div>

        <div v-else-if="slide.body === 'planets'" class="rows">
          <div v-for="(c, i) in topic.camps" :key="c.id" class="row">
            <i class="dot" :style="{ background: CAMP_COLORS[i % 4] }" />
            <div>
              <div class="rname">{{ c.label }} <span class="mono dim">{{ c.size }} · {{ Math.round(c.share * 100) }}%</span></div>
              <div class="rsub">{{ c.signature.slice(0, 2).map(id => prop(id)?.text ?? id).join('；') }}</div>
            </div>
          </div>
        </div>

        <div v-else-if="slide.body === 'consensus' && consensusProp" class="rows">
          <div v-for="(c, i) in topic.camps" :key="c.id" class="row bar-row">
            <span class="rname" :style="{ color: CAMP_COLORS[i % 4] }">{{ c.label }}</span>
            <span class="meter"><span :style="{ width: rate(c.id) + '%' }" /></span>
            <span class="mono">{{ rate(c.id) }}% 认同 · {{ consensusProp.by_camp[c.id]?.stated ?? 0 }} 人表态</span>
          </div>
        </div>

        <div v-else-if="slide.body === 'crux' && crux" class="sides">
          <div v-for="sd in crux.sides" :key="sd.camp" class="side" :class="sd.stance">
            <div class="mono">{{ sd.stance === 'support' ? '认同' : '不认同' }} · <span :style="{ color: CAMP_COLORS[campOf(sd.camp) % 4] }">{{ topic.camps[campOf(sd.camp)]?.label }}</span></div>
            <p>{{ sd.argument }}</p>
          </div>
          <div class="mono dim note">{{ KIND_NOTE[crux.kind] }}</div>
        </div>

        <p v-else-if="slide.body === 'time'" class="lede">每颗星按回答发出的年份排开。上面一行是「{{ topic.camps[0]?.label }}」，下面一行是「{{ topic.camps[1]?.label }}」，中间是没归入阵营的回答。悬停可以看原话。</p>

        <p v-else-if="slide.body === 'explore'" class="lede">拖动旋转 · 悬停看回答 · 点击打开知乎原文。完整的共识、分歧和每条回答，在下面的详情里（原型未做）。</p>
      </section>

      <p v-if="error" class="err mono">{{ error }}</p>
      <p v-else-if="!topic" class="err mono dim">loading…</p>
    </main>

    <footer class="foot">
      <div class="cell segs">
        <button v-for="(s, i) in slides" :key="s.label" class="seg" :class="{ on: i === idx, past: i < idx }" :aria-label="s.label" @click="goTo(i)">
          <span class="mono">{{ s.label }}</span>
        </button>
      </div>
      <div class="cell ctrl">
        <button class="mono nav" :disabled="idx <= 0" @click="goTo(idx - 1)">← prev</button>
        <span class="mono">{{ String(idx + 1).padStart(2, '0') }} / {{ String(slides.length).padStart(2, '0') }}</span>
        <button class="mono nav" :disabled="idx >= slides.length - 1" @click="goTo(idx + 1)">next →</button>
      </div>
    </footer>

    <div class="kan">
      <transition name="fade"><div v-if="bubble" class="bubble">{{ bubble }}</div></transition>
      <canvas ref="kanCanvas" class="kcanvas" title="刘看山" @click="poke" />
    </div>
  </div>
</template>

<style>
html.lab-dark body::before { display: none; }
html.lab-dark body { background: #0a0c10; }
</style>

<style scoped>
.pb {
  --bg: #0a0c10; --fg: #e6edf3; --dim: #7d8590; --line: rgba(240, 246, 252, .09);
  --sup: #3fb950; --opp: #f85149;
  position: fixed; inset: 0; z-index: 10; background: var(--bg); color: var(--fg);
  display: grid; grid-template-rows: 64px 1fr 64px; overflow: hidden;
  font-family: "Mona Sans Variable", "Noto Sans SC Variable", system-ui, sans-serif; font-weight: 380;
  -webkit-font-smoothing: antialiased;
}
.mono { font-family: "JetBrains Mono Variable", ui-monospace, monospace; font-size: 12px; letter-spacing: .02em; }
.dim { color: var(--dim); }
button { background: none; border: 0; color: inherit; cursor: pointer; padding: 0; }

.bar, .foot { display: flex; border-color: var(--line); border-style: solid; border-width: 0; position: relative; z-index: 3; background: var(--bg); }
.bar { border-bottom-width: 1px; }
.foot { border-top-width: 1px; }
.cell { display: flex; align-items: center; gap: 14px; padding: 0 24px; border-right: 1px solid var(--line); }
.cell:last-child { border-right: 0; }
.brand { width: 300px; }
.mark { font: 500 18px "Noto Sans SC Variable", sans-serif; letter-spacing: .32em; }
.q { flex: 1; min-width: 0; }
.qtext { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 14px; }
.picks { gap: 4px; }
.pick { padding: 6px 10px; border: 1px solid transparent; border-radius: 4px; color: var(--dim); }
.pick:hover { color: var(--fg); }
.pick.on { border-color: var(--line); color: var(--fg); }

.stage { position: relative; }
.scene { position: absolute; inset: 0; width: 100%; height: 100%; display: block; touch-action: none; }

.copy {
  position: absolute; left: 0; top: 0; bottom: 0; width: min(520px, 42vw); padding: 56px 40px 40px;
  border-right: 1px solid var(--line); background: linear-gradient(90deg, var(--bg) 70%, transparent);
  display: flex; flex-direction: column; gap: 22px; z-index: 2; pointer-events: none;
  animation: enter .7s cubic-bezier(.2, .7, .2, 1) both;
}
.copy > * { pointer-events: auto; }
.label { color: var(--dim); text-transform: lowercase; }
.label .num { color: var(--fg); margin-right: 8px; }
h1 { font-size: clamp(30px, 3.1vw, 44px); line-height: 1.28; font-weight: 420; margin: 0; letter-spacing: .01em; text-wrap: balance; }
.lede { color: var(--dim); font-size: 15px; line-height: 1.8; margin: 0; max-width: 32em; }
.meta { display: grid; grid-template-columns: repeat(2, 1fr); border-top: 1px solid var(--line); }
.meta > div { padding: 16px 0; border-bottom: 1px solid var(--line); display: flex; flex-direction: column; gap: 4px; }
.meta b { font: 600 34px "Mona Sans Variable", sans-serif; font-variant-numeric: tabular-nums; }
.rows { display: flex; flex-direction: column; border-top: 1px solid var(--line); }
.row { display: flex; gap: 14px; padding: 16px 0; border-bottom: 1px solid var(--line); align-items: flex-start; }
.dot { width: 9px; height: 9px; border-radius: 50%; margin-top: 7px; flex: none; }
.rname { font-size: 16px; font-weight: 500; }
.rsub { color: var(--dim); font-size: 13px; line-height: 1.7; margin-top: 4px; }
.bar-row { align-items: center; }
.bar-row .rname { width: 7em; flex: none; font-size: 14px; }
.meter { flex: 1; height: 2px; background: var(--line); position: relative; }
.meter span { position: absolute; left: 0; top: 0; bottom: 0; background: var(--fg); transition: width .9s cubic-bezier(.2, .7, .2, 1); }
.sides { display: flex; flex-direction: column; gap: 0; border-top: 1px solid var(--line); }
.side { padding: 14px 0 14px 14px; border-bottom: 1px solid var(--line); border-left: 2px solid; }
.side.support { border-left-color: var(--sup); }
.side.oppose { border-left-color: var(--opp); }
.side p { margin: 6px 0 0; font-size: 14px; line-height: 1.75; color: #c9d1d9; }
.note { padding-top: 12px; }

.plabel { white-space: nowrap; position: absolute; transform: translate(-50%, -100%); display: flex; flex-direction: column; align-items: center; gap: 2px; pointer-events: none; z-index: 1; transition: opacity .4s; }
.pname { font-size: 15px; font-weight: 500; letter-spacing: .06em; }
.tick { position: absolute; transform: translate(-50%, 0); color: var(--dim); pointer-events: none; }
.hcard {
  position: absolute; width: 300px; transform: translateY(-50%); z-index: 4; pointer-events: none;
  background: #11151c; border: 1px solid var(--line); border-radius: 6px; padding: 12px 14px;
}
.hcard p { font-size: 13px; line-height: 1.7; margin: 6px 0; color: #c9d1d9; }

.segs { flex: 1; gap: 0; padding: 0; align-items: stretch; }
.seg { flex: 1; border-right: 1px solid var(--line); text-align: left; padding: 0 16px; position: relative; color: var(--dim); }
.seg::before { content: ""; position: absolute; left: 0; right: 0; top: -1px; height: 2px; background: transparent; transition: background .4s; }
.seg.past::before { background: rgba(240, 246, 252, .35); }
.seg.on::before { background: var(--fg); }
.seg.on { color: var(--fg); }
.seg:hover { color: var(--fg); }
.ctrl { gap: 18px; }
.nav:disabled { opacity: .3; cursor: default; }

.kan { position: absolute; right: 18px; bottom: 76px; z-index: 5; display: flex; align-items: flex-end; gap: 4px; }
.kcanvas { width: 170px; height: 210px; cursor: pointer; }
.bubble {
  max-width: 250px; margin-bottom: 150px; margin-right: -24px; padding: 10px 14px; font-size: 13px; line-height: 1.7;
  background: #f0f6fc; color: #0a0c10; border-radius: 10px 10px 2px 10px;
}
.err { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); }
.fade-enter-active, .fade-leave-active { transition: opacity .3s, transform .3s; }
.fade-enter-from, .fade-leave-to { opacity: 0; transform: translateY(6px); }
@keyframes enter { from { opacity: 0; transform: translateX(-16px); } }
.reduced .copy { animation: none; }

@media (max-width: 760px) {
  .pb { grid-template-rows: 56px 1fr 56px; }
  .brand { width: auto; }
  .q, .picks { display: none; }
  .copy { width: 100%; top: auto; padding: 20px 18px; background: linear-gradient(0deg, var(--bg) 75%, transparent); border-right: 0; gap: 12px; }
  h1 { font-size: 24px; }
  .seg .mono { display: none; }
  .kan { display: none; }
}
</style>
