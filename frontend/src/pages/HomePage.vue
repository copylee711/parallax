<script setup lang="ts">
// 首页（规格 05）：星空主视觉 + 输入框 + 3D 刘看山，怎么做的，今日热榜，星光到站（精选）。
// 每个动作都有动画（05 §7）：进场逐层浮现；鼠标移动时文字按远近错开（视差）；往下滚时主视觉慢慢退远；
// 聚焦输入框时星被吸过来、刘看山举起望远镜；打字迸火花；起航时全屏跃迁再换页。
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref } from 'vue'
import type { TopicItem } from '../api'
import { api, ApiError } from '../api'
import { BRAND, SUBLINE, TAGLINE } from '../brand'
import TopicCard from '../components/TopicCard.vue'
import { skyFocus, skyPulse, skyWarp } from '../lib/sky'
import { go } from '../router'

const KanshanBuddy = defineAsyncComponent(() => import('../components/KanshanBuddy.vue'))

const EXAMPLES = ['程序员35岁危机是真的吗', '年轻人应该买房还是租房', '考公务员和进大厂哪个更值得']

const q = ref('')
const busy = ref(false)
const err = ref('')
const accepting = ref(true)
const hot = ref<{ date: string | null; items: TopicItem[] } | null>(null)
const curated = ref<TopicItem[]>([])
const hero = ref<HTMLElement>()
const form = ref<HTMLFormElement>()
const input = ref<HTMLInputElement>()
type Mood = 'idle' | 'wave' | 'point' | 'look' | 'sleep'
const buddy = ref<{ say: (t: string, m?: Mood, ms?: number) => void; mood: (m: Mood) => void }>()
const launching = ref(false)
const letters = BRAND.split('')
let greetedFocus = false
let measure: CanvasRenderingContext2D | null = null

function onPointer(e: PointerEvent) {
  const el = hero.value
  if (!el) return
  el.style.setProperty('--px', (e.clientX / innerWidth - 0.5).toFixed(3))
  el.style.setProperty('--py', (e.clientY / innerHeight - 0.5).toFixed(3))
}
function onScroll() {
  hero.value?.style.setProperty('--sc', Math.min(1, scrollY / 700).toFixed(3))
}
function onFocus() {
  skyFocus(form.value ?? null)
  buddy.value?.mood('look')
  if (!greetedFocus) { greetedFocus = true; buddy.value?.say('在找哪片星空？我举着望远镜等你。', 'look', 3600) }
}
function onBlur() {
  skyFocus(null)
  if (!launching.value) buddy.value?.mood('idle')
}
/** 打字时在光标处迸几颗火花 */
function onType() {
  const el = input.value
  if (!el) return
  measure ??= document.createElement('canvas').getContext('2d')
  if (!measure) return
  const cs = getComputedStyle(el)
  measure.font = `${cs.fontSize} ${cs.fontFamily}`
  const r = el.getBoundingClientRect()
  const w = measure.measureText(el.value.slice(0, el.selectionStart ?? el.value.length)).width
  skyPulse(r.left + parseFloat(cs.paddingLeft) + Math.min(w, r.width - 30), r.top + r.height / 2, 3)
}

const today = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10)
const hotDateNote = computed(() => (hot.value?.date && hot.value.date !== today ? `${hot.value.date} 的热榜` : ''))

onMounted(async () => {
  addEventListener('pointermove', onPointer, { passive: true })
  addEventListener('scroll', onScroll, { passive: true })
  document.title = `${BRAND} · 把知乎上的争论画成星图`
  api.status().then(s => { accepting.value = s.accepting }).catch(() => {})
  api.hot().then(h => { hot.value = h }).catch(() => { hot.value = { date: null, items: [] } })
  api.curated().then(c => { curated.value = c.items }).catch(() => {})
})
onBeforeUnmount(() => {
  removeEventListener('pointermove', onPointer)
  removeEventListener('scroll', onScroll)
  skyFocus(null)
})

async function submit(question = q.value) {
  const text = question.trim()
  err.value = ''
  if (text.length < 2 || text.length > 60) { err.value = '问题写 2 到 60 个字。'; return }
  busy.value = true
  launching.value = true
  skyWarp()
  buddy.value?.say('系好安全带，起航！', 'wave', 2000)
  try {
    // 跃迁至少演 0.7 秒再换页；新页面接着在同一片星空里减速
    const [r] = await Promise.all([api.submit(text), new Promise(res => setTimeout(res, 700))])
    go(`/t/${r.topic_id}`)
  } catch (e) {
    err.value = e instanceof ApiError ? e.message : '提交失败，请稍后再试。'
    launching.value = false
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section ref="hero" class="hero" :class="{ launching }">
    <div class="inner">
      <div class="copy">
        <div class="label rise d1">parallax · /ˈpærəlæks/ · 视差</div>
        <h1 class="title" :aria-label="BRAND">
          <span v-for="(ch, i) in letters" :key="i" class="ch" :style="{ '--i': i }" aria-hidden="true">{{ ch }}</span>
        </h1>
        <p class="tag rise d2">{{ TAGLINE }}</p>
        <p class="sub rise d3">{{ SUBLINE }}</p>
        <form ref="form" class="ask rise d4" @submit.prevent="submit()">
          <div class="field">
            <svg class="scope" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="5" /><path d="M11 11l3.5 3.5" /></svg>
            <input ref="input" v-model="q" :disabled="!accepting || busy" maxlength="60" placeholder="问一个知乎上的问题：争论、口碑、攻略都行"
                   aria-label="输入一个知乎上的问题" @focus="onFocus" @blur="onBlur" @input="onType" />
            <span class="scan" aria-hidden="true" />
          </div>
          <button class="btn go" :disabled="!accepting || busy">
            <span>{{ busy ? '正在起航' : '起航' }}</span>
            <svg class="ship" width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 13L13 3M6 3h7v7" /></svg>
          </button>
        </form>
        <p v-if="!accepting" class="warn">今天的分析额度用完了，先看看这些已经画好的。</p>
        <p v-else-if="err" class="warn" role="alert">{{ err }}</p>
        <div class="examples rise d5">
          <span class="label">try</span>
          <button v-for="e in EXAMPLES" :key="e" class="chip" :disabled="busy" @click="submit(e)">{{ e }}</button>
        </div>
      </div>
      <div class="buddy rise d3">
        <KanshanBuddy ref="buddy" :width="260" :height="320" greet="嗨，我是刘看山。给我一个问题，我把知乎上的回答画成星图。" />
      </div>
    </div>
    <div class="cue" aria-hidden="true"><span class="label">scroll</span><i /></div>
  </section>

  <section class="how">
    <div v-reveal class="step"><span class="label">01 · search</span><b>读回答</b><p>按不同问法、不同年份，在知乎上检索几十个相关回答。每个回答是一颗星。</p></div>
    <div v-reveal="120" class="step"><span class="label">02 · judge</span><b>判立场</b><p>把回答里的观点合并成十几条说法，两位判官各自判断每个回答认不认同。</p></div>
    <div v-reveal="240" class="step"><span class="label">03 · map</span><b>画星图</b><p>同一种看法聚成一颗行星。两边都认的是光桥，真正吵的是断层。</p></div>
  </section>

  <div class="wrap">
    <section v-if="hot === null || hot.items.length" class="list">
      <h2 v-reveal class="section-title" data-label="hot-today">今日热榜 <small>{{ hotDateNote || '每天从知乎热榜挑题，按题型提前画好：争论画成两颗星球，口碑画成绕着作品的卫星' }}</small></h2>
      <div v-if="hot" class="grid">
        <TopicCard v-for="(it, i) in hot.items" :key="it.topic_id" v-reveal="(i % 3) * 90" :item="it" />
      </div>
      <div v-else class="grid"><div v-for="i in 6" :key="i" class="skel" /></div>
    </section>

    <section v-if="curated.length" class="list">
      <h2 v-reveal class="section-title" data-label="starlight-arrives">星光到站 <small>几年前发出的判断，今天才抵达：应验了吗</small></h2>
      <div class="grid">
        <TopicCard v-for="(it, i) in curated" :key="it.topic_id" v-reveal="(i % 3) * 90" :item="it" />
      </div>
    </section>
  </div>
</template>

<style scoped>
.hero { --px: 0; --py: 0; --sc: 0; position: relative; min-height: min(calc(100svh - 57px), 820px); border-bottom: 1px solid var(--line); overflow: hidden; }
/* 往下滚：主视觉慢慢退远、变淡 */
.inner { transform: translateY(calc(var(--sc) * 120px)) scale(calc(1 - var(--sc) * .06)); opacity: calc(1 - var(--sc) * .9); transform-origin: 30% 60%; }
.inner { position: relative; z-index: 1; max-width: 1200px; margin: 0 auto; padding: clamp(48px, 12vh, 132px) 24px 56px;
  display: grid; grid-template-columns: 1fr auto; align-items: end; gap: 24px; }
.title { font: 280 clamp(60px, 10vw, 136px)/1 var(--sans); font-stretch: 125%; letter-spacing: -.02em; margin: 14px 0 26px;
  transform: translate(calc(var(--px) * -26px), calc(var(--py) * -16px)); transition: transform .5s cubic-bezier(.2, .7, .2, 1); white-space: nowrap; }
/* 字母逐个从远处飞来，落定后有一道光扫过 */
.ch { display: inline-block; animation: ch-in 1.1s cubic-bezier(.16, 1, .3, 1) both; animation-delay: calc(.15s + var(--i) * 55ms);
  background: linear-gradient(100deg, var(--ink) 40%, #fff 50%, var(--ink) 60%) 100% 0 / 300% 100% no-repeat; -webkit-background-clip: text; background-clip: text; }
.ch { -webkit-text-fill-color: transparent; }
.title:hover .ch { animation: ch-in 1.1s both, sweep 1.2s ease-in-out; animation-delay: 0s, calc(var(--i) * 30ms); }
@keyframes ch-in { from { opacity: 0; transform: translate3d(0, .25em, 0) scale(.6); filter: blur(10px); letter-spacing: .2em; } }
@keyframes sweep { from { background-position: 100% 0; } to { background-position: 0 0; } }
.label.rise { transform: translate(calc(var(--px) * -10px), calc(var(--py) * -6px)); }
.tag { transform: translate(calc(var(--px) * -16px), calc(var(--py) * -10px)); }
.rise { animation: rise .9s cubic-bezier(.16, 1, .3, 1) both; transition: transform .5s cubic-bezier(.2, .7, .2, 1); }
.d1 { animation-delay: .05s; } .d2 { animation-delay: .55s; } .d3 { animation-delay: .7s; } .d4 { animation-delay: .85s; } .d5 { animation-delay: 1s; }
@keyframes rise { from { opacity: 0; translate: 0 18px; filter: blur(6px); } }
.tag { font-size: clamp(18px, 2vw, 24px); font-weight: 420; margin: 0 0 8px; }
.sub { color: var(--ink-2); margin: 0 0 30px; max-width: 34em; }
.ask { display: flex; gap: 10px; max-width: 580px; }
.field { position: relative; flex: 1; min-width: 0; display: flex; }
.ask input {
  flex: 1; min-width: 0; font: 16px var(--sans); padding: 12px 14px 12px 40px; border: 1px solid var(--line); border-radius: 4px;
  background: rgba(10, 12, 16, .7); color: var(--ink); backdrop-filter: blur(4px);
  transition: border-color .3s, box-shadow .4s, background .3s;
}
.ask input:focus { outline: none; border-color: rgba(230, 237, 243, .45); background: rgba(10, 12, 16, .85);
  box-shadow: 0 0 0 4px rgba(230, 237, 243, .05), 0 0 32px rgba(86, 212, 221, .12); }
.scope { position: absolute; left: 14px; top: 50%; translate: 0 -50%; fill: none; stroke: var(--ink-3); stroke-width: 1.3; transition: stroke .3s, transform .5s; pointer-events: none; }
.field:focus-within .scope { stroke: var(--ink); transform: rotate(-20deg) scale(1.08); }
/* 聚焦时底边有一道扫描光来回走 */
.scan { position: absolute; left: 1px; right: 1px; bottom: 0; height: 1px; overflow: hidden; pointer-events: none; opacity: 0; transition: opacity .3s; }
.scan::after { content: ""; position: absolute; top: 0; width: 30%; height: 1px; background: linear-gradient(90deg, transparent, var(--camp-a), transparent);
  animation: scan 2.2s ease-in-out infinite; }
.field:focus-within .scan { opacity: 1; }
@keyframes scan { from { left: -30%; } to { left: 100%; } }
.go { position: relative; overflow: hidden; }
.go .ship { fill: none; stroke: currentColor; stroke-width: 1.6; transition: transform .35s cubic-bezier(.2, .7, .2, 1); }
.go:hover:not(:disabled) .ship { transform: translate(3px, -3px); }
.go::after { content: ""; position: absolute; inset: 0; background: linear-gradient(100deg, transparent 30%, rgba(255, 255, 255, .55) 50%, transparent 70%);
  transform: translateX(-120%); transition: transform .6s; }
.go:hover:not(:disabled)::after { transform: translateX(120%); }
.launching .go .ship { animation: launch .7s cubic-bezier(.5, 0, .9, .4) forwards; }
.launching .go { opacity: 1; }
@keyframes launch { 40% { transform: translate(-2px, 2px); } to { transform: translate(60px, -60px) scale(.4); opacity: 0; } }
.launching .copy > :not(.ask) { transition: opacity .5s, filter .5s; opacity: .25; filter: blur(2px); }
.examples .chip { transition: border-color .2s, color .2s, box-shadow .3s, transform .2s; }
.examples .chip:hover:not(:disabled) { box-shadow: 0 0 18px rgba(230, 237, 243, .12); transform: translateY(-1px); }
.cue { position: absolute; left: 50%; bottom: 18px; translate: -50% 0; display: flex; flex-direction: column; align-items: center; gap: 6px;
  opacity: calc(.8 - var(--sc) * 4); animation: rise 1s 1.6s both; }
.cue i { width: 1px; height: 34px; background: linear-gradient(var(--ink-3), transparent); position: relative; overflow: hidden; }
.cue i::after { content: ""; position: absolute; left: -1px; width: 3px; height: 8px; border-radius: 2px; background: var(--ink); animation: drip 1.8s ease-in-out infinite; }
@keyframes drip { from { top: -8px; } to { top: 34px; } }
.warn { font-size: 13px; color: var(--opp); margin: 8px 0 0; }
.examples { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 18px; font-size: 13px; }
.examples .label { margin-right: 4px; }
.buddy { align-self: end; }

.how { display: grid; grid-template-columns: repeat(3, 1fr); border-bottom: 1px solid var(--line); }
.step { position: relative; padding: 32px 28px 36px; border-right: 1px solid var(--line); display: flex; flex-direction: column; gap: 10px;
  background: radial-gradient(400px circle at var(--mx, 50%) var(--my, -50%), rgba(230, 237, 243, .05), transparent 60%); }
.step::before { content: ""; position: absolute; left: 0; top: -1px; height: 1px; width: 0; background: var(--ink); transition: width .9s .3s cubic-bezier(.16, 1, .3, 1); }
.step.in::before { width: 42px; }
.how { background: rgba(10, 12, 16, .55); backdrop-filter: blur(2px); }
.step:last-child { border-right: 0; }
.step b { font-size: 22px; font-weight: 450; }
.step p { margin: 0; color: var(--ink-2); font-size: 14px; max-width: 26em; }

.list { margin-top: 88px; }
.list:last-child { margin-bottom: 100px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); margin-top: 22px;
  border-top: 1px solid var(--line); border-left: 1px solid var(--line); }
.skel { height: 170px; border-right: 1px solid var(--line); border-bottom: 1px solid var(--line); animation: shimmer 1.4s ease-in-out infinite; }
@keyframes shimmer { 50% { opacity: .4; } }
@media (max-width: 760px) {
  .inner { grid-template-columns: 1fr; }
  .buddy { display: none; }
  .title { white-space: normal; }
  .ask { flex-direction: column; }
  .how { grid-template-columns: 1fr; }
  .step { border-right: 0; border-bottom: 1px solid var(--line); }
}
</style>
