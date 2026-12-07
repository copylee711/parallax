<script setup lang="ts">
// 对照直答（规格 07 §6）：把知乎直答对同一问题的回答原样摆在快答下面，让读者自己比。
// 只做转义和分段：标题号、列表号、加粗照原样换成简单排版，不插组件、不改写。
import { computed, ref } from 'vue'
import { ApiError, quickApi } from '../api'

const props = defineProps<{ qid: string }>()
const state = ref<'idle' | 'busy' | 'done' | 'error'>('idle')
const collapsed = ref(false)
const content = ref('')
const error = ref('')
const secs = ref(0)

async function load() {
  if (state.value === 'busy') return
  state.value = 'busy'; error.value = ''
  const t0 = performance.now()
  try {
    const r = await quickApi.zhida(props.qid)
    content.value = r.content
    secs.value = r.cached ? 0 : (performance.now() - t0) / 1000
    state.value = 'done'
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '知乎直答暂时没有响应，稍后再试。'
    state.value = 'error'
  }
}

type Seg = { t: 'text' | 'b'; v: string }
interface Line { kind: 'h' | 'ul' | 'ol' | 'p'; segs: Seg[] }
const lines = computed<Line[]>(() => content.value.split('\n').map(l => l.trim()).filter(Boolean).map(l => {
  let kind: Line['kind'] = 'p'
  if (/^#{1,6}\s/.test(l)) { kind = 'h'; l = l.replace(/^#{1,6}\s+/, '') }
  else if (/^[-*•]\s/.test(l)) { kind = 'ul'; l = l.replace(/^[-*•]\s+/, '') }
  else if (/^\d+[.、)]\s?/.test(l)) { kind = 'ol' }
  const segs: Seg[] = []
  let last = 0
  for (const m of l.matchAll(/\*\*(.+?)\*\*/g)) {
    if (m.index! > last) segs.push({ t: 'text', v: l.slice(last, m.index) })
    segs.push({ t: 'b', v: m[1] })
    last = m.index! + m[0].length
  }
  if (last < l.length) segs.push({ t: 'text', v: l.slice(last) })
  return { kind, segs }
}))
</script>

<template>
  <section class="zd" :class="state">
    <button v-if="state !== 'done'" type="button" class="open" :disabled="state === 'busy'" @click="load">
      <span class="label">compare · 对照</span>
      <b>{{ state === 'busy' ? '正在问知乎直答…' : '看看知乎直答怎么说' }}</b>
      <span class="dim">把知乎官方 AI 搜索对同一问题的回答原样放在这里，自己比一比</span>
      <span v-if="error" class="err">{{ error }}</span>
    </button>
    <template v-else>
      <header class="hd">
        <span class="label">zhida · 知乎直答原文</span>
        <span class="mono dim">zhida-fast-1p5<template v-if="secs"> · {{ secs.toFixed(1) }} 秒</template> · 原样展示，未改写</span>
        <button type="button" class="fold mono" @click="collapsed = !collapsed">{{ collapsed ? '展开' : '收起' }}</button>
      </header>
      <div v-if="!collapsed" class="body">
        <component :is="l.kind === 'h' ? 'h4' : 'p'" v-for="(l, i) in lines" :key="i" :class="l.kind === 'ul' ? 'bul' : l.kind === 'ol' ? 'num' : undefined">
          <template v-for="(s, j) in l.segs" :key="j"><b v-if="s.t === 'b'">{{ s.v }}</b><template v-else>{{ s.v }}</template></template>
        </component>
      </div>
    </template>
  </section>
</template>

<style scoped>
.zd { margin: 26px 0 8px; }
.open { all: unset; box-sizing: border-box; cursor: pointer; display: flex; flex-direction: column; gap: 4px; width: 100%; padding: 16px 20px;
  border-radius: 12px; border: 1px dashed var(--line); transition: border-color .2s, background .2s; }
.open:hover:not(:disabled) { border-color: rgba(var(--blue-rgb), .7); background: rgba(var(--blue-rgb), .06); }
.open:focus-visible { outline: 1px solid var(--ink-2); outline-offset: 2px; }
.open:disabled { cursor: progress; }
.open b { font-weight: 450; font-size: 16px; color: var(--ink); }
.busy b::after { content: ''; display: inline-block; width: 6px; height: 6px; margin-left: 8px; border-radius: 50%; background: rgb(var(--blue-rgb));
  animation: blink 1s steps(2) infinite; vertical-align: middle; }
@keyframes blink { 50% { opacity: .15; } }
.dim { color: var(--ink-3); font-size: 13px; }
.err { color: var(--opp); font-size: 13px; }
.done { padding: 18px 22px; border-radius: 12px; border: 1px solid rgba(var(--blue-rgb), .35);
  background: linear-gradient(180deg, rgba(var(--blue-rgb), .06), transparent 70%); animation: zd-in .6s cubic-bezier(.16, 1, .3, 1) both; }
@keyframes zd-in { from { opacity: 0; transform: translateY(10px); } }
.hd { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 10px; }
.hd .label { color: rgb(var(--blue-rgb)); }
.hd .mono { font-size: 11px; }
.hd .fold { all: unset; cursor: pointer; font-size: 11px; color: var(--ink-3); padding: 1px 6px; border: 1px solid var(--line); border-radius: 4px; }
.hd .fold:hover { color: var(--ink); border-color: var(--ink-3); }
.body { font-size: 14.5px; line-height: 1.8; color: var(--ink-2); max-height: 520px; overflow-y: auto; }
.body p { margin: 0 0 10px; }
.body h4 { margin: 14px 0 6px; font-size: 15px; font-weight: 500; color: var(--ink); }
.body p.bul { padding-left: 1.1em; position: relative; margin-bottom: 6px; }
.body p.bul::before { content: '·'; position: absolute; left: .25em; color: rgb(var(--blue-rgb)); font-weight: 700; }
.body p.num { padding-left: .4em; margin-bottom: 6px; }
.body b { color: var(--ink); font-weight: 500; }
@media (prefers-reduced-motion: reduce) { .done { animation: none; } }
</style>
