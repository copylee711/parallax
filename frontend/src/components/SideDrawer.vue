<script setup lang="ts">
// 右侧抽屉：命题详情（各阵营支持率 + 支持/反对的代表回答，分页）或单个回答详情（对各命题的立场）。
// 样式是星图里 HUD 卡片的放大版：深色玻璃、细线、等宽小标题，标题打字吐出（规格 05 §4）。
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Answer, Proposition, Topic } from '../api'
import { pct, TYPE_LABEL } from '../api'
import { campRate, orderedCamps } from '../lib/geo'
import AnswerCard from './AnswerCard.vue'
import TypeText from './TypeText.vue'

const props = defineProps<{ topic: Topic; prop: string | null; answer: string | null }>()
const emit = defineEmits<{ close: []; select: [id: string]; answer: [id: string] }>()

const p = computed<Proposition | null>(() => props.topic.propositions.find(x => x.id === props.prop) ?? null)
const a = computed<Answer | null>(() => props.topic.answers.find(x => x.id === props.answer) ?? null)
const camps = computed(() => orderedCamps(props.topic))
const campName = (id: string | null) => props.topic.camps.find(c => c.id === id)?.label ?? ''

const kind = computed(() => {
  if (!p.value) return ''
  if (props.topic.consensus.includes(p.value.id)) return '两颗星球都认的'
  if (props.topic.cruxes.some(c => c.proposition === p.value!.id)) return '分歧点'
  return '其他说法'
})

// 代表回答：按命题与立场筛选，按赞同与权威排序；先显示 4 条，可展开
const PAGE = 4
const shown = ref<Record<'sup' | 'opp', number>>({ sup: PAGE, opp: PAGE })
watch(() => props.prop, () => { shown.value = { sup: PAGE, opp: PAGE } })
const list = (want: 1 | -1) => computed(() => (p.value
  ? props.topic.answers.filter(x => x.stances[p.value!.id] === want)
      .sort((x, y) => y.authority - x.authority || y.votes - x.votes)
  : []))
const sup = list(1)
const opp = list(-1)

const stancesOfAnswer = computed(() => {
  if (!a.value) return []
  return Object.entries(a.value.stances).map(([pid, s]) => ({ p: props.topic.propositions.find(x => x.id === pid)!, s }))
    .filter(x => x.p)
})

function onKey(e: KeyboardEvent) { if (e.key === 'Escape') emit('close') }
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <aside :key="(prop ?? '') + (answer ?? '')" class="drawer" aria-live="polite">
    <i class="c tl" /><i class="c bl" />
    <div class="sig mono"><i />{{ p ? 'signal · proposition' : 'signal · answer' }}</div>
    <button class="close" aria-label="关闭" @click="emit('close')">×</button>

    <template v-if="p">
      <div class="tag sans">{{ kind }} · {{ TYPE_LABEL[p.type] }}</div>
      <h2><TypeText :text="p.text" :cps="30" /></h2>
      <p class="sans small muted">{{ p.stated_by }} 个回答表了态：{{ p.support }} 个支持，{{ p.oppose }} 个反对。</p>
      <table v-if="camps.length >= 2" class="rates sans">
        <tbody>
          <tr v-for="c in camps" :key="c.id">
            <th>{{ c.label }}<small>{{ p.by_camp[c.id]?.stated ?? 0 }} 个表了态</small></th>
            <td v-if="campRate(p, c.id) == null" colspan="2" class="faint">表态太少，不计</td>
            <template v-else>
              <td><span class="bar s" :style="{ width: (campRate(p, c.id) ?? 0) * 56 + 'px' }" />{{ pct(campRate(p, c.id)) }} 支持</td>
              <td><span class="bar o" :style="{ width: (campRate(p, c.id, 'oppose') ?? 0) * 56 + 'px' }" />{{ pct(campRate(p, c.id, 'oppose')) }} 反对</td>
            </template>
          </tr>
        </tbody>
      </table>
      <p v-if="p.type === 'value' && kind === '分歧点'" class="note">这是取舍不同，不是谁对谁错。</p>
      <p v-if="p.stated_by < 8" class="note">表态的回答不多，这条结论可能不稳。</p>

      <h3>支持（{{ sup.length }}）</h3>
      <AnswerCard v-for="x in sup.slice(0, shown.sup)" :key="x.id" :a="x" tone="sup" compact />
      <button v-if="sup.length > shown.sup" class="more sans" @click="shown.sup += 8">再看 {{ Math.min(8, sup.length - shown.sup) }} 条</button>
      <p v-if="!sup.length" class="faint small">没有回答明确支持。</p>

      <h3>反对（{{ opp.length }}）</h3>
      <AnswerCard v-for="x in opp.slice(0, shown.opp)" :key="x.id" :a="x" tone="opp" compact />
      <button v-if="opp.length > shown.opp" class="more sans" @click="shown.opp += 8">再看 {{ Math.min(8, opp.length - shown.opp) }} 条</button>
      <p v-if="!opp.length" class="faint small">没有回答明确反对。</p>
    </template>

    <template v-else-if="a">
      <div class="tag sans">一个回答<template v-if="campName(a.camp)"> · 属于「{{ campName(a.camp) }}」</template></div>
      <h2 class="atitle"><TypeText :text="a.title.replace(/ - 知乎$/, '')" :cps="34" /></h2>
      <AnswerCard :a="a" />
      <h3>它对这些说法的态度</h3>
      <button v-for="x in stancesOfAnswer" :key="x.p.id" class="stance sans" :class="x.s === 1 ? 'sup' : 'opp'"
              @click="emit('select', x.p.id)">
        <span class="lab">{{ x.s === 1 ? '支持' : '反对' }}</span>{{ x.p.text }}
      </button>
      <p v-if="!stancesOfAnswer.length" class="faint small">这个回答没有对归纳出的说法明确表态。</p>
    </template>
  </aside>
</template>

<style scoped>
.drawer {
  position: fixed; top: 60px; right: 12px; bottom: 12px; width: min(440px, calc(100vw - 24px)); overflow: auto; z-index: 50;
  background: rgba(var(--bg2), .86); backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
  border: 1px solid rgba(var(--fg), .14); border-radius: 4px; padding: 20px 24px 60px;
  box-shadow: 0 0 60px rgba(var(--shadow-rgb), .5); animation: open .5s cubic-bezier(.16, 1, .3, 1) both;
}
@keyframes open { from { opacity: 0; clip-path: inset(0 0 0 100%); transform: translateX(16px); } to { opacity: 1; clip-path: inset(0 0 0 0); } }
.drawer .c { position: absolute; width: 12px; height: 12px; border: 0 solid var(--ink-2); left: -1px; }
.drawer .tl { top: -1px; border-width: 1px 0 0 1px; } .drawer .bl { bottom: -1px; border-width: 0 0 1px 1px; }
.sig { font-size: 11px; color: var(--ink-3); display: flex; align-items: center; gap: 6px; margin-bottom: 10px; }
.sig i { width: 6px; height: 6px; border-radius: 50%; background: var(--sup); box-shadow: 0 0 6px var(--sup); animation: blink 1.4s ease-in-out infinite; }
@keyframes blink { 50% { opacity: .3; } }
.drawer::-webkit-scrollbar { width: 6px; }
h2 { font-size: 20px; line-height: 1.55; margin: 8px 0 8px; }
.atitle { font-size: 17px; }
h3 { font: 500 11px var(--mono); color: var(--ink-3); margin: 24px 0 6px; letter-spacing: .04em; text-transform: lowercase; border-top: 1px solid var(--line); padding-top: 12px; }
.tag { font: 11px var(--mono); color: var(--ink-3); letter-spacing: .02em; }
.small { font-size: 13px; }
.close { all: unset; position: absolute; right: 16px; top: 12px; font-size: 26px; cursor: pointer; color: var(--ink-3); line-height: 1; }
.close:hover { color: var(--ink); }
.rates { width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 6px; }
.rates th { text-align: left; font-weight: 600; padding: 7px 0; width: 38%; }
.rates th small { display: block; font-weight: 400; color: var(--ink-3); }
.rates td { padding: 6px 4px; color: var(--ink-2); white-space: nowrap; }
.bar { display: inline-block; height: 7px; margin-right: 5px; vertical-align: middle; min-width: 1px; }
.bar.s { background: var(--sup); } .bar.o { background: var(--opp); }
.note { font-size: 13px; color: var(--ink-2); border-left: 2px solid var(--ink-3); padding-left: 9px; margin: 12px 0; }
.more { all: unset; cursor: pointer; font-size: 12px; color: var(--sup); padding: 4px 0; }
.stance { all: unset; cursor: pointer; display: block; font-size: 13px; padding: 6px 0; border-bottom: 1px dashed var(--paper-2); line-height: 1.6; }
.stance:hover { color: var(--ink); text-decoration: underline; }
.lab { display: inline-block; font-size: 11px; padding: 0 5px; margin-right: 8px; border-radius: 2px; color: var(--card); }
.stance.sup .lab { background: var(--sup); } .stance.opp .lab { background: var(--opp); }
@media (max-width: 760px) { .drawer { top: auto; height: 78vh; left: 8px; right: 8px; width: auto; bottom: 8px; } }
</style>
