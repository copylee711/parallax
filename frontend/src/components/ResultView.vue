<script setup lang="ts">
// 结果页（03 §5）：头部、主图（窄屏或"以列表查看"时为文字版）、共识区、分歧卡、时间轴、视野、方法与局限。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { Proposition, Topic } from '../api'
import { hasCamps, orderedCamps, shape } from '../lib/geo'
import ConsensusCard from './ConsensusCard.vue'
import CoverageCurve from './CoverageCurve.vue'
import CruxCard from './CruxCard.vue'
import ListView from './ListView.vue'
import RidgeMap from './RidgeMap.vue'
import SideDrawer from './SideDrawer.vue'
import TimeSection from './TimeSection.vue'

const props = defineProps<{ topic: Topic; forceTour?: boolean }>()

const selected = ref<string | null>(null)
const selectedAnswer = ref<string | null>(null)
function selectProp(id: string) { selectedAnswer.value = null; selected.value = selected.value === id ? null : id }
function selectAnswer(id: string) { selected.value = null; selectedAnswer.value = id }
function closeDrawer() { selected.value = null; selectedAnswer.value = null }

// 导览：每个议题在这个浏览器里第一次打开时自动播一遍；减少动效时不播
const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
const seenKey = `tour:${props.topic.id}`
function seen() { try { return !!localStorage.getItem(seenKey) } catch { return true } }
const tour = ref(!reduced && (props.forceTour || !seen()))
const map = ref<InstanceType<typeof RidgeMap> | null>(null)
const playing = ref(tour.value)
function tourEnd() { playing.value = false; try { localStorage.setItem(seenKey, '1') } catch { /* 无痕模式 */ } }
function replay() { solid.value = false; playing.value = true; map.value?.playTour() }
const solid = ref(false)

const narrow = ref(false)
const asList = ref(false)
const mq = window.matchMedia('(max-width: 720px)')
const onMq = () => { narrow.value = mq.matches }
onMounted(() => { onMq(); mq.addEventListener('change', onMq) })
onBeforeUnmount(() => mq.removeEventListener('change', onMq))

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
  <div class="result">
    <header class="head">
      <h1>{{ t.question }}</h1>
      <p v-if="t.summary.one_liner" class="one">{{ t.summary.one_liner }}</p>
      <div class="nums sans">
        <span><b>{{ t.summary.answer_count }}</b>个回答</span>
        <span><b>{{ t.summary.consensus_count }}</b>条共识</span>
        <span><b>{{ t.summary.crux_count }}</b>个分歧点</span>
        <span class="date faint">数据截至 {{ dataDate }}</span>
        <button class="btn ghost small" @click="share">{{ copied ? '链接已复制' : '分享' }}</button>
      </div>
      <p v-if="t.partial" class="notice sans pending">主图已画好，阵营名称和双方论证正在补上……</p>
      <p v-for="n in t.notices" :key="n" class="notice sans">{{ n }}</p>
      <p v-if="strengthNote" class="notice sans">{{ strengthNote }}</p>
    </header>

    <section class="mapwrap">
      <div class="maptools sans">
        <span class="legend">
          <span v-for="k in (['fact', 'value', 'definition', 'prediction'] as const)" :key="k">
            <svg width="14" height="14" aria-hidden="true"><path :d="shape(k, 7, 7, 4.5)" /></svg>{{ { fact: '事实', value: '价值', definition: '定义', prediction: '预测' }[k] }}
          </span>
          <span><i class="sw sup" />支持</span><span><i class="sw opp" />反对</span>
          <span class="faint">线越密，回答越集中（按赞同数加权）· 点命题看谁支持谁反对</span>
        </span>
        <span v-if="!narrow" class="tools">
          <button v-if="!asList && !playing" class="chip" @click="replay">重播导览</button>
          <button v-if="!asList && !playing" class="chip" :class="{ on: solid }" @click="solid = !solid">{{ solid ? '回到平面' : '立体看看' }}</button>
          <button class="chip" @click="asList = !asList; solid = false">{{ asList ? '以地图查看' : '以列表查看' }}</button>
        </span>
      </div>
      <ListView v-if="narrow || asList" :topic="t" :selected="selected" @select="selectProp" />
      <RidgeMap v-else ref="map" :topic="t" :selected="selected" :selected-answer="selectedAnswer" :tour="tour" :solid="solid"
                @select="selectProp" @answer="selectAnswer" @tour-end="tourEnd" />
      <p v-if="solid" class="hint sans faint">拖动可以转动；回答越集中的地方山越高。立体模式下不显示文字，回到平面再点命题。</p>
      <div v-if="others.length" v-reveal class="others sans">
        <span class="faint">其他说法：</span>
        <button v-for="p in others" :key="p.id" class="chip" :class="{ on: selected === p.id }" @click="selectProp(p.id)">
          {{ p.text }}
        </button>
      </div>
    </section>

    <section v-if="split" v-reveal class="block">
      <h2 class="section-title">都看得见的 <small>无论站哪边，多数人都认的说法</small></h2>
      <div v-if="consensus.length" class="cons-grid">
        <ConsensusCard v-for="(p, i) in consensus" :key="p.id" v-reveal="i * 90" :p="p" :camps="camps" @select="selectProp" />
      </div>
      <p v-else class="muted">这个问题上，暂时没找到双方都认的说法。</p>
    </section>

    <section v-if="t.cruxes.length" class="block">
      <h2 v-reveal class="section-title">横看成岭，侧成峰 <small>两拨人真正吵的地方，按分歧大小排列</small></h2>
      <div class="crux-list">
        <CruxCard v-for="(c, i) in t.cruxes" :key="c.proposition" v-reveal :c="c" :topic="t" :index="i" @select="selectProp" />
      </div>
    </section>

    <TimeSection v-reveal :topic="t" @select="selectProp" />
    <CoverageCurve v-reveal :cov="t.coverage" :answers="t.summary.answer_count" :found="t.summary.proposition_count" />

    <details v-reveal class="method">
      <summary>方法与局限</summary>
      <div class="sans">
        <p><b>数据</b>：通过知乎开放平台的搜索接口，按不同问法和年份分批检索，共读到 {{ t.summary.answer_count }} 个相关回答的摘要（不是全文）。</p>
        <p><b>步骤</b>：大模型从每个回答里抽出主张，再合并成 {{ t.summary.proposition_count }} 条命题；两个独立的判官模型分别判断每个回答对每条命题的立场，意见不一致的不计；
          然后按立场把回答聚成几拨，计算每条命题在各方的支持率。</p>
        <p><b>共识</b>：每一方里表了态的回答中，至少六成支持。<b>分歧</b>：两方的净支持率相差很大。表态的回答少于 8 个的命题不参与评选。</p>
        <p><b>可能出错的地方</b>：摘要可能截断了作者的真实意思；讽刺和反话容易误判；搜索结果偏向高赞回答，不代表全体知乎用户；阵营是算法聚出来的，不是作者自己选的。</p>
        <p>每个点、每个数字都可以点开，看到对应的原回答。觉得哪里判错了，欢迎反馈。</p>
      </div>
    </details>

    <SideDrawer v-if="selected || selectedAnswer" :topic="t" :prop="selected" :answer="selectedAnswer"
                @close="closeDrawer" @select="selectProp" @answer="selectAnswer" />
  </div>
</template>

<style scoped>
.result { padding: 34px 0 100px; }
.head h1 { font-size: clamp(24px, 3.4vw, 36px); margin: 0 0 8px; max-width: 30em; }
.one { font-size: 18px; color: var(--ink-2); margin: 0 0 14px; max-width: 40em; }
.nums { display: flex; flex-wrap: wrap; gap: 6px 22px; align-items: baseline; font-size: 13px; color: var(--ink-2); }
.nums b { font: 600 24px var(--serif); color: var(--ink); margin-right: 3px; }
.nums .btn { margin-left: auto; padding: 4px 12px; font-size: 13px; }
.notice { font-size: 13px; color: var(--ink-2); background: color-mix(in srgb, var(--paper-2) 60%, transparent); padding: 6px 12px; border-radius: 3px; margin: 12px 0 0; }
.notice.pending { background: var(--sup-soft); }
.notice + .notice { margin-top: 6px; }
.mapwrap { margin-top: 26px; }
.maptools { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 4px; flex-wrap: wrap; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px; color: var(--ink-2); align-items: center; }
.legend > span { display: inline-flex; align-items: center; gap: 4px; }
.legend path { fill: none; stroke: var(--ink); stroke-width: 1.2; }
.sw { width: 10px; height: 10px; display: inline-block; }
.sw.sup { background: var(--sup); } .sw.opp { background: var(--opp); }
.tools { display: inline-flex; gap: 6px; }
.hint { font-size: 12px; text-align: center; margin: 4px 0 0; }
.others { margin-top: 18px; display: flex; flex-wrap: wrap; gap: 6px; align-items: center; font-size: 13px; }
.block { margin-top: 72px; }
.cons-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px; margin-top: 16px; }
.crux-list { display: grid; gap: 22px; margin-top: 16px; }
.method { margin-top: 72px; border-top: 1px solid var(--paper-2); padding-top: 14px; }
.method summary { cursor: pointer; font-size: 15px; letter-spacing: .2em; color: var(--ink-2); }
.method div { font-size: 13.5px; color: var(--ink-2); max-width: 46em; }
</style>
