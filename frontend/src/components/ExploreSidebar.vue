<script setup lang="ts">
// 探索模式的侧栏（规格 05 §4）：原来在星图下方的详情都收进这里，分五栏：星球、共识、分歧、时间、更多。
// 点一条共识或分歧，星图换成那条命题的"视角"（认同/不认同上色），镜头不动；点星球名，镜头飞过去。
// 侧栏可以收起成一条窄边，把整屏留给星图；窄屏上变成底部抽屉。
// full（阅读视图）：侧栏展开成整屏，原来长页里的内容都在这里——共识卡、分歧卡（含论证与事实核查）、
// 时间检验、按命题逐条看、视野曲线、提示与方法。切回星图视图时收回 340px。
import { computed, ref, watch } from 'vue'
import type { Topic } from '../api'
import { orderedCamps } from '../lib/geo'
import ConsensusCard from './ConsensusCard.vue'
import CoverageCurve from './CoverageCurve.vue'
import CruxCard from './CruxCard.vue'
import ListView from './ListView.vue'
import TimeSection from './TimeSection.vue'
import PredictionCard from './PredictionCard.vue'
import type { Stage } from '../lib/starScene'
import { shortVotes } from '../lib/rng'
import OneLiner from './OneLiner.vue'
import { lensOf } from '../lib/lens'
import { lensMetrics, lensPlugin } from '../lenses'
import { rateColor, reviewLists } from '../lenses/review'
import { guideData, ROLE_COLOR, ROLE_NAME, type GuideNode } from '../lenses/guide'
import { optionColor, pickData, PICK_ROLE, type PickOption } from '../lenses/pick'
import { CAMP_COLORS, campBasis, KIND_NAME as KIND } from '../lenses/shared'

const props = defineProps<{ topic: Topic; lens: string; collapsed: boolean; full?: boolean }>()
const emit = defineEmits<{ lens: [s: Stage | null, key: string]; fly: [camp: number]; prop: [id: string]; answer: [id: string]; read: []; toggle: [] }>()

// 栏目由透镜插件给出（规格 06 §6）；第三项为 true 的只在阅读视图出现
const TABS = computed(() => lensPlugin(props.topic).tabs.filter(([, , fullOnly]) => props.full || !fullOnly))
const tab = ref<string>(TABS.value[0]?.[0] ?? 'planets')
watch(TABS, ts => { if (!ts.some(([k]) => k === tab.value)) tab.value = ts[0]?.[0] ?? 'planets' })
const ANS_TAG: Record<string, string> = { consensus: '共识', majority: '多数', crux: '分歧', split: '两极', overall: '整体', praise: '好评', criticism: '差评' }
// 口碑透镜（规格 06 §4.2）的侧栏数据；其他透镜为 null
const rv = computed(() => (props.topic.lens === 'review' ? reviewLists(props.topic) : null))
const metas = computed(() => lensMetrics(props.topic))
const pctOr = (r: number | null) => (r == null ? '—' : Math.round(r * 100) + '%')
// 攻略透镜（规格 06 §4.3）：航线可以勾选当作待办，只存在这台浏览器里
const gd = computed(() => (props.topic.lens === 'guide' ? guideData(props.topic) : null))
const gNode = (id: string) => gd.value?.nodes.find(n => n.id === id) as GuideNode | undefined
const gIndex = (id: string) => gd.value?.nodes.findIndex(n => n.id === id) ?? -1
const authorOf = (id: string) => t.value.answers.find(a => a.id === id)
const TODO_KEY = () => `parallax.todo.${props.topic.id}`
function readTodo(): string[] { try { return JSON.parse(localStorage.getItem(TODO_KEY()) || '[]') } catch { return [] } }
const todo = ref<string[]>(readTodo())
function toggleTodo(id: string) {
  todo.value = todo.value.includes(id) ? todo.value.filter(x => x !== id) : [...todo.value, id]
  try { localStorage.setItem(TODO_KEY(), JSON.stringify(todo.value)) } catch { /* 隐私模式下存不了，勾选只在本页有效 */ }
}
// 推荐透镜：推荐榜 / 争议 / 劝退 / 按条件（点条件只看适合它的选项）
const pd = computed(() => (props.topic.lens === 'pick' ? pickData(props.topic) : null))
const pOpt = (id: string) => pd.value?.options.find(o => o.id === id) as PickOption | undefined
const pIndex = (id: string) => pd.value?.options.findIndex(o => o.id === id) ?? -1
const cond = ref<string | null>(null)
const condOptions = computed(() => {
  const d = pd.value
  if (!d) return []
  const ids = cond.value ? d.conditions.find(c => c.label === cond.value)?.options ?? [] : d.ranking
  return ids.map(id => pOpt(id)!).filter(Boolean)
})
const pList = computed(() => {
  const d = pd.value
  if (!d) return []
  return (tab.value === 'disputed' ? d.disputed : tab.value === 'discouraged' ? d.discouraged : d.ranking).map(id => pOpt(id)!).filter(Boolean)
})
const gGroups = computed(() => (['route', 'branch', 'supply', 'reef', 'minor'] as const)
  .map(r => [r, gd.value?.nodes.filter(n => n.role === r) ?? []] as const).filter(([, ns]) => ns.length))
const answerAuthor = (id: string) => t.value.answers.find(a => a.id === id)?.author || '匿名用户'
// 阅读视图里整栏一起滚：标题和概要滚上去，栏目条停在悬浮页头下方
const innerEl = ref<HTMLElement>()
const tabsEl = ref<HTMLElement>()
const stuck = ref(false)
function onScroll() {
  if (!props.full || !innerEl.value || !tabsEl.value) { stuck.value = false; return }
  stuck.value = tabsEl.value.getBoundingClientRect().top <= innerEl.value.getBoundingClientRect().top + 58.5
}

const t = computed(() => props.topic)
const pct = (a: number) => Math.round(a * 100)
const byId = computed(() => Object.fromEntries(t.value.propositions.map(p => [p.id, p])))
const consensus = computed(() => t.value.consensus.map(id => byId.value[id]).filter(Boolean))
const shown = computed(() => new Set([...t.value.consensus, ...t.value.cruxes.map(c => c.proposition)]))
const others = computed(() => t.value.propositions.filter(p => !shown.value.has(p.id)))
const campLabel = (id: string) => t.value.camps.find(c => c.id === id)?.label ?? id
const campColor = (id: string) => CAMP_COLORS[Math.max(0, t.value.camps.findIndex(c => c.id === id)) % 4]
const campVotes = (id: string) => shortVotes(t.value.answers.filter(a => a.camp === id).reduce((s, a) => s + a.votes, 0))
const dust = computed(() => t.value.answers.filter(a => !a.camp).length)
const bands = computed(() => t.value.timeline?.bands ?? [])
const preds = computed(() => t.value.timeline?.predictions ?? [])
const campViews = computed(() => orderedCamps(t.value))
const dataDate = computed(() => new Date((t.value.finished_at || t.value.created_at) * 1000).toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric' }))

function pick(key: string, s: Stage) {
  if (props.lens === key) emit('lens', null, '')
  else emit('lens', s, key)
}
</script>

<template>
  <aside class="side" :class="{ collapsed: collapsed && !full, full }">
    <button v-if="!full" class="fold mono" :aria-label="collapsed ? '展开侧栏' : '收起侧栏'" @click="emit('toggle')">{{ collapsed ? '›' : '‹' }}</button>
    <div v-if="collapsed && !full" class="rail mono" @click="emit('toggle')">details</div>

    <div v-else class="clip">
    <div ref="innerEl" class="inner" @scroll.passive="onScroll">
      <header class="head">
        <div class="label">topic · {{ t.id }}<span v-if="lensOf(t.route)" class="lens" :style="{ color: lensOf(t.route)!.color }"> · lens {{ lensOf(t.route)!.name }}</span></div>
        <h1>{{ t.question }}</h1>
        <ol v-if="full && t.answer_card?.length" class="ans">
          <li v-for="a in t.answer_card" :key="a.basis" :class="'k-' + a.kind">
            <span class="mono at">{{ ANS_TAG[a.kind] }}</span>
            <div><p>{{ a.text }}</p>
              <span class="mono as">{{ a.stated }} 人表态 · {{ a.support }} 认同<template v-if="a.oppose"> · {{ a.oppose }} 反对</template>
                <button v-for="id in a.answers" :key="id" class="src" @click="emit('answer', id)">✦ {{ answerAuthor(id) }}</button></span>
            </div>
          </li>
        </ol>
        <OneLiner v-else-if="t.summary.one_liner" class="one" :text="t.summary.one_liner" />
        <div class="nums mono">
          <span v-for="[v, k] in metas" :key="k"><b>{{ v }}</b> {{ k }}</span>
          <span v-if="full" class="date">数据截至 {{ dataDate }}</span>
        </div>
        <template v-if="full">
          <p v-if="t.partial" class="notice pending">星图已画好，阵营名称和双方论证正在补上……</p>
          <p v-for="n in t.notices" :key="n" class="notice">{{ n }}</p>
        </template>
      </header>

      <nav ref="tabsEl" class="tabs" :class="{ stuck }" role="tablist">
        <button v-for="[k, name] in TABS" :key="k" role="tab" :aria-selected="tab === k" class="tab" :class="{ on: tab === k }" @click="tab = k">
          {{ name }}
        </button>
      </nav>

      <div class="body">
        <!-- 推荐透镜 -->
        <template v-if="pd && (tab === 'ranking' || tab === 'disputed' || tab === 'discouraged')">
          <p v-if="!pList.length" class="note">{{ tab === 'ranking' ? '没有哪个选项被多数回答推荐。' : tab === 'disputed' ? '没有推荐和劝退一样多的选项。' : '没有被多次劝退的选项。' }}</p>
          <div v-for="(o, k) in pList" :key="o.id" class="item" role="button" tabindex="0" @click="emit('fly', pIndex(o.id))" @keydown.enter="emit('fly', pIndex(o.id))">
            <span class="row1"><span v-if="tab === 'ranking'" class="mono dim">{{ String(k + 1).padStart(2, '0') }}</span><i class="dot" :style="{ background: optionColor(o) }" /><b>{{ o.name }}</b>
              <span class="mono dim">{{ o.support }} 推荐 · {{ o.oppose }} 劝退</span>
              <span v-if="o.ad_support" class="mono pol" :title="'另有 ' + o.ad_support + ' 个像带货的回答推荐了它，没有计入'">+{{ o.ad_support }} 疑似带货</span>
              <span v-if="o.stale" class="mono pol" :title="'推荐都来自两年前（中位 ' + o.median_year + ' 年），最近两年没人推荐'">可能过时</span></span>
            <span class="sig">{{ o.statement }}<template v-if="o.conditions.length"> · 适合{{ o.conditions.join('、') }}</template></span>
            <button v-for="aid in (tab === 'discouraged' ? o.criticism : o.praise).slice(0, 2)" :key="aid" class="quote" :class="tab === 'discouraged' ? 'criticism' : 'praise'" @click.stop="emit('answer', aid)">
              <span>「{{ authorOf(aid)?.excerpt.slice(0, 80) }}…」</span>
              <span class="mono dim">{{ authorOf(aid)?.author || '匿名用户' }} · {{ authorOf(aid)?.votes }} 赞同</span>
            </button>
            <template v-if="tab === 'disputed'">
              <button v-for="aid in o.criticism.slice(0, 1)" :key="aid" class="quote criticism" @click.stop="emit('answer', aid)">
                <span>「{{ authorOf(aid)?.excerpt.slice(0, 80) }}…」</span>
                <span class="mono dim">{{ authorOf(aid)?.author || '匿名用户' }} · {{ authorOf(aid)?.votes }} 赞同</span>
              </button>
            </template>
          </div>
          <p v-if="tab === 'ranking' && pd.radar.recommenders" class="note">软广雷达：{{ pd.radar.recommenders }} 个给出推荐的回答里，{{ pd.radar.ad_recommenders }} 个像带货或软文（判官判断），它们的推荐没有计入，只在右侧标出。</p>
        </template>
        <template v-else-if="pd && tab === 'conds'">
          <p v-if="!pd.conditions.length" class="note">回答里没怎么说"适合什么人、什么预算"。</p>
          <div v-else class="conds">
            <button class="chip" :class="{ on: !cond }" @click="cond = null">全部</button>
            <button v-for="c in pd.conditions" :key="c.label" class="chip" :class="{ on: cond === c.label }" @click="cond = cond === c.label ? null : c.label">{{ c.label }} <span class="mono dim">{{ c.options.length }}</span></button>
          </div>
          <div v-for="o in condOptions" :key="o.id" class="item" role="button" tabindex="0" @click="emit('fly', pIndex(o.id))">
            <span class="row1"><i class="dot" :style="{ background: optionColor(o) }" /><b>{{ o.name }}</b><span class="mono dim">{{ PICK_ROLE[o.role] }} · {{ o.support }} 推荐</span></span>
            <span class="sig">{{ o.conditions.length ? '适合' + o.conditions.join('、') : o.statement }}</span>
          </div>
          <p class="note">条件是回答里说的"适合谁、什么预算、什么场景"，归并后的标签。</p>
        </template>

        <!-- 攻略透镜 -->
        <template v-else-if="gd && tab === 'route'">
          <p v-if="!gd.route.length" class="note">回答给出的步骤太分散，没有排出一条多数人认可的主航道。</p>
          <div v-for="(id, k) in gd.route" :key="id" class="item station" :class="{ checked: todo.includes(id) }" role="button" tabindex="0"
               @click="emit('fly', gIndex(id))" @keydown.enter="emit('fly', gIndex(id))">
            <span class="row1">
              <button class="chk mono" :aria-pressed="todo.includes(id)" :title="todo.includes(id) ? '取消勾选' : '勾选：这一步我做完了'" @click.stop="toggleTodo(id)">{{ todo.includes(id) ? '✓' : '' }}</button>
              <span class="mono dim">{{ String(k + 1).padStart(2, '0') }}</span><b>{{ gNode(id)?.name }}</b>
              <span class="mono dim">{{ gNode(id)?.support }} 推荐<template v-if="gNode(id)?.oppose"> · {{ gNode(id)?.oppose }} 反对</template></span>
            </span>
            <span class="sig">{{ gNode(id)?.statement }}</span>
            <button class="link mono" @click.stop="emit('prop', id)">谁说的 →</button>
          </div>
          <template v-if="gd.branches.length">
            <div class="label sub">branches · 支线（少数人的走法）</div>
            <div v-for="id in gd.branches" :key="id" class="item" role="button" tabindex="0" @click="emit('fly', gIndex(id))">
              <span class="row1"><i class="dot" :style="{ background: ROLE_COLOR.branch }" /><b>{{ gNode(id)?.name }}</b><span class="mono dim">{{ gNode(id)?.support }} 推荐</span></span>
              <span class="sig">{{ gNode(id)?.statement }}</span>
            </div>
          </template>
          <p class="note">主航道是多数回答认可的步骤，按回答里说出的先后排序（同一回答里列举的顺序也算半票）。勾选只存在你这台浏览器里。</p>
        </template>
        <template v-else-if="gd && (tab === 'supplies' || tab === 'reefs')">
          <p v-if="!(tab === 'supplies' ? gd.supplies : gd.reefs).length" class="note">{{ tab === 'supplies' ? '没有被多次推荐的资源。' : '没有很多人提醒的坑。' }}</p>
          <div v-for="id in (tab === 'supplies' ? gd.supplies : gd.reefs)" :key="id" class="item static">
            <span class="row1"><i class="dot" :style="{ background: ROLE_COLOR[tab === 'supplies' ? 'supply' : 'reef'] }" /><b>{{ gNode(id)?.name }}</b>
              <span class="mono dim">{{ gNode(id)?.support }} {{ tab === 'supplies' ? '推荐' : '提醒' }}</span>
              <span v-if="gNode(id)?.ad_support" class="mono pol" :title="'另有 ' + gNode(id)?.ad_support + ' 个像带货的回答推荐了它，没有计入'">+{{ gNode(id)?.ad_support }} 疑似带货</span></span>
            <span class="sig">{{ gNode(id)?.statement }}</span>
            <button v-for="aid in gNode(id)?.praise ?? []" :key="aid" class="quote" :class="tab === 'reefs' ? 'criticism' : 'praise'" @click="emit('answer', aid)">
              <span>「{{ authorOf(aid)?.excerpt.slice(0, 80) }}…」</span>
              <span class="mono dim">{{ authorOf(aid)?.author || '匿名用户' }} · {{ authorOf(aid)?.votes }} 赞同</span>
            </button>
          </div>
          <p v-if="tab === 'supplies' && gd.ad_answers.length" class="note">{{ gd.ad_answers.length }} 个回答像带货或软文（判官判断），它们推荐的资源没有计入推荐数，只在右侧标出。</p>
        </template>
        <template v-else-if="gd && tab === 'nodes'">
          <template v-for="[r, ns] in gGroups" :key="r">
            <div class="label sub">{{ ROLE_NAME[r] }}</div>
            <div v-for="n in ns" :key="n.id" class="item" role="button" tabindex="0" @click="emit('fly', gIndex(n.id))">
              <span class="row1"><i class="dot" :style="{ background: ROLE_COLOR[r] }" /><b>{{ n.name }}</b>
                <span class="mono dim">{{ n.support }} 推荐 · {{ n.oppose }} 反对 · {{ gd.edges.filter(e => e.from === n.id || e.to === n.id).length }} 条连线</span>
                <span v-if="n.polarized" class="mono pol">有分歧</span></span>
              <span class="sig">{{ n.statement }}</span>
            </div>
          </template>
        </template>

        <!-- 口碑透镜 -->
        <template v-else-if="rv && tab === 'aspects'">
          <div v-for="(a, i) in rv.d.aspects" :key="a.id" class="item" :class="{ on: lens === 'r' + a.id }" role="button" tabindex="0"
               @click="pick('r' + a.id, { kind: 'crux', prop: a.id }); i < 8 && emit('fly', i)" @keydown.enter="pick('r' + a.id, { kind: 'crux', prop: a.id })">
            <span class="row1"><i class="dot" :style="{ background: rateColor(a.rate) }" /><b>{{ a.name }}</b>
              <span class="mono dim">{{ a.stated_by }} 提及 · {{ pctOr(a.rate) }} 好评</span><span v-if="a.polarized" class="mono pol">两极</span></span>
            <span class="sig">{{ a.statement }}</span>
            <span class="pn"><i class="s" :style="{ width: (a.stated_by ? a.support / a.stated_by * 100 : 0) + '%' }" /><i class="o" :style="{ width: (a.stated_by ? a.oppose / a.stated_by * 100 : 0) + '%' }" /></span>
            <span class="mono dim">{{ a.support }} 夸 · {{ a.oppose }} 批评</span>
            <button class="link mono" @click.stop="emit('prop', a.id)">谁说的 →</button>
          </div>
          <p class="note">每个方面写成一句正面说法，两位判官判断每个回答是夸（认同）还是批评（不认同）。颜色越绿越受夸，越红槽点越多。</p>
        </template>
        <template v-else-if="rv && (tab === 'praise' || tab === 'criticism')">
          <p v-if="!(tab === 'praise' ? rv.praised : rv.criticized).length" class="note">{{ tab === 'praise' ? '没有哪个方面明显受夸。' : '没有哪个方面槽点集中。' }}</p>
          <div v-for="a in (tab === 'praise' ? rv.praised : rv.criticized)" :key="a.id" class="item static">
            <span class="row1"><i class="dot" :style="{ background: rateColor(a.rate) }" /><b>{{ a.name }}</b>
              <span class="mono dim">{{ tab === 'praise' ? a.support + ' 夸' : a.oppose + ' 批评' }} · {{ pctOr(a.rate) }} 好评</span></span>
            <button v-for="id in (tab === 'praise' ? a.praise : a.criticism)" :key="id" class="quote" :class="tab" @click="emit('answer', id)">
              <span>「{{ rv.topOf([id])?.excerpt.slice(0, 80) }}…」</span>
              <span class="mono dim">{{ rv.topOf([id])?.author || '匿名用户' }} · {{ rv.topOf([id])?.votes }} 赞同</span>
            </button>
          </div>
        </template>
        <template v-else-if="rv && tab === 'time'">
          <p v-if="!rv.d.temperature_by_band.length" class="note">星光还没走完回头的路。</p>
          <div v-for="b in rv.d.temperature_by_band" :key="b.label" class="tband">
            <span class="mono">{{ b.label }}</span>
            <span class="pn wide"><i class="s" :style="{ width: b.rate * 100 + '%' }" /><i class="o" :style="{ width: (1 - b.rate) * 100 + '%' }" /></span>
            <span class="mono dim">{{ Math.round(b.rate * 100) }}% · {{ b.stated }} 人</span>
          </div>
          <p v-if="rv.d.temperature_by_band.length" class="note">每一行是那几年发出的回答里，肯定与否定的比例（绿是肯定，红是否定）。</p>
        </template>

        <template v-else-if="tab === 'planets'">
          <p v-if="t.camps.length" class="mono dim">{{ campBasis(t) }}</p>
          <button v-for="(c, i) in t.camps" :key="c.id" class="item" @click="emit('fly', i)">
            <span class="row1"><i class="dot" :style="{ background: CAMP_COLORS[i % 4] }" /><b>{{ c.label }}</b>
              <span class="mono dim">{{ c.size }} · {{ pct(c.share) }}% · {{ campVotes(c.id) }} 赞同</span><span class="go mono">fly →</span></span>
            <span v-for="id in c.signature.slice(0, 3)" :key="id" class="sig">{{ byId[id]?.text ?? id }}</span>
          </button>
          <p v-if="!t.camps.length" class="note">回答之间的立场没有形成稳定的分组。</p>
          <p v-if="t.camps.length" class="note">星球越大，这一方的回答获得的赞同越多。</p>
          <p v-if="dust" class="note mono">{{ dust }} 个回答没归入任何一方，画成暗灰色的星尘。</p>
          <p v-if="t.camp_strength === 'weak' && t.camps.length" class="note">两拨人的界线不算分明，阵营只是"倾向"。</p>
        </template>

        <template v-else-if="tab === 'common' && full">
          <p v-if="!consensus.length" class="note">这个问题上，暂时没找到双方都认的说法。</p>
          <div class="grid"><ConsensusCard v-for="p in consensus" :key="p!.id" :p="p!" :camps="campViews" @select="id => emit('prop', id)" /></div>
        </template>
        <template v-else-if="tab === 'common'">
          <p v-if="!consensus.length" class="note">这个问题上，暂时没找到双方都认的说法。</p>
          <div v-for="p in consensus" :key="p!.id" class="item" :class="{ on: lens === 'c' + p!.id }" role="button" tabindex="0"
               @click="pick('c' + p!.id, { kind: 'consensus', prop: p!.id })" @keydown.enter="pick('c' + p!.id, { kind: 'consensus', prop: p!.id })">
            <span class="txt">{{ p!.text }}</span>
            <span v-for="c in t.camps" :key="c.id" class="bar">
              <span class="mono" :style="{ color: campColor(c.id) }">{{ c.label }}</span>
              <span class="meter"><span :style="{ width: pct(p!.by_camp[c.id]?.support ?? 0) + '%' }" /></span>
              <span class="mono dim">{{ pct(p!.by_camp[c.id]?.support ?? 0) }}%</span>
            </span>
            <button class="link mono" @click.stop="emit('prop', p!.id)">谁说的 →</button>
          </div>
        </template>

        <template v-else-if="tab === 'fault' && full">
          <p v-if="!t.cruxes.length" class="note">没有找到明显的分歧。</p>
          <div class="stack"><CruxCard v-for="(c, i) in t.cruxes" :key="c.proposition" :c="c" :topic="t" :index="i" @select="id => emit('prop', id)" /></div>
        </template>
        <template v-else-if="tab === 'fault'">
          <p v-if="!t.cruxes.length" class="note">没有找到明显的分歧。</p>
          <div v-for="c in t.cruxes" :key="c.proposition" class="item" :class="{ on: lens === 'x' + c.proposition }" role="button" tabindex="0"
               @click="pick('x' + c.proposition, { kind: 'crux', prop: c.proposition })" @keydown.enter="pick('x' + c.proposition, { kind: 'crux', prop: c.proposition })">
            <span class="mono dim">{{ KIND[c.kind] ?? c.kind }}</span>
            <span class="txt">{{ byId[c.proposition]?.text ?? c.question }}</span>
            <template v-if="lens === 'x' + c.proposition">
              <span v-for="sd in c.sides" :key="sd.camp" class="arg" :class="sd.stance">
                <span class="mono">{{ sd.stance === 'support' ? '认同' : '不认同' }} · <span :style="{ color: campColor(sd.camp) }">{{ campLabel(sd.camp) }}</span></span>
                <span v-if="sd.argument">{{ sd.argument }}</span>
              </span>
              <span v-if="c.check" class="arg check"><span class="mono">fact check · {{ c.check.verdict }}</span><span>{{ c.check.note }}</span></span>
            </template>
            <button class="link mono" @click.stop="emit('prop', c.proposition)">谁说的 →</button>
          </div>
        </template>

        <template v-else-if="tab === 'time' && full">
          <TimeSection :topic="t" @select="id => emit('prop', id)" />
        </template>
        <template v-else-if="tab === 'claims'">
          <ListView :topic="t" :selected="null" @select="id => emit('prop', id)" />
        </template>
        <template v-else-if="tab === 'time'">
          <button class="item" :class="{ on: lens === 'time' }" @click="pick('time', { kind: 'time' })">
            <span class="txt">按年份把星排开</span><span class="mono dim">越靠左，光出发得越早</span>
          </button>
          <div v-for="b in bands" :key="b.label" class="band">
            <span class="mono">{{ b.label }}</span><span class="mono dim">{{ b.answer_count }} answers</span>
            <span class="doms"><i v-for="d in b.dominant" :key="d" :style="{ color: campColor(d) }">{{ campLabel(d) }}</i></span>
          </div>
          <template v-if="preds.length">
            <div class="label sub">starlight arrives · 几年前的判断，应验了吗</div>
            <PredictionCard v-for="p in preds" :key="p.id" class="pred" :p="p" :topic="t" compact />
          </template>
        </template>

        <template v-else>
          <div v-if="others.length" class="label sub">other claims</div>
          <div class="chips"><button v-for="p in others" :key="p.id" class="chip" @click="emit('prop', p.id)">{{ p.text }}</button></div>
          <div class="label sub">coverage</div>
          <CoverageCurve v-if="full" :cov="t.coverage" :answers="t.summary.answer_count" :found="t.summary.proposition_count" />
          <p v-else class="note">检索 {{ t.coverage.searches_used }} 次，读到 {{ t.summary.answer_count }} 个回答的摘要，归纳出 {{ t.summary.proposition_count }} 条命题。{{ t.coverage.saturated ? '再搜也很少有新说法了。' : '还没搜到饱和，可能有没看到的说法。' }}</p>
          <div class="label sub">method</div>
          <div v-if="full" class="method">
            <p><b>数据</b>：通过知乎开放平台的搜索接口，按不同问法和年份分批检索，共读到 {{ t.summary.answer_count }} 个相关回答的摘要（不是全文）。</p>
            <template v-if="rv">
              <p><b>步骤</b>：大模型从回答里归纳出 {{ rv.d.aspects.length }} 个被反复评价的方面，再请两个独立的判官模型判断每个回答在每个方面是夸还是批评（意见不一致的不计），算出各方面好评率与整体口碑温度。</p>
              <p><b>颜色与两极</b>：中间天体代表整体口碑，绕行卫星代表各个方面；颜色越绿好评越高、越红槽点越多，夸和批评都不少的方面标为「两极」。</p>
            </template>
            <template v-else-if="gd">
              <p><b>步骤</b>：大模型从回答里抽出步骤、资源、坑以及先后依赖关系，归并成 {{ gd.nodes.length }} 颗星；两个判官模型判断每个回答对每颗星是推荐还是反对，并识别疑似带货回答（其推荐不计入主航道）。</p>
              <p><b>主航道</b>：按多数人认可的步骤与回答里提到的先后顺序排成中央主航道；支线、补给站和暗礁分列周围，连线粗细表示提及人数。</p>
            </template>
            <template v-else-if="pd">
              <p><b>步骤</b>：大模型从回答里归并出 {{ pd.options.length }} 个具体候选选项及适用条件，两个判官模型判断每个回答是推荐还是劝退，同时通过软广雷达识别疑似带货回答（只降权标出、不删除）。</p>
              <p><b>星团</b>：推荐榜排在前排、有争议的居中、劝退的在最远处；颜色从红到绿对应推荐率，最近两年没人再提的会标「可能过时」。</p>
            </template>
            <template v-else>
              <p><b>步骤</b>：大模型从每个回答里抽出主张，再合并成 {{ t.summary.proposition_count }} 条命题；两个独立的判官模型分别判断每个回答对每条命题的立场，意见不一致的不计；然后按立场把回答聚成几拨，计算每条命题在各方的支持率。</p>
              <p><b>共识</b>：每一方里表了态的回答中，至少六成支持。<b>分歧</b>：两方的净支持率相差很大。表态的回答少于 8 个的命题不参与评选。</p>
              <p><b>星球大小</b>：按这一方回答获得的赞同总数（声量）。</p>
            </template>
            <p><b>可能出错的地方</b>：摘要可能截断了作者的真实意思；讽刺和反话容易误判；搜索结果偏向高赞回答，不代表全体知乎用户。</p>
          </div>
          <template v-else>
            <p v-if="rv" class="note">两个独立判官模型判断每个回答在各方面是夸还是批评，意见不一致的不计；中间天体是整体口碑，绕行卫星是各个方面，颜色越绿好评越高、越红槽点越多。摘要可能截断原意，结果仅供参考。</p>
            <p v-else-if="gd" class="note">回答里反复提到的步骤、资源、坑画成星座，连线是回答说出的先后依赖；两个判官模型判推荐与反对，疑似带货回答不计入主航道。摘要可能截断原意，结果仅供参考。</p>
            <p v-else-if="pd" class="note">两个独立判官模型判断每个回答对各候选选项是推荐还是劝退，并用软广雷达降权疑似带货回答；颜色越绿推荐越多、越红劝退越多。摘要可能截断原意，结果仅供参考。</p>
            <p v-else class="note">两个独立的判官模型分别判断每个回答对每条命题的立场，意见不一致的不计；再按立场把回答聚成几拨。共识：每一方表了态的回答里至少六成支持。摘要可能截断原意，搜索结果偏向高赞，不代表全体用户。</p>
            <button class="btn ghost small" @click="emit('read')">展开成阅读视图 →</button>
          </template>
        </template>
      </div>
    </div>
    </div>
  </aside>
</template>

<style scoped>
.side { position: absolute; left: 0; top: 0; bottom: 0; width: 340px; z-index: 6; display: flex;
  background: rgba(var(--bg), .94); border-right: 1px solid var(--line);
  animation: slide .7s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes slide { from { transform: translateX(-30px); opacity: 0; } }
.side.collapsed { width: 40px; }
.fold { all: unset; cursor: pointer; position: absolute; right: -13px; top: 74px; width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center;
  background: var(--paper); border: 1px solid var(--line); color: var(--ink-2); font-size: 14px; z-index: 2; }
.fold:hover { color: var(--ink); border-color: var(--ink-3); }
.rail { writing-mode: vertical-rl; color: var(--ink-3); margin: 120px auto 0; cursor: pointer; letter-spacing: .1em; }
.clip { overflow: hidden; width: 100%; height: 100%; display: flex; }
.inner { display: flex; flex-direction: column; min-width: 340px; width: 100%; padding-top: 66px; }
.full .inner { min-width: 0; }
.head { padding: 0 20px 14px; border-bottom: 1px solid var(--line); }
h1 { font-size: 17px; font-weight: 500; line-height: 1.45; margin: 6px 0; }
.one { margin: 4px 0 12px; }
.nums { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 11px; color: var(--ink-3); }
.nums b { color: var(--ink); font-weight: 500; font-size: 13px; }
.tabs { display: flex; border-bottom: 1px solid var(--line); }
.tab { all: unset; cursor: pointer; flex: 1; text-align: center; padding: 10px 0; font-size: 13px; color: var(--ink-3); position: relative; }
.tab.on { color: var(--ink); }
.tab.on::after { content: ""; position: absolute; left: 20%; right: 20%; bottom: -1px; height: 1px; background: var(--ink); }
.tab:hover { color: var(--ink); }
.body { flex: 1; overflow-y: auto; padding: 8px 12px 24px; }
.item { all: unset; box-sizing: border-box; display: flex; flex-direction: column; gap: 6px; width: 100%; padding: 12px 10px; border-radius: 4px; cursor: pointer;
  border: 1px solid transparent; transition: background .2s, border-color .2s; }
.item:hover { background: rgba(var(--hi), .04); }
.item.on { background: rgba(var(--hi), .05); border-color: rgba(var(--hi), .16); }
.item.static { cursor: default; }
.item.static:hover { background: none; }
.row1 { display: flex; align-items: center; gap: 8px; }
.row1 b { font-weight: 500; font-size: 15px; }
.row1 .go { margin-left: auto; color: var(--ink-3); opacity: 0; transition: opacity .2s; }
.item:hover .go { opacity: 1; }
.dot { width: 8px; height: 8px; border-radius: 50%; flex: none; }
.dim { color: var(--ink-3); font-size: 11px; }
.sig { font-size: 12.5px; color: var(--ink-2); line-height: 1.6; padding-left: 16px; position: relative; }
.sig::before { content: "—"; position: absolute; left: 0; color: var(--ink-3); }
.txt { font-size: 14px; line-height: 1.6; }
.bar { display: grid; grid-template-columns: 5.5em 1fr 3em; align-items: center; gap: 8px; font-size: 11px; }
.meter { height: 2px; background: var(--line); position: relative; }
.meter span { position: absolute; inset: 0 auto 0 0; background: var(--ink-2); }
.link { all: unset; cursor: pointer; align-self: flex-start; font-size: 11px; color: var(--ink-3); }
.link:hover { color: var(--ink); }
.arg { display: flex; flex-direction: column; gap: 3px; font-size: 13px; color: var(--ink-2); line-height: 1.65; border-left: 2px solid var(--line); padding-left: 10px; }
.arg .mono { font-size: 11px; color: var(--ink); }
.arg.support { border-left-color: var(--sup); }
.arg.oppose { border-left-color: var(--opp); }
.arg.check { border-left-color: var(--ink-3); }
.band { display: grid; grid-template-columns: 6em 1fr; gap: 2px 10px; padding: 8px 10px; border-bottom: 1px solid var(--line); font-size: 12px; }
.doms { grid-column: 1 / -1; display: flex; gap: 10px; font-size: 12px; }
.doms i { font-style: normal; }
.sub { margin: 18px 10px 8px; }
.pred { margin-bottom: 8px; }
.note { font-size: 12.5px; color: var(--ink-2); line-height: 1.7; margin: 10px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; padding: 0 10px; }
.chips .chip { font-size: 12px; }
.btn.small { margin: 14px 10px; padding: 6px 12px; font-size: 13px; }

/* 推荐透镜 */
.conds { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 10px 10px; }
.conds .chip.on { color: var(--ink); border-color: var(--ink-2); }
/* 攻略透镜 */
.station.checked b { text-decoration: line-through; color: var(--ink-3); }
.chk { all: unset; box-sizing: border-box; cursor: pointer; width: 16px; height: 16px; flex: none; border: 1px solid var(--ink-3); border-radius: 3px;
  display: grid; place-items: center; font-size: 11px; color: var(--sup); }
.chk[aria-pressed="true"] { border-color: var(--sup); background: rgba(var(--sup-rgb), .12); }
.label.sub { margin: 14px 10px 4px; }
/* 口碑透镜 */
.pol { font-size: 10px; color: var(--camp-b); border: 1px solid rgba(var(--camp-b-rgb), .45); padding: 0 5px; }
.pn { display: flex; width: 160px; height: 3px; background: rgba(var(--fg), .1); }
.pn.wide { flex: 1; width: auto; height: 6px; }
.pn .s { background: var(--sup); } .pn .o { background: var(--opp); }
.quote { all: unset; cursor: pointer; display: flex; flex-direction: column; gap: 3px; padding: 6px 10px; border-left: 2px solid var(--sup); font-size: 13px; line-height: 1.6; color: var(--ink-2); }
.quote.criticism { border-left-color: var(--opp); }
.quote:hover { color: var(--ink); background: rgba(var(--hi), .03); }
.tband { display: grid; grid-template-columns: 70px 1fr 90px; gap: 10px; align-items: center; padding: 8px 10px; font-size: 12px; }
/* 阅读视图开头的答案卡 */
.ans { list-style: none; margin: 10px 0 4px; padding: 0; display: grid; gap: 10px; max-width: 52em; }
.ans li { display: grid; grid-template-columns: 44px 1fr; gap: 12px; align-items: start; }
.ans .at { --k: var(--sup); font-size: 10.5px; text-align: center; padding: 2px 0; margin-top: 3px; color: var(--k); border: 1px solid color-mix(in srgb, var(--k) 45%, transparent); }
.ans .k-crux .at, .ans .k-split .at { --k: var(--camp-b); }
.ans .k-majority .at, .ans .k-overall .at { --k: var(--camp-a); }
.ans .k-criticism .at { --k: var(--opp); }
.ans p { margin: 0; font-size: 15.5px; line-height: 1.65; color: var(--ink); }
.ans .as { display: flex; flex-wrap: wrap; gap: 4px 10px; font-size: 11px; color: var(--ink-3); margin-top: 3px; }
.ans .src { all: unset; cursor: pointer; color: var(--ink-2); }
.ans .src:hover { color: var(--ink); text-decoration: underline; }
/* 阅读视图：侧栏铺满整屏，不透明底避免星图标签透出，内容居中成一栏宽版 */
.side.full { width: 100%; background: var(--paper); border-right: 0; }
.full .inner { padding-top: 0; overflow-y: auto; overflow-x: hidden; height: 100%; }
.full .body { flex: none; overflow: visible; }
/* 栏目条全宽，停在悬浮页头下方；停住后上方补一块整宽底色，盖住滚上去的内容 */
.side.full .tabs { position: sticky; top: 58px; z-index: 3; max-width: none; padding-inline: max(24px, calc((100% - 1080px) / 2));
  background: var(--panel); }
.full .tabs::before { content: ""; position: absolute; left: 0; right: 0; bottom: 100%; height: 58px; background: var(--panel); opacity: 0; pointer-events: none; }
.full .tabs.stuck::before { opacity: 1; }
.full .tabs.stuck { box-shadow: 0 10px 24px -12px rgba(var(--shadow-rgb), .8); }
.full .head, .full .tabs, .full .body { width: 100%; max-width: 1080px; margin: 0 auto; }
.full .head { padding: 80px 24px 18px; }
.full h1 { font-size: clamp(22px, 2.4vw, 30px); }
.full .one { font-size: 15px; }
.full .tabs { border-bottom: 1px solid var(--line); }
.full .tab { font-size: 14px; padding: 12px 0; }
.full .body { padding: 18px 24px 80px; }
.full .item { padding: 14px 12px; }
.date { margin-left: auto; }
.notice { font-size: 13px; color: var(--ink-2); border-left: 2px solid var(--line); padding: 4px 12px; margin: 10px 0 0; }
.notice.pending { border-left-color: var(--sup); }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; }
.stack { display: grid; gap: 22px; }
.method p { font-size: 13.5px; color: var(--ink-2); line-height: 1.8; margin: 8px 10px; max-width: 46em; }
.side { transition: width .55s cubic-bezier(.65, 0, .35, 1), background .4s; }

@media (max-width: 760px) {
  .side.full { top: 0; height: auto; border-radius: 0; }
  .side { top: auto; right: 0; width: auto; height: 56vh; border-right: 0; border-top: 1px solid var(--line); border-radius: 10px 10px 0 0; }
  .side.collapsed { width: auto; height: 44px; }
  .fold { right: 14px; top: 10px; transform: rotate(90deg); }
  .rail { writing-mode: horizontal-tb; margin: 12px 18px; }
  .inner { min-width: 0; padding-top: 14px; }
}
</style>
