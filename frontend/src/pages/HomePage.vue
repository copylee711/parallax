<script setup lang="ts">
// 首页（03 §3）：主视觉 + 输入框 + 示例议题，今日热榜，走远了再看（精选）。
import { computed, onMounted, ref } from 'vue'
import type { TopicItem } from '../api'
import { api, ApiError } from '../api'
import MountainHero from '../components/MountainHero.vue'
import TopicCard from '../components/TopicCard.vue'
import { go } from '../router'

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
  document.title = '横看成岭 · 把知乎上的争论画成地图'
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
    <MountainHero />
    <div class="wrap inner">
      <h1 class="title">横看成岭</h1>
      <p class="tag">同一个问题，换个角度看是另一座山。</p>
      <p class="sub muted">把知乎上的一场争论，画成一张看得见共识与分歧的地图。</p>
      <form class="ask" @submit.prevent="submit()">
        <input v-model="q" :disabled="!accepting || busy" maxlength="60" placeholder="输入一个有争议的问题"
               aria-label="输入一个有争议的问题" />
        <button class="btn" :disabled="!accepting || busy">{{ busy ? '正在提交' : '画一张图' }}</button>
      </form>
      <p v-if="!accepting" class="warn sans">今天的分析额度用完了，先看看这些已经画好的。</p>
      <p v-else-if="err" class="warn sans" role="alert">{{ err }}</p>
      <div class="examples sans">
        <span class="faint">试试：</span>
        <button v-for="e in EXAMPLES" :key="e" class="chip" :disabled="busy" @click="submit(e)">{{ e }}</button>
      </div>
    </div>
  </section>

  <div class="wrap">
    <blockquote class="poem">
      <p>横看成岭侧成峰，远近高低各不同。<br />不识庐山真面目，只缘身在此山中。</p>
      <cite class="sans">苏轼《题西林壁》</cite>
      <p class="why sans">一场争论里，每个人只看到自己站的那一面。我们读完知乎上几十个回答，把它们放到同一张地图上：
        哪些话两边都认，真正的分歧在哪，是事实之争还是取舍不同。主持人刘看山，名字里本就有"看山"。</p>
    </blockquote>

    <section v-if="hot === null || hot.items.length" class="list">
      <h2 class="section-title">今日热榜 <small>{{ hotDateNote || '每天从知乎热榜挑出有争议的问题，提前画好' }}</small></h2>
      <div v-if="hot" class="grid">
        <TopicCard v-for="it in hot.items" :key="it.topic_id" :item="it" />
      </div>
      <div v-else class="grid"><div v-for="i in 6" :key="i" class="card skel" /></div>
    </section>

    <section v-if="curated.length" class="list">
      <h2 class="section-title">走远了再看 <small>几年前的判断，今天应验了吗</small></h2>
      <div class="grid">
        <TopicCard v-for="it in curated" :key="it.topic_id" :item="it" />
      </div>
    </section>
  </div>
</template>

<style scoped>
.hero { position: relative; min-height: min(86vh, 760px); display: flex; align-items: flex-start; }
.inner { position: relative; z-index: 1; padding-top: clamp(64px, 14vh, 150px); width: 100%; pointer-events: none; }
.inner > * { pointer-events: auto; }
.title { font-size: clamp(54px, 9vw, 112px); letter-spacing: .22em; margin: 0; font-weight: 700; line-height: 1.1; }
.tag { font-size: clamp(18px, 2.2vw, 24px); margin: 14px 0 2px; letter-spacing: .08em; }
.sub { margin: 0 0 28px; }
.ask { display: flex; gap: 10px; max-width: 560px; }
.ask input {
  flex: 1; min-width: 0; font: 17px var(--serif); padding: 11px 14px; border: 1px solid var(--ink-3); border-radius: 3px;
  background: color-mix(in srgb, var(--card) 88%, transparent); color: var(--ink); backdrop-filter: blur(4px);
}
.ask input:focus { outline: none; border-color: var(--ink); box-shadow: 0 0 0 3px var(--sup-soft); }
.warn { font-size: 13px; color: var(--opp); margin: 8px 0 0; }
.examples { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 16px; font-size: 13px; }
.poem { margin: 56px 0 0; padding: 0; text-align: center; }
.poem p:first-child { font-size: 20px; letter-spacing: .25em; line-height: 2.1; margin: 0; }
.poem cite { display: block; font-style: normal; font-size: 12px; color: var(--ink-3); margin-top: 4px; }
.why { max-width: 36em; margin: 22px auto 0; font-size: 14px; color: var(--ink-2); line-height: 1.9; }
.list { margin-top: 72px; }
.list:last-child { margin-bottom: 90px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; margin-top: 16px; }
.skel { height: 150px; animation: shimmer 1.4s ease-in-out infinite; }
@keyframes shimmer { 50% { opacity: .5; } }
@media (max-width: 640px) {
  .ask { flex-direction: column; }
  .poem p:first-child { font-size: 16px; letter-spacing: .12em; }
}
</style>
