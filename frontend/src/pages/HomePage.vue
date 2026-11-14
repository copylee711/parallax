<script setup lang="ts">
// 首页（规格 05）：星空主视觉 + 输入框 + 3D 刘看山，怎么做的，今日热榜，星光到站（精选）。
import { computed, defineAsyncComponent, onMounted, ref } from 'vue'
import type { TopicItem } from '../api'
import { api, ApiError } from '../api'
import { BRAND, SUBLINE, TAGLINE } from '../brand'
import ParallaxSky from '../components/ParallaxSky.vue'
import TopicCard from '../components/TopicCard.vue'
import { go } from '../router'

const KanshanBuddy = defineAsyncComponent(() => import('../components/KanshanBuddy.vue'))

const EXAMPLES = ['程序员35岁危机是真的吗', '年轻人应该买房还是租房', '考公务员和进大厂哪个更值得']

const q = ref('')
const busy = ref(false)
const err = ref('')
const accepting = ref(true)
const hot = ref<{ date: string | null; items: TopicItem[] } | null>(null)
const curated = ref<TopicItem[]>([])

const today = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10)
const hotDateNote = computed(() => (hot.value?.date && hot.value.date !== today ? `${hot.value.date} 的热榜` : ''))

onMounted(async () => {
  document.title = `${BRAND} · 把知乎上的争论画成星图`
  api.status().then(s => { accepting.value = s.accepting }).catch(() => {})
  api.hot().then(h => { hot.value = h }).catch(() => { hot.value = { date: null, items: [] } })
  api.curated().then(c => { curated.value = c.items }).catch(() => {})
})

async function submit(question = q.value) {
  const text = question.trim()
  err.value = ''
  if (text.length < 2 || text.length > 60) { err.value = '问题写 2 到 60 个字。'; return }
  busy.value = true
  try {
    const r = await api.submit(text)
    go(`/t/${r.topic_id}`)
  } catch (e) {
    err.value = e instanceof ApiError ? e.message : '提交失败，请稍后再试。'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="hero">
    <ParallaxSky />
    <div class="inner">
      <div class="copy">
        <div class="label">parallax · /ˈpærəlæks/ · 视差</div>
        <h1 class="title">{{ BRAND }}</h1>
        <p class="tag">{{ TAGLINE }}</p>
        <p class="sub">{{ SUBLINE }}</p>
        <form class="ask" @submit.prevent="submit()">
          <input v-model="q" :disabled="!accepting || busy" maxlength="60" placeholder="输入一个有争议的问题"
                 aria-label="输入一个有争议的问题" />
          <button class="btn" :disabled="!accepting || busy">{{ busy ? '正在提交' : '画一张星图' }}</button>
        </form>
        <p v-if="!accepting" class="warn">今天的分析额度用完了，先看看这些已经画好的。</p>
        <p v-else-if="err" class="warn" role="alert">{{ err }}</p>
        <div class="examples">
          <span class="label">try</span>
          <button v-for="e in EXAMPLES" :key="e" class="chip" :disabled="busy" @click="submit(e)">{{ e }}</button>
        </div>
      </div>
      <div class="buddy">
        <KanshanBuddy :width="260" :height="320" greet="嗨，我是刘看山。给我一个问题，我把知乎上的回答画成星图。" />
      </div>
    </div>
  </section>

  <section class="how">
    <div class="step"><span class="label">01 · search</span><b>读回答</b><p>按不同问法、不同年份，在知乎上检索几十个相关回答。每个回答是一颗星。</p></div>
    <div class="step"><span class="label">02 · judge</span><b>判立场</b><p>把回答里的观点合并成十几条说法，两位判官各自判断每个回答认不认同。</p></div>
    <div class="step"><span class="label">03 · map</span><b>画星图</b><p>同一种看法聚成一颗行星。两边都认的是光桥，真正吵的是断层。</p></div>
  </section>

  <div class="wrap">
    <section v-if="hot === null || hot.items.length" class="list">
      <h2 class="section-title" data-label="hot-today">今日热榜 <small>{{ hotDateNote || '每天从知乎热榜挑出有争议的问题，提前画好' }}</small></h2>
      <div v-if="hot" class="grid">
        <TopicCard v-for="it in hot.items" :key="it.topic_id" :item="it" />
      </div>
      <div v-else class="grid"><div v-for="i in 6" :key="i" class="skel" /></div>
    </section>

    <section v-if="curated.length" class="list">
      <h2 class="section-title" data-label="starlight-arrives">星光到站 <small>几年前发出的判断，今天才抵达：应验了吗</small></h2>
      <div class="grid">
        <TopicCard v-for="it in curated" :key="it.topic_id" :item="it" />
      </div>
    </section>
  </div>
</template>

<style scoped>
.hero { position: relative; min-height: min(calc(100svh - 57px), 820px); border-bottom: 1px solid var(--line); overflow: hidden; }
.inner { position: relative; z-index: 1; max-width: 1200px; margin: 0 auto; padding: clamp(48px, 12vh, 132px) 24px 56px;
  display: grid; grid-template-columns: 1fr auto; align-items: end; gap: 24px; }
.title { font: 280 clamp(60px, 10vw, 136px)/1 var(--sans); font-stretch: 125%; letter-spacing: -.02em; margin: 14px 0 26px; }
.tag { font-size: clamp(18px, 2vw, 24px); font-weight: 420; margin: 0 0 8px; }
.sub { color: var(--ink-2); margin: 0 0 30px; max-width: 34em; }
.ask { display: flex; gap: 10px; max-width: 580px; }
.ask input {
  flex: 1; min-width: 0; font: 16px var(--sans); padding: 12px 14px; border: 1px solid var(--line); border-radius: 4px;
  background: rgba(10, 12, 16, .7); color: var(--ink); backdrop-filter: blur(4px);
}
.ask input:focus { outline: none; border-color: var(--ink-2); }
.warn { font-size: 13px; color: var(--opp); margin: 8px 0 0; }
.examples { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 18px; font-size: 13px; }
.examples .label { margin-right: 4px; }
.buddy { align-self: end; }

.how { display: grid; grid-template-columns: repeat(3, 1fr); border-bottom: 1px solid var(--line); }
.step { padding: 32px 28px 36px; border-right: 1px solid var(--line); display: flex; flex-direction: column; gap: 10px; }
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
  .ask { flex-direction: column; }
  .how { grid-template-columns: 1fr; }
  .step { border-right: 0; border-bottom: 1px solid var(--line); }
}
</style>
