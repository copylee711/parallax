<script setup lang="ts">
// 结果页（规格 05 §4）有两种视图：
//   星图视图（默认）：整屏星图，先演示再探索，详情在可收起的侧栏里，页面不滚动、页头收成悬浮小标；
//   阅读视图：传统长页，全部共识、分歧、时间、视野、方法依次往下排。右上角随时切换，选择会被记住。
import { computed, defineAsyncComponent, onBeforeUnmount, ref, watch } from 'vue'
import type { Proposition, Topic } from '../api'
import { hasCamps, orderedCamps } from '../lib/geo'
import ConsensusCard from './ConsensusCard.vue'
import CoverageCurve from './CoverageCurve.vue'
import CruxCard from './CruxCard.vue'
import ListView from './ListView.vue'
import SideDrawer from './SideDrawer.vue'
import OneLiner from './OneLiner.vue'
import TimeSection from './TimeSection.vue'
import { saveView, savedView, ui } from '../lib/ui'

const StarStage = defineAsyncComponent(() => import('./StarStage.vue'))

const props = defineProps<{ topic: Topic; arrive?: boolean }>()

const selected = ref<string | null>(null)
const selectedAnswer = ref<string | null>(null)
function selectProp(id: string) { selectedAnswer.value = null; selected.value = selected.value === id ? null : id }
function selectAnswer(id: string) { selected.value = null; selectedAnswer.value = id }
function closeDrawer() { selected.value = null; selectedAnswer.value = null }

const view = ref(savedView())
watch(view, v => { ui.immersive = v === 'map'; saveView(v); scrollTo(0, 0) }, { immediate: true })
onBeforeUnmount(() => { ui.immersive = false })
const asList = ref(false)

const t = computed(() => props.topic)
const camps = computed(() => orderedCamps(t.value))
const split = computed(() => hasCamps(t.value))
const byId = computed(() => Object.fromEntries(t.value.propositions.map(p => [p.id, p])))
const consensus = computed(() => t.value.consensus.map(id => byId.value[id]).filter(Boolean) as Proposition[])
const shownIds = computed(() => new Set([...t.value.consensus, ...t.value.cruxes.map(c => c.proposition)]))
const others = computed(() => t.value.propositions.filter(p => !shownIds.value.has(p.id)))
const dataDate = computed(() => new Date((t.value.finished_at || t.value.created_at) * 1000)
  .toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric' }))
const copied = ref(false)
async function share() {
  try {
    await navigator.clipboard.writeText(location.href)
    copied.value = true
    setTimeout(() => (copied.value = false), 1800)
  } catch { /* 剪贴板不可用时什么也不做 */ }
}
const strengthNote = computed(() => (t.value.camp_strength === 'weak' && split.value
  ? '两拨人的界线不算分明，下面的阵营只是"倾向"。' : ''))
</script>

<template>
  <div class="viewbar" :class="{ low: view === 'read' }">
    <button class="mono" :class="{ on: view === 'map' }" @click="view = 'map'">star map</button>
    <button class="mono" :class="{ on: view === 'read' }" @click="view = 'read'">reading</button>
    <button class="mono share" @click="share">{{ copied ? 'copied ✓' : 'share' }}</button>
  </div>

  <div v-if="view === 'map'" class="map">
    <StarStage :topic="t" :arrive="arrive" @answer="selectAnswer" @prop="selectProp" @read="view = 'read'" />
    <p class="credit mono">数据来自知乎开放平台 · 内容由 AI 分析，可能有误</p>
    <SideDrawer v-if="selected || selectedAnswer" :topic="t" :prop="selected" :answer="selectedAnswer"
                @close="closeDrawer" @select="selectProp" @answer="selectAnswer" />
  </div>

  <div v-else class="result">
    <header class="head">
      <div class="label">topic · {{ t.id }}</div>
      <h1>{{ t.question }}</h1>
      <div v-if="t.summary.one_liner" class="one"><OneLiner size="md" :text="t.summary.one_liner" /></div>
      <div class="nums">
        <span><b>{{ t.summary.answer_count }}</b><i class="label">answers</i></span>
        <span><b>{{ t.summary.consensus_count }}</b><i class="label">common ground</i></span>
        <span><b>{{ t.summary.crux_count }}</b><i class="label">fault lines</i></span>
        <span class="date label">数据截至 {{ dataDate }}</span>
        <button class="btn ghost small" @click="share">{{ copied ? '链接已复制' : '分享' }}</button>
      </div>
      <p v-if="t.partial" class="notice pending">星图已画好，阵营名称和双方论证正在补上……</p>
      <p v-for="n in t.notices" :key="n" class="notice">{{ n }}</p>
      <p v-if="strengthNote" class="notice">{{ strengthNote }}</p>
      <div class="tools">
        <button class="chip" :class="{ on: asList }" @click="asList = !asList">{{ asList ? '收起全部命题' : '按命题逐条看' }}</button>
      </div>
      <ListView v-if="asList" :topic="t" :selected="selected" @select="selectProp" />
      <div v-if="others.length" class="others">
        <span class="label">other claims</span>
        <button v-for="p in others" :key="p.id" class="chip" :class="{ on: selected === p.id }" @click="selectProp(p.id)">
          {{ p.text }}
        </button>
      </div>
    </header>

    <section v-if="split" v-reveal class="block">
      <h2 class="section-title" data-label="common-ground">两颗星球都认的 <small>无论站哪边，多数人都认的说法</small></h2>
      <div v-if="consensus.length" class="cons-grid">
        <ConsensusCard v-for="(p, i) in consensus" :key="p.id" v-reveal="i * 90" :p="p" :camps="camps" @select="selectProp" />
      </div>
      <p v-else class="muted">这个问题上，暂时没找到双方都认的说法。</p>
    </section>

    <section v-if="t.cruxes.length" class="block">
      <h2 v-reveal class="section-title" data-label="fault-lines">真正吵的地方 <small>两颗星球之间的断层，按分歧大小排列</small></h2>
      <div class="crux-list">
        <CruxCard v-for="(c, i) in t.cruxes" :key="c.proposition" v-reveal :c="c" :topic="t" :index="i" @select="selectProp" />
      </div>
    </section>

    <TimeSection v-reveal :topic="t" @select="selectProp" />
    <CoverageCurve v-reveal :cov="t.coverage" :answers="t.summary.answer_count" :found="t.summary.proposition_count" />

    <details v-reveal class="method">
      <summary><span class="label">method</span> 方法与局限</summary>
      <div>
        <p><b>数据</b>：通过知乎开放平台的搜索接口，按不同问法和年份分批检索，共读到 {{ t.summary.answer_count }} 个相关回答的摘要（不是全文）。</p>
        <p><b>步骤</b>：大模型从每个回答里抽出主张，再合并成 {{ t.summary.proposition_count }} 条命题；两个独立的判官模型分别判断每个回答对每条命题的立场，意见不一致的不计；
          然后按立场把回答聚成几拨，计算每条命题在各方的支持率。</p>
        <p><b>共识</b>：每一方里表了态的回答中，至少六成支持。<b>分歧</b>：两方的净支持率相差很大。表态的回答少于 8 个的命题不参与评选。</p>
        <p><b>可能出错的地方</b>：摘要可能截断了作者的真实意思；讽刺和反话容易误判；搜索结果偏向高赞回答，不代表全体知乎用户；阵营是算法聚出来的，不是作者自己选的。</p>
        <p>每颗星、每个数字都可以点开，看到对应的原回答。觉得哪里判错了，欢迎反馈。</p>
      </div>
    </details>

    <SideDrawer v-if="selected || selectedAnswer" :topic="t" :prop="selected" :answer="selectedAnswer"
                @close="closeDrawer" @select="selectProp" @answer="selectAnswer" />
  </div>
</template>

<style scoped>
.result { padding: 0 0 100px; }
/* 右上角的视图切换：悬浮在星图上，阅读视图里也在 */
.viewbar { position: fixed; top: 14px; right: 14px; z-index: 21; display: flex; border: 1px solid var(--line); border-radius: 6px; overflow: hidden;
  background: rgba(10, 12, 16, .6); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); }
.viewbar.low { top: 70px; }
.viewbar button { all: unset; cursor: pointer; padding: 9px 14px; font-size: 12px; color: var(--ink-3); border-right: 1px solid var(--line); transition: color .2s, background .2s; }
.viewbar button:last-child { border-right: 0; }
.viewbar button:hover { color: var(--ink); }
.viewbar button.on { color: var(--ink); background: rgba(240, 246, 252, .07); }
.credit { position: absolute; right: 16px; top: 60px; font-size: 10px; color: var(--ink-3); opacity: .7; pointer-events: none; z-index: 2; }
.map { position: relative; }
@media (max-width: 760px) { .credit { display: none; } .viewbar button { padding: 8px 10px; } .viewbar .share { display: none; } }
.head { padding-top: 96px; }
.head h1 { font-size: clamp(26px, 3.2vw, 38px); margin: 8px 0 10px; max-width: 30em; }
.one { font-size: 18px; color: var(--ink-2); margin: 0 0 22px; max-width: 40em; }
.nums { display: flex; flex-wrap: wrap; gap: 6px 28px; align-items: baseline; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); padding: 14px 0; }
.nums span { display: inline-flex; align-items: baseline; gap: 8px; }
.nums b { font-size: 26px; font-weight: 560; font-variant-numeric: tabular-nums; }
.nums i { font-style: normal; }
.nums .btn { margin-left: auto; padding: 4px 12px; font-size: 13px; }
.notice { font-size: 13px; color: var(--ink-2); border-left: 2px solid var(--line); padding: 4px 12px; margin: 12px 0 0; }
.notice.pending { border-left-color: var(--sup); }
.tools { margin-top: 18px; }
.others { margin-top: 18px; display: flex; flex-wrap: wrap; gap: 6px; align-items: center; font-size: 13px; }
.others .label { margin-right: 6px; }
.block { margin-top: 88px; }
.cons-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px; margin-top: 20px; }
.crux-list { display: grid; gap: 22px; margin-top: 20px; }
.method { margin-top: 88px; border-top: 1px solid var(--line); padding-top: 14px; }
.method summary { cursor: pointer; font-size: 15px; color: var(--ink-2); }
.method div { font-size: 13.5px; color: var(--ink-2); max-width: 46em; }
</style>
