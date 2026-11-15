<script setup lang="ts">
// 结果页的星图演示（规格 05 §4）：一页讲一件事，页内再分"拍"，由主到次逐拍出现。
// 每一拍：文字像终端打字一样吐出来，镜头推近这一拍讲的东西（某颗行星、光桥、断层、某段年份），HUD 准星框住它，
// 刘看山在底部字幕里说一句。前面的拍淡下去，眼睛只落在当前这一拍。
// 第一次进入时自动播；手动翻页后本页的拍照样播完，但不再自动翻到下一页。最后一页可拖拽、悬停、点星看回答。
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import type { Topic } from '../api'
import type { Focus, Hover, Stage, StarScene } from '../lib/starScene'
import KanshanBuddy from './KanshanBuddy.vue'
import TypeText from './TypeText.vue'

const props = defineProps<{ topic: Topic }>()
const emit = defineEmits<{ answer: [id: string]; details: [] }>()

const CAMP_COLORS = ['#56d4dd', '#f0883e', '#a371f7', '#e3b341']
const KIND_NOTE: Record<string, string> = {
  fact: '这是事实之争：可以查证。',
  value: '这是取舍不同：不是谁对谁错。',
  definition: '这是说法不同：先对齐概念。',
  prediction: '这是对未来的判断：时间会给答案。',
}
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches

const root = ref<HTMLElement>()
const canvas = ref<HTMLCanvasElement>()
const buddy = ref<InstanceType<typeof KanshanBuddy>>()
let scene: StarScene | null = null
const hover = ref<Hover | null>(null)
const labels = ref<{ x: number; y: number; text: string; sub: string; color: string }[]>([])
const ticks = ref<{ x: number; y: number; year: number }[]>([])
const reticle = ref<{ x: number; y: number; r: number; kind: string; i: number } | null>(null)
const idx = ref(-1)
const beat = ref(0)
const playing = ref(!reduced)
const inView = ref(true)
const failed3d = ref(false)
const line = ref('')
let raf = 0
let beatTimer = 0

const t = computed(() => props.topic)
const pct = (a: number) => Math.round(a * 100)
const prop = (id: string) => t.value.propositions.find(p => p.id === id)
const campIdx = (id: string) => t.value.camps.findIndex(c => c.id === id)

/** 主页面只放一条共识：表态人数最多的那条 */
const consensusProp = computed(() => t.value.consensus.map(prop).filter(p => p).sort((a, b) => b!.stated_by - a!.stated_by)[0])
const crux = computed(() => t.value.cruxes[0])
const shownCamps = computed(() => t.value.camps.slice(0, 4))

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

interface Beat { ms: number; focus?: Focus; say?: string }
interface Slide { label: string; title: string; stage: Stage; body: string; beats: Beat[] }
const slides = computed<Slide[]>(() => {
  const tt = t.value, s = tt.summary, camps = shownCamps.value
  const campBeats = (say: (i: number) => string, ms: number): Beat[] => camps.map((_, i) => ({ ms, focus: { kind: 'camp', i }, say: say(i) }))
  const out: Slide[] = [{
    label: 'verdict', body: 'meta', stage: { kind: 'verdict' }, title: s.one_liner || tt.question,
    beats: [
      { ms: 3400, say: `我读完了 ${s.answer_count} 个回答。先说结论。` },
      { ms: 2400 },
      { ms: 2600, say: `${s.consensus_count} 条共识，${s.crux_count} 处真正的分歧。` },
    ],
  }, {
    label: 'planets', body: 'planets', stage: { kind: 'planets' },
    title: tt.camps.length ? `${s.answer_count} 个回答，聚成 ${tt.camps.length} 颗星球` : '观点很分散，没有聚成星球',
    beats: tt.camps.length ? [
      { ms: 2600, say: '同一种看法的回答，会被引力拉到一起。' },
      ...campBeats(i => `「${camps[i].label}」：${camps[i].size} 个回答，占 ${pct(camps[i].share)}%。`, 3600),
      { ms: 2400, say: '两颗星球之间隔着的，就是分歧。' },
    ] : [{ ms: 2600, say: '大家各说各的，没形成阵营。' }, { ms: 2600 }],
  }]
  const cp = consensusProp.value
  if (cp && tt.camps.length) out.push({
    label: 'common-ground', body: 'consensus', stage: { kind: 'consensus', prop: cp.id }, title: cp.text,
    beats: [
      { ms: 3400, focus: { kind: 'bridge' }, say: '这一条，两颗星球都认。' },
      ...campBeats(i => `「${camps[i].label}」里 ${campRate(camps[i].id)}% 认同。`, 2800),
      { ms: 2400, focus: { kind: 'bridge' }, say: '亮着的星，是明确表态认同的回答。' },
    ],
  })
  const cx = crux.value
  if (cx) out.push({
    label: 'fault-line', body: 'crux', stage: { kind: 'crux', prop: cx.proposition }, title: cx.question,
    beats: [
      { ms: 3400, focus: { kind: 'fault' }, say: '真正吵的在这里。' },
      ...cx.sides.map(sd => ({
        ms: 4600, focus: campIdx(sd.camp) >= 0 ? { kind: 'camp' as const, i: campIdx(sd.camp) } : { kind: 'fault' as const },
        say: sd.stance === 'support' ? '绿色的星认同这一条。' : '红色的星不认同。',
      })),
      { ms: 3000, focus: { kind: 'fault' }, say: KIND_NOTE[cx.kind] },
    ],
  })
  out.push({
    label: 'light-years', body: 'time', stage: { kind: 'time' }, title: timeTitle.value,
    beats: [
      { ms: 3000, say: '把星按年份排开。' },
      { ms: 3400, focus: { kind: 'years', x: -3.4 }, say: '越靠左的星，光出发得越早。' },
      { ms: 3400, focus: { kind: 'years', x: 3.4 }, say: '右边是最近两年的回答。' },
      { ms: 2200 },
    ],
  })
  out.push({
    label: 'explore', body: 'explore', stage: { kind: 'explore' }, title: '剩下的，自己看',
    beats: [{ ms: 0, say: '拖一拖，转一转。点任意一颗星，看它的原话。' }],
  })
  return out
})
const slide = computed(() => slides.value[idx.value])
const lastBeat = computed(() => (slide.value?.beats.length ?? 1) - 1)

/** 第 n 拍的元素：没到就藏着，正在讲就高亮，讲过了就淡下去 */
const at = (n: number) => ({ hid: beat.value < n, cur: beat.value === n && n > 0, past: beat.value > n && n > 0 })
const on = (n: number) => beat.value >= n

function runBeat() {
  clearTimeout(beatTimer)
  const s = slide.value
  if (!s) return
  const b = s.beats[beat.value]
  scene?.focus(b.focus ?? null)
  if (b.say) { line.value = b.say; buddy.value?.mood(b.focus ? 'point' : beat.value === 0 && idx.value === 0 ? 'wave' : 'idle') }
  if (!b.ms) { if (idx.value >= slides.value.length - 1) playing.value = false; return }
  beatTimer = window.setTimeout(() => {
    if (beat.value < lastBeat.value) { beat.value++; runBeat() }
    else if (playing.value && idx.value < slides.value.length - 1) goTo(idx.value + 1, false)
  }, b.ms)
}
function goTo(i: number, manual = true) {
  if (manual) playing.value = false
  idx.value = Math.max(0, Math.min(slides.value.length - 1, i))
  beat.value = 0
  scene?.setStage(slides.value[idx.value].stage)
  runBeat()
}
function next() {
  if (beat.value < lastBeat.value) { playing.value = false; beat.value++; runBeat() }
  else goTo(idx.value + 1)
}
function prev() {
  if (beat.value > 0) { playing.value = false; beat.value--; runBeat() }
  else goTo(idx.value - 1)
}
function togglePlay() {
  if (playing.value) { playing.value = false; clearTimeout(beatTimer); return }
  playing.value = true
  if (beat.value < lastBeat.value) { beat.value++; runBeat() }
  else if (idx.value < slides.value.length - 1) goTo(idx.value + 1, false)
  else goTo(0, false)
}

function onKey(e: KeyboardEvent) {
  if (!inView.value || (e.target as HTMLElement)?.closest('input, textarea, [contenteditable]')) return
  if (e.key === 'ArrowRight') { e.preventDefault(); next() }
  if (e.key === 'ArrowLeft') { e.preventDefault(); prev() }
}

function frame() {
  raf = requestAnimationFrame(frame)
  if (!scene) return
  const k = slide.value?.stage.kind
  reticle.value = scene.focusScreen()
  labels.value = k && k !== 'time' && k !== 'verdict' && !reticle.value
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

const reticleText = computed(() => {
  const r = reticle.value
  if (!r) return { name: '', sub: '', color: '' }
  if (r.kind === 'camp') {
    const c = t.value.camps[r.i]
    return { name: c?.label ?? '', sub: `planet-0${r.i + 1} · ${c?.size ?? 0} answers`, color: CAMP_COLORS[r.i % 4] }
  }
  return r.kind === 'bridge' ? { name: 'common ground', sub: '两颗星球都认', color: '#f0f6fc' } : { name: 'fault line', sub: '断层', color: '#f0f6fc' }
})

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
  clearTimeout(beatTimer)
  scene?.dispose()
})

const year = (s: number) => new Date(s * 1000).getFullYear()
function campRate(campId: string) { return pct(consensusProp.value?.by_camp[campId]?.support ?? 0) }
</script>

<template>
  <section ref="root" class="stage" aria-label="星图">
    <canvas v-show="!failed3d" ref="canvas" class="scene" />

    <div v-for="l in labels" :key="l.text" class="plabel" :style="{ left: l.x + 'px', top: l.y + 'px' }">
      <span class="pname" :style="{ color: l.color }">{{ l.text }}</span>
      <span class="mono dim">{{ l.sub }}</span>
    </div>
    <div v-for="tk in ticks" :key="tk.year" class="tick mono" :style="{ left: tk.x + 'px', top: tk.y + 'px' }">{{ tk.year }}</div>

    <!-- HUD 准星：框住这一拍讲的东西 -->
    <div v-if="reticle" :key="reticle.kind + reticle.i" class="reticle"
         :style="{ left: reticle.x + 'px', top: reticle.y + 'px', width: reticle.r * 2 + 'px', height: reticle.r * 2 + 'px', '--c': reticleText.color }">
      <i class="c tl" /><i class="c tr" /><i class="c bl" /><i class="c br" />
      <div class="rtag">
        <TypeText class="rname" :text="reticleText.name" :cps="30" />
        <span class="mono dim">{{ reticleText.sub }} · x{{ Math.round(reticle.x) }} y{{ Math.round(reticle.y) }}</span>
      </div>
    </div>

    <div v-if="hover" class="hcard" :style="{ left: hover.x + 16 + 'px', top: hover.y + 'px' }">
      <div class="mono dim">{{ hover.answer.author || '匿名用户' }} · {{ year(hover.answer.created_at) }} · {{ hover.answer.votes }} 赞同</div>
      <p>{{ hover.answer.excerpt.slice(0, 120) }}…</p>
      <div class="mono dim">click → 看这条回答</div>
    </div>

    <div v-if="slide" :key="idx" class="copy">
      <div class="mono lbl"><span class="num">{{ String(idx + 1).padStart(2, '0') }}</span><TypeText :text="slide.label" :cps="24" /></div>
      <h2 :class="{ long: slide.title.length > 34 }"><TypeText :text="slide.title" :cps="26" :max-ms="1800" :delay="200" /></h2>

      <div v-if="slide.body === 'meta'" class="meta">
        <div class="it" :class="at(1)"><b><TypeText :text="String(t.summary.answer_count)" :run="on(1)" :cps="6" /></b><span class="mono dim">answers</span></div>
        <div class="it" :class="at(1)"><b><TypeText :text="String(t.camps.length)" :run="on(1)" :cps="6" :delay="150" /></b><span class="mono dim">planets</span></div>
        <div class="it" :class="at(2)"><b><TypeText :text="String(t.summary.consensus_count)" :run="on(2)" :cps="6" /></b><span class="mono dim">common ground</span></div>
        <div class="it" :class="at(2)"><b><TypeText :text="String(t.summary.crux_count)" :run="on(2)" :cps="6" :delay="150" /></b><span class="mono dim">fault lines</span></div>
      </div>

      <div v-else-if="slide.body === 'planets'" class="rows">
        <div v-for="(c, i) in shownCamps" :key="c.id" class="row it" :class="at(i + 1)">
          <i class="dot" :style="{ background: CAMP_COLORS[i % 4] }" />
          <div>
            <div class="rname"><TypeText :text="c.label" :run="on(i + 1)" :cps="16" /> <span class="mono dim">{{ c.size }} · {{ pct(c.share) }}%</span></div>
            <div class="rsub"><TypeText :text="c.signature.slice(0, 2).map(id => prop(id)?.text ?? id).join('；')" :run="on(i + 1)" :cps="60" :delay="250" /></div>
          </div>
        </div>
        <p v-if="!t.camps.length" class="lede it" :class="at(1)"><TypeText text="回答之间的立场没有形成稳定的分组，下面的详情按命题逐条列出。" :run="on(1)" :cps="50" /></p>
      </div>

      <div v-else-if="slide.body === 'consensus' && consensusProp" class="rows">
        <div v-for="(c, i) in shownCamps" :key="c.id" class="row bar-row it" :class="at(i + 1)">
          <span class="rname" :style="{ color: CAMP_COLORS[i % 4] }">{{ c.label }}</span>
          <span class="meter"><span :style="{ width: (on(i + 1) ? campRate(c.id) : 0) + '%' }" /></span>
          <span class="mono">{{ campRate(c.id) }}% 认同 · {{ consensusProp.by_camp[c.id]?.stated ?? 0 }} 人表态</span>
        </div>
      </div>

      <div v-else-if="slide.body === 'crux' && crux" class="sides">
        <div v-for="(sd, j) in crux.sides" :key="sd.camp" class="side it" :class="[sd.stance, at(j + 1)]">
          <div class="mono">{{ sd.stance === 'support' ? '认同' : '不认同' }} · <span :style="{ color: CAMP_COLORS[campIdx(sd.camp) % 4] }">{{ t.camps[campIdx(sd.camp)]?.label }}</span></div>
          <p v-if="sd.argument"><TypeText :text="sd.argument" :run="on(j + 1)" :cps="70" :max-ms="2200" :delay="200" /></p>
        </div>
        <div class="mono dim note it" :class="at(crux.sides.length + 1)"><TypeText :text="KIND_NOTE[crux.kind] ?? ''" :run="on(crux.sides.length + 1)" :cps="30" /></div>
      </div>

      <p v-else-if="slide.body === 'time'" class="lede it" :class="at(1)">
        <TypeText :text="`每颗星按回答发出的年份排开。${t.camps.length >= 2 ? `上面一行是「${t.camps[0].label}」，下面一行是「${t.camps[1].label}」，` : ''}中间是没归入阵营的回答。悬停可以看原话。`" :run="on(1)" :cps="60" />
      </p>

      <div v-else-if="slide.body === 'explore'" class="explore">
        <p class="lede"><TypeText text="拖动旋转 · 悬停看回答 · 点一颗星看它的原话。全部共识、分歧和这些年的变化在下面。" :cps="60" :delay="500" /></p>
        <button class="btn ghost" @click="emit('details')">往下看详情 ↓</button>
      </div>
    </div>

    <p v-if="failed3d" class="no3d mono dim">这台设备画不了星图，往下看文字版。</p>

    <!-- 刘看山缩在右下角；他的话放进底部字幕，不用气泡挡星图 -->
    <div class="comms" aria-live="polite">
      <span class="mono who"><i />kanshan</span>
      <TypeText :key="line" class="say" :text="line" :cps="22" />
    </div>
    <div class="buddy-slot"><KanshanBuddy ref="buddy" :width="120" :height="148" :show-bubble="false" /></div>

    <nav class="segs" aria-label="翻页">
      <button v-for="(s, i) in slides" :key="s.label" class="seg" :class="{ on: i === idx, past: i < idx }"
              :style="{ '--p': i === idx ? (beat + 1) / s.beats.length : i < idx ? 1 : 0 }" @click="goTo(i)">
        <span class="mono">{{ s.label }}</span>
        <span class="pips"><i v-for="(_, k) in s.beats" :key="k" :class="{ lit: i < idx || (i === idx && k <= beat) }" /></span>
      </button>
      <div class="ctrl">
        <button class="mono" :disabled="idx <= 0 && beat <= 0" aria-label="上一步" @click="prev">←</button>
        <button class="mono play" @click="togglePlay">{{ playing ? 'pause' : 'play' }}</button>
        <span class="mono">{{ String(idx + 1).padStart(2, '0') }} / {{ String(slides.length).padStart(2, '0') }}</span>
        <button class="mono" :disabled="idx >= slides.length - 1" aria-label="下一步" @click="next">→</button>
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
  position: absolute; left: 0; top: 0; bottom: 56px; width: min(520px, 40vw); padding: clamp(28px, 6vh, 56px) 40px 32px;
  border-right: 1px solid var(--line); background: linear-gradient(90deg, rgba(10, 12, 16, .92) 70%, rgba(10, 12, 16, .4));
  display: flex; flex-direction: column; gap: clamp(14px, 2.4vh, 22px); z-index: 2; overflow: hidden;
}
.lbl { color: var(--ink-3); }
.lbl .num { color: var(--ink); margin-right: 10px; }
h2 { font-size: clamp(26px, 2.7vw, 40px); line-height: 1.28; font-weight: 420; margin: 0; }
h2.long { font-size: clamp(22px, 2.1vw, 31px); }
.lede { color: var(--ink-2); font-size: 15px; line-height: 1.8; margin: 0; }

/* 逐拍：没到的藏着；正在讲的亮，左侧一条亮线；讲过的淡下去 */
.it { position: relative; transition: opacity .6s, transform .7s cubic-bezier(.16, 1, .3, 1), filter .6s; }
.it.hid { opacity: 0; transform: translateY(10px); filter: blur(4px); }
.it.past { opacity: .42; }
.it.cur::after { content: ""; position: absolute; left: -40px; top: 12px; bottom: 12px; width: 2px; background: var(--ink); box-shadow: 0 0 10px var(--ink);
  animation: grow .5s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes grow { from { transform: scaleY(0); } }

.meta { display: grid; grid-template-columns: repeat(2, 1fr); border-top: 1px solid var(--line); }
.meta > div { padding: 12px 0; border-bottom: 1px solid var(--line); display: flex; flex-direction: column; gap: 2px; }
.meta .it.cur::after { display: none; }
.meta b { font: 500 clamp(26px, 2.4vw, 32px) var(--mono); font-variant-numeric: tabular-nums; }
.rows { display: flex; flex-direction: column; border-top: 1px solid var(--line); }
.row { display: flex; gap: 14px; padding: 13px 0; border-bottom: 1px solid var(--line); align-items: flex-start; }
.dot { width: 9px; height: 9px; border-radius: 50%; margin-top: 8px; flex: none; }
.cur .dot { box-shadow: 0 0 0 4px rgba(255, 255, 255, .08), 0 0 12px currentColor; }
.rname { font-size: 16px; font-weight: 500; }
.rsub { color: var(--ink-2); font-size: 13px; line-height: 1.7; margin-top: 4px; }
.bar-row { align-items: center; }
.bar-row .rname { width: 7em; flex: none; font-size: 14px; }
.meter { flex: 1; height: 2px; background: var(--line); position: relative; }
.meter span { position: absolute; left: 0; top: 0; bottom: 0; background: var(--ink); transition: width 1.2s cubic-bezier(.2, .7, .2, 1) .2s; }
.sides { display: flex; flex-direction: column; border-top: 1px solid var(--line); }
.side { padding: 12px 0 12px 14px; border-bottom: 1px solid var(--line); border-left: 2px solid; }
.side.support { border-left-color: var(--sup); }
.side.oppose { border-left-color: var(--opp); }
.side.it.cur::after { display: none; }
.side.cur.support { background: linear-gradient(90deg, rgba(63, 185, 80, .08), transparent); }
.side.cur.oppose { background: linear-gradient(90deg, rgba(248, 81, 73, .08), transparent); }
.side p { margin: 6px 0 0; font-size: 14px; line-height: 1.75; color: var(--ink-2); display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
.note { padding-top: 10px; }
.note.it.cur::after { display: none; }
.explore { display: flex; flex-direction: column; gap: 18px; align-items: flex-start; }

.plabel { white-space: nowrap; position: absolute; transform: translate(-50%, -100%); display: flex; flex-direction: column; align-items: center; gap: 2px; pointer-events: none; z-index: 1;
  animation: fadein .6s both; }
@keyframes fadein { from { opacity: 0; } }
.pname { font-size: 15px; font-weight: 500; letter-spacing: .06em; }
.tick { position: absolute; transform: translate(-50%, 0); color: var(--ink-3); pointer-events: none; }

.reticle { position: absolute; transform: translate(-50%, -50%); pointer-events: none; z-index: 1; animation: lock .7s cubic-bezier(.16, 1, .3, 1) both;
  transition: left .12s linear, top .12s linear, width .3s, height .3s; }
@keyframes lock { from { opacity: 0; scale: 1.6; } 60% { opacity: 1; } }
.reticle .c { position: absolute; width: 14px; height: 14px; border: 0 solid var(--c); opacity: .85; }
.reticle .tl { left: 0; top: 0; border-width: 1px 0 0 1px; } .reticle .tr { right: 0; top: 0; border-width: 1px 1px 0 0; }
.reticle .bl { left: 0; bottom: 0; border-width: 0 0 1px 1px; } .reticle .br { right: 0; bottom: 0; border-width: 0 1px 1px 0; }
.rtag { position: absolute; left: 0; bottom: calc(100% + 8px); display: flex; flex-direction: column; gap: 1px; white-space: nowrap; }
.rtag .rname { color: var(--c); font-size: 15px; letter-spacing: .04em; }

.hcard {
  position: absolute; width: 300px; transform: translateY(-50%); z-index: 4; pointer-events: none;
  background: rgba(17, 21, 28, .92); border: 1px solid var(--line); border-radius: 4px; padding: 12px 14px; backdrop-filter: blur(6px);
}
.hcard p { font-size: 13px; line-height: 1.7; margin: 6px 0; color: var(--ink-2); }
.no3d { position: absolute; right: 40px; top: 50%; }

/* 底部通讯字幕 */
.comms { position: absolute; left: min(520px, 40vw); right: 150px; bottom: 76px; z-index: 3; display: flex; justify-content: center; align-items: baseline; gap: 12px;
  pointer-events: none; padding: 0 24px; }
.comms .who { color: var(--ink-3); display: inline-flex; align-items: center; gap: 6px; flex: none; }
.comms .who i { width: 6px; height: 6px; border-radius: 50%; background: var(--sup); box-shadow: 0 0 6px var(--sup); animation: blink 1.4s ease-in-out infinite; }
@keyframes blink { 50% { opacity: .3; } }
.comms .say { font-size: 15px; color: var(--ink); text-shadow: 0 1px 12px #0a0c10, 0 0 2px #0a0c10; }
.buddy-slot { position: absolute; right: 14px; bottom: 60px; z-index: 5; }

.segs { position: absolute; left: 0; right: 0; bottom: 0; height: 56px; display: flex; border-top: 1px solid var(--line); background: var(--paper); z-index: 3; }
.seg { all: unset; cursor: pointer; flex: 1; border-right: 1px solid var(--line); padding: 0 16px; position: relative; color: var(--ink-3);
  display: flex; align-items: center; justify-content: space-between; gap: 8px; min-width: 0; }
.seg::before { content: ""; position: absolute; left: 0; top: -1px; height: 2px; width: 100%; transform-origin: 0 50%; transform: scaleX(var(--p));
  background: var(--ink); transition: transform .8s cubic-bezier(.2, .7, .2, 1); }
.seg.past::before { background: rgba(240, 246, 252, .35); }
.seg.on, .seg:hover { color: var(--ink); }
.pips { display: flex; gap: 4px; }
.pips i { width: 4px; height: 4px; border-radius: 50%; background: var(--line); transition: background .4s; }
.pips i.lit { background: currentColor; }
.ctrl { display: flex; align-items: center; gap: 16px; padding: 0 22px; }
.ctrl button { all: unset; cursor: pointer; color: var(--ink-2); font: 12px var(--mono); }
.ctrl button:hover { color: var(--ink); }
.ctrl button:disabled { opacity: .3; cursor: default; }
.ctrl .play { width: 3.5em; text-align: center; }

@media (max-width: 1100px) { .pips { display: none; } }
@media (max-width: 760px) {
  .stage { min-height: 600px; }
  .copy { width: 100%; top: auto; max-height: 60%; padding: 18px 16px 16px; border-right: 0; gap: 10px;
    background: linear-gradient(0deg, rgba(10, 12, 16, .96) 82%, transparent); }
  .it.cur::after { left: -16px; }
  h2, h2.long { font-size: 21px; }
  .meta b { font-size: 22px; }
  .seg .mono { display: none; }
  .seg { padding: 0; }
  .ctrl { gap: 12px; padding: 0 12px; }
  .buddy-slot, .hcard, .comms { display: none; }
}
</style>
