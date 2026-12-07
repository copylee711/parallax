<script setup lang="ts">
// 追问抽屉（规格 03 §5.7、02 §I）：在这张星图上继续问。以本议题的分析结果和回答为主要参考作答，
// [s3] 是本议题回答的编号，点开是知乎原回答；组件与快答共用 QuickWidget。
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import type { QuickSource, QuickWidget as QW, Topic } from '../api'
import { ApiError, askStream } from '../api'
import QuickWidget from './QuickWidget.vue'

const props = defineProps<{ topic: Topic }>()
const emit = defineEmits<{ close: [] }>()

interface Turn { q: string; body: string; widgets: QW[]; phase: 'wait' | 'write' | 'done' | 'error'; error: string }
const turns = reactive<Turn[]>([])
const sources = ref<Record<string, QuickSource>>({})
const input = ref('')
const box = ref<HTMLTextAreaElement>()
const log = ref<HTMLElement>()
const hovered = ref<string | null>(null)
let abort: AbortController | null = null

const busy = computed(() => turns.some(t => t.phase === 'wait' || t.phase === 'write'))
const PRESETS = computed(() => props.topic.cruxes.length
  ? ['双方最根本的分歧是什么？', '哪一方的事实依据更强？', '这个问题这些年怎么变的？']
  : ['大家最认同的是哪几点？', '有哪些不同的声音？', '这个问题这些年怎么变的？'])

type Seg = { t: 'text'; v: string } | { t: 'cite'; id: string } | { t: 'b'; v: string }
function segs(p: string): Seg[] {
  const out: Seg[] = []
  const re = /\[(s\d+)\]|\*\*(.+?)\*\*/g
  let last = 0
  let m: RegExpExecArray | null
  while ((m = re.exec(p))) {
    if (m.index > last) out.push({ t: 'text', v: p.slice(last, m.index) })
    if (m[1]) { if (sources.value[m[1]]) out.push({ t: 'cite', id: m[1] }) }
    else out.push({ t: 'b', v: m[2] })
    last = re.lastIndex
  }
  if (last < p.length) out.push({ t: 'text', v: p.slice(last).replace(/\[s\d*$/, '') })
  return out
}
const paras = (t: Turn) => t.body.split('\n').map(p => p.trim()).filter(Boolean)
const after = (t: Turn, i: number) => t.widgets.filter(w => w.after === i)
const tail = (t: Turn) => t.widgets.filter(w => w.after > paras(t).length)

function scrollDown() { nextTick(() => log.value?.scrollTo({ top: log.value.scrollHeight, behavior: 'smooth' })) }

async function send(text?: string) {
  const q = (text ?? input.value).trim()
  if (q.length < 2 || busy.value) return
  input.value = ''
  const history = turns.filter(t => t.phase === 'done').slice(-4)
    .flatMap(t => [{ role: 'user' as const, content: t.q }, { role: 'assistant' as const, content: t.body }])
  const turn = reactive<Turn>({ q, body: '', widgets: [], phase: 'wait', error: '' })
  turns.push(turn)
  scrollDown()
  abort = new AbortController()
  try {
    await askStream(props.topic.id, q, history, (type, d) => {
      if (type === 'sources') { sources.value = Object.fromEntries((d.items as QuickSource[]).map(s => [s.id, s])); turn.phase = 'write' }
      else if (type === 'delta') { turn.body += d.text; scrollDown() }
      else if (type === 'widget') { turn.widgets.push(d); scrollDown() }
      else if (type === 'done') turn.phase = 'done'
      else if (type === 'error') { turn.phase = 'error'; turn.error = d.message }
    }, abort.signal)
    if (turn.phase === 'wait' || turn.phase === 'write') {
      if (abort.signal.aborted) return
      turn.phase = 'error'; turn.error = '连接中断了，再问一次试试。'
    }
  } catch (e) {
    turn.phase = 'error'
    turn.error = e instanceof ApiError ? e.message : '出了点问题，请稍后再试。'
  }
  nextTick(() => box.value?.focus())
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send() }
}
function onEsc(e: KeyboardEvent) { if (e.key === 'Escape') emit('close') }
onMounted(() => { addEventListener('keydown', onEsc); box.value?.focus() })
onBeforeUnmount(() => { removeEventListener('keydown', onEsc); abort?.abort() })
</script>

<template>
  <aside class="ask" role="dialog" aria-label="追问">
    <header class="hd">
      <span class="mono">ask › 在这张图上追问</span>
      <button type="button" class="x mono" aria-label="关闭追问" @click="emit('close')"><span class="esc">esc </span>✕</button>
    </header>

    <div ref="log" class="log">
      <div v-if="!turns.length" class="intro">
        <p>以这张图里的 {{ topic.summary.answer_count }} 条回答为参考作答：出自回答的说法都标着出处，点开是知乎原回答；图外的一般经验会注明。</p>
        <button v-for="p in PRESETS" :key="p" type="button" class="preset" @click="send(p)">{{ p }}</button>
      </div>
      <section v-for="(t, k) in turns" :key="k" class="turn">
        <p class="q">{{ t.q }}</p>
        <div class="a" :class="{ writing: t.phase === 'write' }">
          <p v-if="t.phase === 'wait'" class="mono dim">正在翻这张图…</p>
          <QuickWidget v-for="w in after(t, 0)" :key="w.id" :w="w" :sources="sources" @hover="hovered = $event" />
          <template v-for="(p, i) in paras(t)" :key="i">
            <p>
              <template v-for="(s, j) in segs(p)" :key="j">
                <a v-if="s.t === 'cite'" class="cite mono" :class="{ on: hovered === s.id }" :href="sources[s.id].url" target="_blank" rel="noopener"
                   :title="`${sources[s.id].author || '匿名'}：${sources[s.id].text}`">{{ s.id.slice(1) }}</a>
                <b v-else-if="s.t === 'b'">{{ s.v }}</b>
                <template v-else>{{ s.v }}</template>
              </template>
            </p>
            <QuickWidget v-for="w in after(t, i + 1)" :key="w.id" :w="w" :sources="sources" @hover="hovered = $event" />
          </template>
          <QuickWidget v-for="w in tail(t)" :key="w.id" :w="w" :sources="sources" @hover="hovered = $event" />
          <p v-if="t.phase === 'error'" class="err" role="alert">{{ t.error }}</p>
        </div>
      </section>
    </div>

    <form class="in" @submit.prevent="send()">
      <textarea ref="box" v-model="input" rows="2" maxlength="200" placeholder="比如：支持的一方主要是什么人？" :disabled="busy" @keydown="onKey" />
      <button class="btn" type="submit" :disabled="busy || input.trim().length < 2">问</button>
    </form>
    <p class="foot mono">AI 以本图回答为参考作答，可能有误；点编号看原回答</p>
  </aside>
</template>

<style scoped>
.ask { position: fixed; top: 60px; right: 12px; bottom: 12px; width: min(440px, calc(100vw - 24px)); z-index: 55; display: flex; flex-direction: column;
  background: rgba(var(--bg2), .9); border: 1px solid rgba(var(--fg), .16); border-radius: 8px; backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
  box-shadow: 0 12px 48px rgba(0, 0, 0, .35); animation: slide .45s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes slide { from { opacity: 0; transform: translateX(24px); } }
@media (prefers-reduced-motion: reduce) { .ask { animation: none; } }
.hd { display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; border-bottom: 1px solid var(--line); font-size: 11.5px; color: var(--ink-3); }
.x { all: unset; cursor: pointer; font-size: 11px; color: var(--ink-3); }
.x:hover { color: var(--ink); }
.x:focus-visible { outline: 1px solid var(--ink-2); outline-offset: 2px; }
.log { flex: 1; overflow-y: auto; padding: 14px 16px; }
.intro p { margin: 0 0 14px; font-size: 13.5px; line-height: 1.7; color: var(--ink-2); }
.preset { display: block; width: 100%; text-align: left; margin-bottom: 8px; padding: 9px 12px; border-radius: 6px; cursor: pointer; font: inherit; font-size: 13.5px;
  color: var(--ink); background: rgba(var(--hi), .03); border: 1px solid var(--line); transition: border-color .2s, background .2s; }
.preset:hover { border-color: var(--camp-a); background: rgba(var(--camp-a-rgb), .08); }
.turn { margin-bottom: 22px; }
.q { margin: 0 0 10px; padding: 8px 12px; border-radius: 6px; background: rgba(var(--hi), .06); font-size: 14px; color: var(--ink); }
.a { font-size: 14px; line-height: 1.8; }
.a p { margin: 0 0 10px; color: var(--ink-2); }
.a p:first-of-type { color: var(--ink); }
.a b { color: var(--ink); font-weight: 500; }
.a.writing > p:last-of-type::after { content: ''; display: inline-block; width: 6px; height: 6px; margin-left: 4px; border-radius: 50%;
  background: var(--ink); box-shadow: 0 0 8px 2px rgba(var(--fg), .5); animation: blink 1s steps(2) infinite; vertical-align: middle; }
@keyframes blink { 50% { opacity: .15; } }
.dim { color: var(--ink-3) !important; font-size: 12px; }
.cite { display: inline-grid; place-items: center; min-width: 17px; height: 17px; padding: 0 4px; margin: 0 2px; border-radius: 9px; border: 1px solid var(--line);
  font-size: 10px; color: var(--ink-3); text-decoration: none; vertical-align: 2px; line-height: 1; }
.cite:hover, .cite.on { border-color: var(--camp-a); color: var(--ink); background: rgba(var(--camp-a-rgb), .12); }
.err { color: var(--opp) !important; }
.in { display: flex; gap: 8px; align-items: flex-end; padding: 10px 12px 4px; border-top: 1px solid var(--line); }
.in textarea { flex: 1; resize: none; font: inherit; font-size: 14px; line-height: 1.5; padding: 8px 10px; border-radius: 6px; color: var(--ink);
  background: rgba(var(--hi), .04); border: 1px solid var(--line); }
.in textarea:focus { outline: none; border-color: var(--camp-a); }
.in .btn { padding: 8px 16px; }
.foot { margin: 0; padding: 4px 14px 10px; font-size: 10.5px; color: var(--ink-3); }
@media (max-width: 760px) { .ask { top: auto; height: 78vh; left: 8px; right: 8px; width: auto; bottom: 8px; } .esc { display: none; } }
</style>
