<script setup lang="ts">
// 探索模式的侧栏（规格 05 §4）：原来在星图下方的详情都收进这里，分五栏：星球、共识、分歧、时间、更多。
// 点一条共识或分歧，星图换成那条命题的"视角"（认同/不认同上色），镜头不动；点星球名，镜头飞过去。
// 侧栏可以收起成一条窄边，把整屏留给星图；窄屏上变成底部抽屉。完整的长页面在"阅读视图"。
import { computed, ref } from 'vue'
import type { Topic } from '../api'
import type { Stage } from '../lib/starScene'
import { shortVotes } from '../lib/rng'
import OneLiner from './OneLiner.vue'

const props = defineProps<{ topic: Topic; lens: string; collapsed: boolean }>()
const emit = defineEmits<{ lens: [s: Stage | null, key: string]; fly: [camp: number]; prop: [id: string]; read: []; toggle: [] }>()

const CAMP_COLORS = ['#56d4dd', '#f0883e', '#a371f7', '#e3b341']
const KIND: Record<string, string> = { fact: '事实之争', value: '取舍不同', definition: '说法不同', prediction: '对未来的判断' }
const TABS = [['planets', '星球'], ['common', '共识'], ['fault', '分歧'], ['time', '时间'], ['more', '更多']] as const
const tab = ref<(typeof TABS)[number][0]>('planets')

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

function pick(key: string, s: Stage) {
  if (props.lens === key) emit('lens', null, '')
  else emit('lens', s, key)
}
</script>

<template>
  <aside class="side" :class="{ collapsed }">
    <button class="fold mono" :aria-label="collapsed ? '展开侧栏' : '收起侧栏'" @click="emit('toggle')">{{ collapsed ? '›' : '‹' }}</button>
    <div v-if="collapsed" class="rail mono" @click="emit('toggle')">details</div>

    <div v-else class="inner">
      <header class="head">
        <div class="label">topic · {{ t.id }}</div>
        <h1>{{ t.question }}</h1>
        <OneLiner v-if="t.summary.one_liner" class="one" :text="t.summary.one_liner" />
        <div class="nums mono">
          <span><b>{{ t.summary.answer_count }}</b> answers</span>
          <span><b>{{ t.camps.length }}</b> planets</span>
          <span><b>{{ t.summary.consensus_count }}</b> common</span>
          <span><b>{{ t.summary.crux_count }}</b> faults</span>
        </div>
      </header>

      <nav class="tabs" role="tablist">
        <button v-for="[k, name] in TABS" :key="k" role="tab" :aria-selected="tab === k" class="tab" :class="{ on: tab === k }" @click="tab = k">
          {{ name }}
        </button>
      </nav>

      <div class="body">
        <template v-if="tab === 'planets'">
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

        <template v-else-if="tab === 'fault'">
          <p v-if="!t.cruxes.length" class="note">没有找到明显的分歧。</p>
          <div v-for="c in t.cruxes" :key="c.proposition" class="item" :class="{ on: lens === 'x' + c.proposition }" role="button" tabindex="0"
               @click="pick('x' + c.proposition, { kind: 'crux', prop: c.proposition })" @keydown.enter="pick('x' + c.proposition, { kind: 'crux', prop: c.proposition })">
            <span class="mono dim">{{ KIND[c.kind] ?? c.kind }}</span>
            <span class="txt">{{ c.question }}</span>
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
            <div v-for="p in preds" :key="p.id" class="item static">
              <span class="mono dim">{{ p.made_in }} · {{ p.backers }} 人这么说</span>
              <span class="txt">{{ p.claim }}</span>
              <span class="verdict mono">{{ p.verdict }}</span>
              <span v-if="p.note" class="sig">{{ p.note }}</span>
            </div>
          </template>
        </template>

        <template v-else>
          <div v-if="others.length" class="label sub">other claims</div>
          <div class="chips"><button v-for="p in others" :key="p.id" class="chip" @click="emit('prop', p.id)">{{ p.text }}</button></div>
          <div class="label sub">coverage</div>
          <p class="note">检索 {{ t.coverage.searches_used }} 次，读到 {{ t.summary.answer_count }} 个回答的摘要，归纳出 {{ t.summary.proposition_count }} 条命题。{{ t.coverage.saturated ? '再搜也很少有新说法了。' : '还没搜到饱和，可能有没看到的说法。' }}</p>
          <div class="label sub">method</div>
          <p class="note">两个独立的判官模型分别判断每个回答对每条命题的立场，意见不一致的不计；再按立场把回答聚成几拨。共识：每一方表了态的回答里至少六成支持。摘要可能截断原意，搜索结果偏向高赞，不代表全体用户。</p>
          <button class="btn ghost small" @click="emit('read')">阅读视图：完整长页 →</button>
        </template>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.side { position: absolute; left: 0; top: 0; bottom: 0; width: 340px; z-index: 6; display: flex;
  background: rgba(10, 12, 16, .82); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px); border-right: 1px solid var(--line);
  transition: width .45s cubic-bezier(.16, 1, .3, 1); animation: slide .7s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes slide { from { transform: translateX(-30px); opacity: 0; } }
.side.collapsed { width: 40px; }
.fold { all: unset; cursor: pointer; position: absolute; right: -13px; top: 74px; width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center;
  background: var(--paper); border: 1px solid var(--line); color: var(--ink-2); font-size: 14px; z-index: 2; }
.fold:hover { color: var(--ink); border-color: var(--ink-3); }
.rail { writing-mode: vertical-rl; color: var(--ink-3); margin: 120px auto 0; cursor: pointer; letter-spacing: .1em; }
.inner { display: flex; flex-direction: column; min-width: 0; width: 100%; padding-top: 66px; }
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
.item:hover { background: rgba(240, 246, 252, .04); }
.item.on { background: rgba(240, 246, 252, .05); border-color: rgba(240, 246, 252, .16); }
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
.verdict { font-size: 11px; color: var(--ink); }
.note { font-size: 12.5px; color: var(--ink-2); line-height: 1.7; margin: 10px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; padding: 0 10px; }
.chips .chip { font-size: 12px; }
.btn.small { margin: 14px 10px; padding: 6px 12px; font-size: 13px; }

@media (max-width: 760px) {
  .side { top: auto; right: 0; width: auto; height: 56vh; border-right: 0; border-top: 1px solid var(--line); border-radius: 10px 10px 0 0; }
  .side.collapsed { width: auto; height: 44px; }
  .fold { right: 14px; top: 10px; transform: rotate(90deg); }
  .rail { writing-mode: horizontal-tb; margin: 12px 18px; }
  .inner { padding-top: 14px; }
}
</style>
