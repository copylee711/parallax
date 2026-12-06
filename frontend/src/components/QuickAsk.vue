<script setup lang="ts">
// 快答里追问（规格 07 §5）：快答写完后接在正文下方。只依据这次快答的来源表作答，
// 引用编号与页面右侧来源栏共用；组件与快答共用 QuickWidget。
import { computed, nextTick, onBeforeUnmount, reactive, ref } from 'vue'
import type { QuickSource, QuickWidget as QW } from '../api'
import { ApiError, quickAskStream } from '../api'
import QuickWidget from './QuickWidget.vue'

const props = defineProps<{ qid: string; lens?: string; sources: Record<string, QuickSource>; hovered: string | null }>()
const emit = defineEmits<{ hover: [id: string | null] }>()

interface Turn { q: string; body: string; widgets: QW[]; phase: 'wait' | 'write' | 'done' | 'error'; error: string }
const turns = reactive<Turn[]>([])
const input = ref('')
const box = ref<HTMLTextAreaElement>()
let abort: AbortController | null = null

const busy = computed(() => turns.some(t => t.phase === 'wait' || t.phase === 'write'))
const LENS_PRESET: Record<string, string> = {
  debate: '两边最根本的分歧在哪？', review: '最常见的槽点是什么？', pick: '预算有限的话选哪个？', guide: '新手第一步该做什么？',
}
const presets = computed(() => [LENS_PRESET[props.lens ?? ''] ?? '能举个具体的例子吗？', '有没有不同的声音？', '如果是我，该怎么做？'])

type Seg = { t: 'text'; v: string } | { t: 'cite'; id: string } | { t: 'b'; v: string }
function segs(p: string): Seg[] {
  const out: Seg[] = []
  const re = /\[(s\d+)\]|\*\*(.+?)\*\*/g
  let last = 0
  let m: RegExpExecArray | null
  while ((m = re.exec(p))) {
    if (m.index > last) out.push({ t: 'text', v: p.slice(last, m.index) })
    if (m[1]) { if (props.sources[m[1]]) out.push({ t: 'cite', id: m[1] }) }
    else out.push({ t: 'b', v: m[2] })
    last = re.lastIndex
  }
  if (last < p.length) out.push({ t: 'text', v: p.slice(last).replace(/\[s\d*$/, '') })
  return out
}
const paras = (t: Turn) => t.body.split('\n').map(p => p.trim()).filter(Boolean)
const after = (t: Turn, i: number) => t.widgets.filter(w => w.after === i)
const tail = (t: Turn) => t.widgets.filter(w => w.after > paras(t).length)

async function send(text?: string) {
  const q = (text ?? input.value).trim()
  if (q.length < 2 || busy.value) return
  input.value = ''
  const history = turns.filter(t => t.phase === 'done').slice(-4)
    .flatMap(t => [{ role: 'user' as const, content: t.q }, { role: 'assistant' as const, content: t.body }])
  const turn = reactive<Turn>({ q, body: '', widgets: [], phase: 'wait', error: '' })
  turns.push(turn)
  abort = new AbortController()
  try {
    await quickAskStream(props.qid, q, history, (type, d) => {
      if (type === 'sources') turn.phase = 'write'
      else if (type === 'delta') turn.body += d.text
      else if (type === 'widget') turn.widgets.push(d)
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
  nextTick(() => box.value?.focus({ preventScroll: true }))
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send() }
}
onBeforeUnmount(() => abort?.abort())
</script>

<template>
  <section class="qask" aria-label="追问">
    <section v-for="(t, k) in turns" :key="k" class="turn">
      <p class="q"><span class="mono">追问</span>{{ t.q }}</p>
      <div class="a" :class="{ writing: t.phase === 'write' }">
        <p v-if="t.phase === 'wait'" class="mono dim">正在翻这次的来源…</p>
        <QuickWidget v-for="w in after(t, 0)" :key="w.id" :w="w" :sources="sources" @hover="emit('hover', $event)" />
        <template v-for="(p, i) in paras(t)" :key="i">
          <p>
            <template v-for="(s, j) in segs(p)" :key="j">
              <a v-if="s.t === 'cite'" class="cite mono" :class="{ on: hovered === s.id }" :href="sources[s.id].url" target="_blank" rel="noopener"
                 :title="sources[s.id].title" @mouseenter="emit('hover', s.id)" @mouseleave="emit('hover', null)">{{ s.id.slice(1) }}</a>
              <b v-else-if="s.t === 'b'">{{ s.v }}</b>
              <template v-else>{{ s.v }}</template>
            </template>
          </p>
          <QuickWidget v-for="w in after(t, i + 1)" :key="w.id" :w="w" :sources="sources" @hover="emit('hover', $event)" />
        </template>
        <QuickWidget v-for="w in tail(t)" :key="w.id" :w="w" :sources="sources" @hover="emit('hover', $event)" />
        <p v-if="t.phase === 'error'" class="err" role="alert">{{ t.error }}</p>
      </div>
    </section>

    <form class="in" @submit.prevent="send()">
      <span class="label">ask · 继续问</span>
      <div v-if="!turns.length" class="presets">
        <button v-for="p in presets" :key="p" type="button" class="preset" :disabled="busy" @click="send(p)">{{ p }}</button>
      </div>
      <div class="row">
        <textarea ref="box" v-model="input" rows="1" maxlength="200" placeholder="接着这篇问点什么，回车发送" :disabled="busy" @keydown="onKey" />
        <button class="btn" type="submit" :disabled="busy || input.trim().length < 2">问</button>
      </div>
      <p class="foot mono">只依据上面这些来源作答，不再检索；图外的一般经验会注明</p>
    </form>
  </section>
</template>

<style scoped>
.qask { margin-top: 34px; }
.turn { margin-bottom: 30px; animation: t-in .5s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes t-in { from { opacity: 0; transform: translateY(8px); } }
.q { margin: 0 0 14px; font-size: 17px; color: var(--ink); display: flex; gap: 12px; align-items: baseline; }
.q .mono { flex: none; font-size: 10.5px; padding: 2px 8px; border-radius: 10px; color: var(--camp-a); border: 1px solid rgba(var(--camp-a-rgb), .45); }
.a { font-size: 16px; line-height: 1.85; padding-left: 16px; border-left: 1px solid var(--line); }
.a p { margin: 0 0 12px; color: var(--ink-2); }
.a p:first-of-type { color: var(--ink); }
.a b { color: var(--ink); font-weight: 500; }
.a.writing > p:last-of-type::after { content: ''; display: inline-block; width: 7px; height: 7px; margin-left: 4px; border-radius: 50%;
  background: var(--ink); box-shadow: 0 0 10px 2px rgba(var(--fg), .55); animation: blink 1s steps(2) infinite; vertical-align: middle; }
@keyframes blink { 50% { opacity: .15; } }
.dim { color: var(--ink-3) !important; font-size: 12px; }
.cite { display: inline-grid; place-items: center; min-width: 18px; height: 18px; padding: 0 4px; margin: 0 2px; border-radius: 9px;
  border: 1px solid var(--line); font-size: 10.5px; color: var(--ink-3); text-decoration: none; vertical-align: 2px; line-height: 1; }
.cite:hover, .cite.on { border-color: var(--camp-a); color: var(--ink); background: rgba(var(--camp-a-rgb), .12); }
.err { color: var(--opp) !important; }
.in { padding: 18px 20px 12px; border-radius: 12px; border: 1px solid var(--line);
  background: radial-gradient(120% 160% at 0% 0%, rgba(var(--camp-a-rgb), .08), transparent 60%); }
.presets { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0 12px; }
.preset { padding: 6px 12px; border-radius: 16px; cursor: pointer; font: inherit; font-size: 13px; color: var(--ink-2);
  background: rgba(var(--hi), .03); border: 1px solid var(--line); transition: border-color .2s, color .2s, background .2s; }
.preset:hover:not(:disabled) { border-color: var(--camp-a); color: var(--ink); background: rgba(var(--camp-a-rgb), .1); }
.row { display: flex; gap: 10px; align-items: flex-end; margin-top: 10px; }
.presets + .row { margin-top: 0; }
.row textarea { flex: 1; resize: none; font: inherit; font-size: 15px; line-height: 1.5; padding: 9px 12px; border-radius: 8px; color: var(--ink);
  background: rgba(var(--hi), .04); border: 1px solid var(--line); field-sizing: content; max-height: 8em; }
.row textarea:focus { outline: none; border-color: var(--camp-a); }
.foot { margin: 8px 0 0; font-size: 10.5px; color: var(--ink-3); }
@media (prefers-reduced-motion: reduce) { .turn { animation: none; } }
</style>
