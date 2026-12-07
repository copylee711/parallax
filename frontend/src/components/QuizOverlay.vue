<script setup lang="ts">
// 你站哪边（规格 03 §6）：对几条分歧命题表态，看自己落在星图哪一边、和哪派最接近，再给两条"最值得读的另一面"。
// 算分在后端（只比对已算好的结果）；分享卡在浏览器里用 Canvas 画，不经服务器，不含任何个人信息。
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import type { QuizPick, QuizResult, Topic } from '../api'
import { api, ApiError } from '../api'
import { BRAND } from '../brand'
import { CAMP_RGB, drawStars, layoutStars } from '../lib/miniStars'
import { quizQuestions } from '../lib/quiz'

const props = defineProps<{ topic: Topic }>()
const emit = defineEmits<{ close: []; answer: [id: string] }>()

const qs = computed(() => quizQuestions(props.topic))
const props_ = computed(() => Object.fromEntries(props.topic.propositions.map(p => [p.id, p])))
const step = ref(0)
const picks = reactive<Record<string, QuizPick>>({})
const result = ref<QuizResult | null>(null)
const busy = ref(false)
const error = ref('')
const canvas = ref<HTMLCanvasElement>()
const stars = layoutStars(props.topic)
const campIdx = computed(() => new Map(props.topic.camps.map((c, i) => [c.id, i])))

/** 你的星：画在与你同向的回答的重心；没有同向的就放在中间 */
const you = computed(() => {
  if (!result.value) return null
  const set = new Set(result.value.agreeing)
  const mine = stars.filter(s => set.has(s.id))
  if (!mine.length) return { x: 0, y: 0, z: 0 }
  const n = mine.length
  return { x: mine.reduce((a, s) => a + s.x, 0) / n, y: mine.reduce((a, s) => a + s.y, 0) / n - 0.6, z: mine.reduce((a, s) => a + s.z, 0) / n }
})
const closest = computed(() => props.topic.camps.find(c => c.id === result.value?.camp) ?? null)
const pct = computed(() => (result.value?.agree_with != null ? Math.round(result.value.agree_with * 100) : null))
const campColor = (id: string | null) => (id && campIdx.value.has(id) ? `rgb(${CAMP_RGB[campIdx.value.get(id)! % 4]})` : 'var(--ink-3)')

async function pick(v: QuizPick) {
  picks[qs.value[step.value]] = v
  if (step.value < qs.value.length - 1) { step.value++; return }
  await submit()
}
async function submit() {
  const stated = Object.values(picks).filter(v => v !== 'unsure').length
  if (!stated) { error.value = '至少要对一条说法表个态，才比得出来。'; step.value = 0; return }
  busy.value = true; error.value = ''
  try {
    result.value = await api.quiz(props.topic.id, { ...picks })
    await nextTick()
    drawMap()
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '没算出来，稍后再试。'
  } finally {
    busy.value = false
  }
}
function again() { result.value = null; step.value = 0; for (const k of Object.keys(picks)) delete picks[k] }

function drawMap() {
  const c = canvas.value
  if (!c) return
  const w = c.clientWidth, h = c.clientHeight, dpr = Math.min(devicePixelRatio, 2)
  c.width = w * dpr; c.height = h * dpr
  const g = c.getContext('2d')!
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  drawStars(g, stars, { cx: w / 2, cy: h / 2, unit: w / 12, angle: 0.25, you: you.value })
}

// ---- 分享卡：1080×1350 PNG
function wrap(g: CanvasRenderingContext2D, text: string, maxW: number) {
  const lines: string[] = []
  let cur = ''
  for (const ch of text) {
    if (g.measureText(cur + ch).width > maxW && cur) { lines.push(cur); cur = ch } else cur += ch
  }
  if (cur) lines.push(cur)
  return lines
}
function cardBlob(): Promise<Blob | null> {
  const W = 1080, H = 1350
  const c = document.createElement('canvas')
  c.width = W; c.height = H
  const g = c.getContext('2d')!
  const font = getComputedStyle(document.body).fontFamily
  const bg = g.createLinearGradient(0, 0, 0, H)
  bg.addColorStop(0, '#0b1020'); bg.addColorStop(1, '#05070d')
  g.fillStyle = bg; g.fillRect(0, 0, W, H)
  // 背景星点（固定种子，每次一样）
  let seed = 7
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647)
  for (let i = 0; i < 160; i++) { g.fillStyle = `rgba(255,255,255,${0.1 + rnd() * 0.35})`; g.beginPath(); g.arc(rnd() * W, rnd() * H, rnd() * 1.6, 0, 7); g.fill() }

  g.fillStyle = 'rgba(230,237,243,.55)'; g.font = `500 30px ${font}`
  g.fillText('你站哪边', 80, 120)
  g.fillStyle = '#e6edf3'; g.font = `500 54px ${font}`
  const title = wrap(g, props.topic.question, W - 160).slice(0, 3)
  title.forEach((l, i) => g.fillText(l, 80, 200 + i * 72))
  const top = 200 + title.length * 72 + 10

  drawStars(g, stars, { cx: W / 2, cy: top + 300, unit: W / 11, angle: 0.25, scale: 2.2, you: you.value })

  const y0 = top + 640
  if (closest.value) {
    const label = `「${closest.value.label}」`
    let sz = 44
    g.font = `400 ${sz}px ${font}`
    const totalW = () => g.measureText('我和').width + g.measureText(label).width + g.measureText('最接近').width
    while (sz > 28 && totalW() > W - 160) { sz -= 2; g.font = `400 ${sz}px ${font}` }
    g.fillStyle = '#e6edf3'; g.font = `400 ${sz}px ${font}`
    g.fillText('我和', 80, y0)
    const lw = g.measureText('我和').width
    g.fillStyle = `rgb(${CAMP_RGB[campIdx.value.get(closest.value.id)! % 4]})`
    g.font = `600 ${sz}px ${font}`
    g.fillText(label, 80 + lw, y0)
    const lw2 = g.measureText(label).width
    g.fillStyle = '#e6edf3'; g.font = `400 ${sz}px ${font}`
    g.fillText('最接近', 80 + lw + lw2, y0)
  } else {
    g.fillStyle = '#e6edf3'; g.font = `400 40px ${font}`
    g.fillText('我在星图里找到了自己的坐标', 80, y0)
  }
  if (pct.value != null) {
    g.fillStyle = 'rgba(230,237,243,.7)'; g.font = `400 34px ${font}`
    g.fillText(`${pct.value}% 的回答与我同向（比对了 ${result.value!.compared} 个知乎回答）`, 80, y0 + 64)
  }
  g.strokeStyle = 'rgba(230,237,243,.15)'; g.beginPath(); g.moveTo(80, H - 150); g.lineTo(W - 80, H - 150); g.stroke()
  g.fillStyle = '#e6edf3'; g.font = `500 40px ${font}`
  g.fillText(BRAND, 80, H - 86)
  g.fillStyle = 'rgba(230,237,243,.55)'; g.font = `400 28px ${font}`
  g.fillText('把知乎上的争论画成星图 · parallax.copylee.cn', 80, H - 44)
  return new Promise(res => c.toBlob(res, 'image/png'))
}
const sharing = ref('')
async function saveCard() {
  const blob = await cardBlob()
  if (!blob) return
  const file = new File([blob], `parallax-${props.topic.id}.png`, { type: 'image/png' })
  if (navigator.canShare?.({ files: [file] })) {
    try { await navigator.share({ files: [file], title: props.topic.question }); return } catch { /* 用户取消时退回下载 */ }
  }
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = file.name; a.click()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
  sharing.value = '已保存分享卡'
  setTimeout(() => (sharing.value = ''), 1800)
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') { emit('close'); return }
  if (result.value || busy.value) return
  if (e.key === '1') pick('support')
  else if (e.key === '2') pick('oppose')
  else if (e.key === '3') pick('unsure')
  else if ((e.key === 'ArrowLeft' || e.key === 'Backspace') && step.value > 0) step.value--
}
onMounted(() => addEventListener('keydown', onKey))
onBeforeUnmount(() => removeEventListener('keydown', onKey))
</script>

<template>
  <div class="quiz" role="dialog" aria-label="你站哪边">
    <button type="button" class="x mono" aria-label="关闭" @click="emit('close')"><span class="esc">esc </span>✕</button>

    <section v-if="!result" class="ask">
      <div class="label">which side · 你站哪边</div>
      <div class="dots" aria-hidden="true"><i v-for="(_, i) in qs" :key="i" :class="{ on: i <= step }" /></div>
      <p class="mono n">{{ step + 1 }} / {{ qs.length }}</p>
      <h2 :key="step" class="prop">{{ props_[qs[step]]?.text }}</h2>
      <div class="opts">
        <button type="button" class="opt s" :class="{ picked: picks[qs[step]] === 'support' }" :disabled="busy" @click="pick('support')">赞同</button>
        <button type="button" class="opt o" :class="{ picked: picks[qs[step]] === 'oppose' }" :disabled="busy" @click="pick('oppose')">不赞同</button>
        <button type="button" class="opt u" :class="{ picked: picks[qs[step]] === 'unsure' }" :disabled="busy" @click="pick('unsure')">说不好</button>
      </div>
      <button v-if="step > 0" type="button" class="back mono" :disabled="busy" @click="step--">← 上一条</button>
      <p v-if="busy" class="mono dim">正在和 {{ topic.summary.answer_count }} 个回答比对…</p>
      <p v-if="error" class="err">{{ error }}</p>
    </section>

    <section v-else class="res">
      <div class="label">which side · 你站哪边</div>
      <div class="grid">
        <canvas ref="canvas" class="map" aria-label="你在星图上的位置" />
        <div>
          <h2 v-if="closest">和你看法最接近的是<b :style="{ color: campColor(closest.id) }">「{{ closest.label }}」</b></h2>
          <h2 v-else>你答的几条，这张图里还没人表过态</h2>
          <p v-if="pct != null" class="pct">{{ pct }}% 的回答与你同向<span class="dim">（比对了 {{ result.compared }} 个表过态的回答）</span></p>
          <ul class="camps">
            <li v-for="c in result.camps" :key="c.id">
              <span class="nm" :style="{ color: campColor(c.id) }">{{ c.label }}</span>
              <span class="track"><i :style="{ width: (c.closeness ?? 0) * 100 + '%', background: campColor(c.id) }" /></span>
              <span class="mono v">{{ c.closeness == null ? '—' : Math.round(c.closeness * 100) + '%' }}</span>
            </li>
          </ul>
          <div v-if="result.read_next.length" class="other">
            <div class="label">最值得你读的另一面</div>
            <button v-for="a in result.read_next" :key="a.id" type="button" class="ans" :style="{ '--c': campColor(a.camp) }" @click="emit('answer', a.id); emit('close')">
              <span class="mono who">{{ a.author || '匿名用户' }} · {{ a.votes }} 赞</span>
              <span class="ex">{{ a.excerpt.slice(0, 90) }}{{ a.excerpt.length > 90 ? '…' : '' }}</span>
            </button>
          </div>
          <div class="acts">
            <button type="button" class="btn" @click="saveCard">保存分享卡</button>
            <button type="button" class="btn ghost" @click="again">再做一次</button>
            <span v-if="sharing" class="mono dim">{{ sharing }}</span>
          </div>
          <p class="mono dim foot">分享卡在你的浏览器里生成，只有议题、你的位置和产品名，不含任何个人信息。</p>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.quiz { position: fixed; inset: 0; z-index: 60; display: grid; place-items: center; padding: 60px 24px 24px; overflow-y: auto;
  background: radial-gradient(120% 90% at 50% 0%, rgba(var(--camp-a-rgb), .1), transparent 60%), rgba(var(--bg), .97); animation: q-in .4s ease-out both; }
@keyframes q-in { from { opacity: 0; } }
.x { all: unset; cursor: pointer; position: fixed; top: 16px; right: 18px; font-size: 11px; color: var(--ink-3); }
.x:hover { color: var(--ink); }
.ask { width: min(720px, 100%); text-align: center; }
.dots { display: flex; justify-content: center; gap: 8px; margin: 18px 0 6px; }
.dots i { width: 22px; height: 3px; border-radius: 2px; background: rgba(var(--hi), .14); transition: background .3s; }
.dots i.on { background: var(--camp-a); }
.n { color: var(--ink-3); font-size: 11px; }
.prop { font-size: clamp(22px, 3vw, 32px); font-weight: 420; line-height: 1.5; margin: 18px 0 34px; min-height: 3em; animation: p-in .5s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes p-in { from { opacity: 0; transform: translateY(12px); } }
.opts { display: flex; justify-content: center; gap: 12px; flex-wrap: wrap; }
.opt { min-width: 120px; padding: 12px 20px; border-radius: 24px; cursor: pointer; font: inherit; font-size: 15px; color: var(--ink);
  background: rgba(var(--hi), .04); border: 1px solid var(--line); transition: border-color .2s, background .2s, transform .2s; }
.opt:hover:not(:disabled) { transform: translateY(-2px); }
.opt.s:hover, .opt.s.picked { border-color: var(--sup); background: rgba(var(--sup-rgb), .14); }
.opt.o:hover, .opt.o.picked { border-color: var(--opp); background: color-mix(in srgb, var(--opp) 14%, transparent); }
.opt.u:hover, .opt.u.picked { border-color: var(--ink-3); background: rgba(var(--hi), .08); }
.back { all: unset; cursor: pointer; display: inline-block; margin-top: 22px; font-size: 12px; color: var(--ink-3); }
.back:hover { color: var(--ink); }
.dim { color: var(--ink-3); }
.err { color: var(--opp); }
.res { width: min(1040px, 100%); }
.grid { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); gap: 36px; align-items: center; margin-top: 14px; }
.map { width: 100%; aspect-ratio: 4 / 3; display: block; border-radius: 12px; background: radial-gradient(closest-side, rgba(var(--hi), .04), transparent); }
.res h2 { font-size: clamp(22px, 2.6vw, 30px); font-weight: 420; margin: 0 0 8px; }
.res h2 b { font-weight: 500; }
.pct { margin: 0 0 18px; font-size: 16px; color: var(--ink); }
.pct .dim { font-size: 13px; margin-left: 6px; }
.camps { list-style: none; margin: 0 0 22px; padding: 0; }
.camps li { display: grid; grid-template-columns: minmax(70px, 140px) 1fr 44px; gap: 12px; align-items: center; padding: 4px 0; font-size: 14px; }
.camps .nm { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.camps .track { height: 5px; border-radius: 3px; background: rgba(var(--hi), .07); overflow: hidden; }
.camps .track i { display: block; height: 100%; border-radius: 3px; animation: grow .9s cubic-bezier(.16, 1, .3, 1) both; transform-origin: left; }
@keyframes grow { from { transform: scaleX(0); } }
.camps .v { color: var(--ink-3); font-size: 11px; text-align: right; }
.other { margin-bottom: 20px; }
.ans { all: unset; box-sizing: border-box; cursor: pointer; display: flex; flex-direction: column; gap: 4px; width: 100%; margin-top: 8px; padding: 10px 14px;
  border-left: 2px solid var(--c); border-radius: 4px 10px 10px 4px; background: rgba(var(--hi), .04); transition: background .2s; }
.ans:hover { background: rgba(var(--hi), .08); }
.ans .who { font-size: 11px; color: var(--ink-3); }
.ans .ex { font-size: 14px; color: var(--ink-2); line-height: 1.6; }
.acts { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.btn.ghost { background: transparent; border: 1px solid var(--line); color: var(--ink-2); }
.foot { font-size: 10.5px; margin-top: 12px; }
@media (max-width: 760px) { .grid { grid-template-columns: 1fr; gap: 18px; } .esc { display: none; } }
@media (prefers-reduced-motion: reduce) { .quiz, .prop, .camps .track i { animation: none; } }
</style>
